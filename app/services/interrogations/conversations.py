from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from app.database.models import (
    CaseRecord,
    CharacterMemory,
    InvestigationSession,
    Interrogation,
    Suspect,
    Witness,
)
from app.database.session import SessionLocal
from app.services.accounts.current import require_player_id
from app.services.interrogations.state import initial_state
from app.services.investigations.sessions import find_player_session


CharacterKind = Literal["suspect", "witness"]


def start_new_interrogation(
    case_id: UUID, character_id: UUID, kind: CharacterKind
) -> UUID:
    """Start a distinct conversation in the current investigation."""
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as session:
        case = session.get(CaseRecord, case_id)
        person = session.get(Suspect if kind == "suspect" else Witness, character_id)
        if case is None or person is None or person.case_id != case_id:
            raise LookupError("Nie znaleziono tej postaci w wybranej sprawie.")
        investigation = find_player_session(session, case_id, statuses=("active",))
        if investigation is None:
            raise RuntimeError("Najpierw rozpocznij śledztwo w aktach sprawy.")

        person_filter = (
            Interrogation.suspect_id == character_id
            if kind == "suspect"
            else Interrogation.witness_id == character_id
        )
        active = session.scalars(
            select(Interrogation).where(
                Interrogation.investigation_session_id == investigation.id,
                person_filter,
                Interrogation.status == "active",
            )
        ).all()
        for old in active:
            old.status = "paused"
            old.last_activity_at = now

        memory_filter = (
            CharacterMemory.suspect_id == character_id
            if kind == "suspect"
            else CharacterMemory.witness_id == character_id
        )
        memory = session.scalar(
            select(CharacterMemory).where(
                CharacterMemory.session_id == investigation.id, memory_filter
            )
        )
        previous_state = (memory.memory_data or {}).get("state") if memory is not None else None
        conversation = Interrogation(
            case_id=case_id,
            investigation_session_id=investigation.id,
            suspect_id=character_id if kind == "suspect" else None,
            witness_id=character_id if kind == "witness" else None,
            status="active",
            started_at=now,
            last_activity_at=now,
            context_snapshot={
                "version": 2,
                "presented_evidence_keys": [],
                "asserted_lie_keys": [],
                "disclosed_fact_keys": [],
                "contradiction_keys": [],
                "state": initial_state(person.attitude, person.stress_level, previous_state),
            },
        )
        session.add(conversation)
        session.flush()
        return conversation.id


def resume_interrogation(
    *, case_id: UUID, character_id: UUID, kind: CharacterKind, conversation_id: UUID
) -> None:
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as session:
        conversation = session.get(Interrogation, conversation_id)
        person_filter = (
            Interrogation.suspect_id == character_id
            if kind == "suspect"
            else Interrogation.witness_id == character_id
        )
        if conversation is None or conversation.case_id != case_id or not session.scalar(
            select(Interrogation.id).where(
                Interrogation.id == conversation_id,
                person_filter,
            )
        ):
            raise LookupError("Nie znaleziono tego przesłuchania.")
        if conversation.status == "closed":
            raise RuntimeError("To przesłuchanie jest zamknięte i można je tylko przeglądać.")
        investigation = session.get(InvestigationSession, conversation.investigation_session_id)
        if investigation is None or investigation.profile_id != require_player_id():
            raise LookupError("Nie znaleziono tego przesłuchania.")
        if investigation.status != "active":
            raise RuntimeError("Ta sesja śledztwa nie jest aktywna; przesłuchanie jest tylko do odczytu.")

        for other in session.scalars(
            select(Interrogation).where(
                Interrogation.investigation_session_id == investigation.id,
                person_filter,
                Interrogation.status == "active",
                Interrogation.id != conversation.id,
            )
        ):
            other.status = "paused"
            other.last_activity_at = now
        conversation.status = "active"
        conversation.ended_at = None
        conversation.last_activity_at = now
