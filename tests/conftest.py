from __future__ import annotations

from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select

from app.services.accounts.current import set_current_player


def purge_profile(profile_id: UUID) -> None:
    """Delete a test account and everything its investigations saved."""
    from app.database.models import (
        CaseSolution,
        CharacterMemory,
        DetectiveNote,
        DetectiveProfile,
        EvidenceProgress,
        Hypothesis,
        InvestigationSession,
        Interrogation,
        JournalNotebook,
        Message,
        TimelineEvent,
        UserAchievement,
    )
    from app.database.session import SessionLocal

    with SessionLocal.begin() as session:
        session_ids = list(
            session.scalars(
                select(InvestigationSession.id).where(InvestigationSession.profile_id == profile_id)
            )
        )
        if session_ids:
            conversation_ids = list(
                session.scalars(
                    select(Interrogation.id).where(
                        Interrogation.investigation_session_id.in_(session_ids)
                    )
                )
            )
            if conversation_ids:
                session.execute(delete(Message).where(Message.interrogation_id.in_(conversation_ids)))
                session.execute(delete(Interrogation).where(Interrogation.id.in_(conversation_ids)))
            for model in (CharacterMemory, EvidenceProgress, TimelineEvent):
                session.execute(delete(model).where(model.session_id.in_(session_ids)))
            for model in (DetectiveNote, Hypothesis, CaseSolution, JournalNotebook):
                session.execute(delete(model).where(model.session_id.in_(session_ids)))
            session.execute(
                delete(InvestigationSession).where(InvestigationSession.id.in_(session_ids))
            )
        session.execute(delete(UserAchievement).where(UserAchievement.profile_id == profile_id))
        session.execute(delete(DetectiveProfile).where(DetectiveProfile.id == profile_id))


def make_player(prefix: str = "pytest"):
    from app.services.accounts.profiles import create_account

    return create_account(f"{prefix}-{uuid4().hex[:10]}")


@pytest.fixture
def new_player() -> Iterator[object]:
    """Create throwaway accounts on demand (each logs in); all are removed afterwards."""
    created = []

    def create(prefix: str = "pytest"):
        profile = make_player(prefix)
        created.append(profile)
        return profile

    try:
        yield create
    finally:
        set_current_player(None)
        for profile in created:
            purge_profile(profile.id)


@pytest.fixture
def player(new_player) -> object:
    """A throwaway logged-in account; its whole progress is removed afterwards."""
    return new_player()
