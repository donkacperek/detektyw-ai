"""The account that is logged in to this running copy of the game.

The game is a single-window desktop app, so one process-wide value is enough.
Services read it to scope every investigation to the player who is playing.
"""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CurrentPlayer:
    id: UUID
    nickname: str


class NotLoggedInError(RuntimeError):
    user_message = "Zaloguj się, aby prowadzić śledztwo."


_lock = Lock()
_current: CurrentPlayer | None = None


def set_current_player(player: CurrentPlayer | None) -> None:
    global _current
    with _lock:
        _current = player


def current_player() -> CurrentPlayer | None:
    with _lock:
        return _current


def require_player_id() -> UUID:
    player = current_player()
    if player is None:
        raise NotLoggedInError(NotLoggedInError.user_message)
    return player.id
