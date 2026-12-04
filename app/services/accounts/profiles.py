"""Local player accounts identified by a unique nickname (no password)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import re
import unicodedata
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database.models import DetectiveProfile
from app.database.session import SessionLocal
from app.services.accounts.current import CurrentPlayer, set_current_player


NICKNAME_MIN = 3
NICKNAME_MAX = 24
_ALLOWED = re.compile(r"^[^\W_][\w .\-]*$")


class AccountError(ValueError):
    """An account problem the player can fix; ``user_message`` is shown in the UI."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = message


class NicknameTakenError(AccountError):
    pass


class UnknownNicknameError(AccountError):
    pass


@dataclass(frozen=True, slots=True)
class ProfileSummary:
    id: UUID
    nickname: str
    created_at: datetime
    last_login_at: datetime | None


def normalize_nickname(raw: str) -> tuple[str, str]:
    """Return ``(display nickname, unique key)`` or raise :class:`AccountError`.

    Spaces are collapsed and letters are compared without case, so "Adam",
    "adam" and " ADAM " all name the same account.
    """
    nickname = " ".join(unicodedata.normalize("NFC", raw or "").split())
    if len(nickname) < NICKNAME_MIN:
        raise AccountError(f"Nick musi mieć co najmniej {NICKNAME_MIN} znaki.")
    if len(nickname) > NICKNAME_MAX:
        raise AccountError(f"Nick może mieć najwyżej {NICKNAME_MAX} znaki.")
    if not _ALLOWED.fullmatch(nickname):
        raise AccountError(
            "Nick musi zaczynać się literą lub cyfrą i może zawierać tylko litery, "
            "cyfry, spacje, kropki, myślniki i podkreślenia."
        )
    return nickname, nickname.casefold()


def _summary(profile: DetectiveProfile) -> ProfileSummary:
    return ProfileSummary(
        id=profile.id,
        nickname=profile.display_name,
        created_at=profile.created_at,
        last_login_at=profile.last_login_at,
    )


def is_nickname_taken(raw: str) -> bool:
    _nickname, key = normalize_nickname(raw)
    with SessionLocal() as session:
        return (
            session.scalar(
                select(DetectiveProfile.id).where(DetectiveProfile.nickname_key == key)
            )
            is not None
        )


def create_account(raw: str) -> ProfileSummary:
    """Create an account and log it in. A taken nickname is refused."""
    nickname, key = normalize_nickname(raw)
    taken = NicknameTakenError(
        f"Nick „{nickname}” jest już zajęty. Wybierz inny albo zaloguj się na to konto."
    )
    now = datetime.now(timezone.utc)
    try:
        with SessionLocal.begin() as session:
            if session.scalar(
                select(DetectiveProfile.id).where(DetectiveProfile.nickname_key == key)
            ):
                raise taken
            profile = DetectiveProfile(
                display_name=nickname,
                nickname_key=key,
                last_login_at=now,
                stats={},
            )
            session.add(profile)
            session.flush()
            summary = _summary(profile)
    except IntegrityError as exc:
        # Another window created the same nickname between the check and the insert.
        raise taken from exc
    set_current_player(CurrentPlayer(summary.id, summary.nickname))
    return summary


def log_in(raw: str) -> ProfileSummary:
    """Log in to an existing account by its nickname."""
    nickname, key = normalize_nickname(raw)
    with SessionLocal.begin() as session:
        profile = session.scalar(
            select(DetectiveProfile).where(DetectiveProfile.nickname_key == key)
        )
        if profile is None:
            raise UnknownNicknameError(
                f"Nie ma konta „{nickname}”. Sprawdź pisownię albo załóż nowe konto."
            )
        profile.last_login_at = datetime.now(timezone.utc)
        session.flush()
        summary = _summary(profile)
    set_current_player(CurrentPlayer(summary.id, summary.nickname))
    return summary


def log_out() -> None:
    set_current_player(None)


def list_accounts() -> list[ProfileSummary]:
    with SessionLocal() as session:
        profiles = session.scalars(
            select(DetectiveProfile).order_by(
                DetectiveProfile.last_login_at.desc().nulls_last(),
                DetectiveProfile.display_name,
            )
        ).all()
        return [_summary(profile) for profile in profiles]
