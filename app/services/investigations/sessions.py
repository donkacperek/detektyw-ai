"""Find the logged-in player's investigation of a case.

Each account has at most one investigation per case. Every service that reads or
writes progress goes through these helpers, so one player never sees another's
notes, board, conversations or character memory.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import InvestigationSession
from app.services.accounts.current import require_player_id


OPEN_STATUSES = ("active", "paused")


def find_player_session(
    session: Session,
    case_id: UUID,
    *,
    statuses: Iterable[str] | None = OPEN_STATUSES,
    profile_id: UUID | None = None,
    lock: bool = False,
) -> InvestigationSession | None:
    owner = profile_id if profile_id is not None else require_player_id()
    query = select(InvestigationSession).where(
        InvestigationSession.case_id == case_id,
        InvestigationSession.profile_id == owner,
    )
    if statuses is not None:
        query = query.where(InvestigationSession.status.in_(tuple(statuses)))
    if lock:
        query = query.with_for_update()
    return session.scalar(query)


def open_player_session(session: Session, case_id: UUID) -> InvestigationSession:
    """Return the player's investigation of a case, starting or resuming it."""
    owner = require_player_id()
    investigation = find_player_session(session, case_id, statuses=None, profile_id=owner)
    now = datetime.now(timezone.utc)
    if investigation is None:
        investigation = InvestigationSession(
            case_id=case_id,
            profile_id=owner,
            status="active",
            board_layout={},
            last_activity_at=now,
        )
        session.add(investigation)
        session.flush()
    elif investigation.status in OPEN_STATUSES:
        investigation.status = "active"
        investigation.last_activity_at = now
    return investigation


def player_session_ids(session: Session, case_id: UUID) -> list[UUID]:
    """All investigation ids of the logged-in player for a case (zero or one)."""
    owner = require_player_id()
    return list(
        session.scalars(
            select(InvestigationSession.id).where(
                InvestigationSession.case_id == case_id,
                InvestigationSession.profile_id == owner,
            )
        )
    )
