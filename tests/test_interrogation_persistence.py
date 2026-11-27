from __future__ import annotations

import asyncio
import copy
import json
from uuid import UUID

import pytest
from sqlalchemy import delete, select

from app.ai.errors import AIRequestError
from app.ai.settings import AIPreferences
from app.ai.base import ProviderText
from app.ai.gemini_provider import GeminiProvider
from app.ai.orchestrator import AIOrchestrator
from app.database.models import (
    CaseRecord,
    CharacterMemory,
    InvestigationSession,
    Interrogation,
    Message,
    Suspect,
    Witness,
)
from app.database.session import SessionLocal
from app.services.cases.queries import start_investigation
from app.services.cases.seed_demo_case import seed_demo_case
from app.services.interrogations.conversations import start_new_interrogation
from app.services.interrogations import interview
from app.services.interrogations.interview import ask_character
from app.services.interrogations.queries import get_interrogation_view


class _DialogueStub(GeminiProvider):
    """Explicit test-only provider; it never makes a network request."""

    def __init__(self) -> None:
        super().__init__(api_key="test-only-not-a-real-key", model="test-only")
        self.prompts: list[str] = []
        self._answers = iter(
            (
                "Nie pamiętam szczegółów.",
                "Tak, pamiętam, co powiedziałam wcześniej.",
                "Proszę mówić konkretnie.",
                "Wróćmy do tego, co powiedziałam wcześniej.",
            )
        )

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 700,
        response_schema: dict | None = None,
    ) -> ProviderText:
        self.prompts.append(user_prompt)
        body = {
            "message": next(self._answers),
            "emotion": "wary",
            "disclosed_fact_keys": [],
            "maintained_lie_keys": [],
            "admitted_lie_keys": [],
            "referenced_evidence_keys": [],
        }
        return ProviderText(
            provider="gemini",
            model="test-only",
            text=json.dumps(body, ensure_ascii=False),
        )


def test_conversations_persist_resume_and_isolate_character_memory(monkeypatch):
    case_id = seed_demo_case()
    start_investigation(case_id)

    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        investigation = session.scalar(
            select(InvestigationSession)
            .where(
                InvestigationSession.case_id == case_id,
                InvestigationSession.status == "active",
            )
            .order_by(InvestigationSession.last_activity_at.desc())
        )
        witness = session.scalar(
            select(Witness).where(Witness.case_id == case_id).order_by(Witness.full_name)
        )
        suspect = session.scalar(
            select(Suspect).where(Suspect.case_id == case_id).order_by(Suspect.full_name)
        )
        assert case is not None and investigation is not None
        assert witness is not None and suspect is not None

        witness_memory = session.scalar(
            select(CharacterMemory).where(
                CharacterMemory.case_id == case_id,
                CharacterMemory.witness_id == witness.id,
            )
        )
        suspect_memory = session.scalar(
            select(CharacterMemory).where(
                CharacterMemory.case_id == case_id,
                CharacterMemory.suspect_id == suspect.id,
            )
        )
        state = {
            "case_status": case.status,
            "investigation_id": investigation.id,
            "investigation_status": investigation.status,
            "investigation_last_activity_at": investigation.last_activity_at,
            "witness_stress": witness.stress_level,
            "suspect_stress": suspect.stress_level,
            "witness_memory": (
                (witness_memory.id, copy.deepcopy(witness_memory.memory_data), witness_memory.updated_at)
                if witness_memory is not None
                else None
            ),
            "suspect_memory": (
                (suspect_memory.id, copy.deepcopy(suspect_memory.memory_data), suspect_memory.updated_at)
                if suspect_memory is not None
                else None
            ),
            "old_conversations": {},
        }
        for character_id, kind in ((witness.id, "witness"), (suspect.id, "suspect")):
            person_column = (
                Interrogation.witness_id if kind == "witness" else Interrogation.suspect_id
            )
            for conversation in session.scalars(
                select(Interrogation).where(
                    Interrogation.case_id == case_id,
                    person_column == character_id,
                )
            ):
                state["old_conversations"][conversation.id] = (
                    conversation.status,
                    conversation.ended_at,
                    conversation.last_activity_at,
                    copy.deepcopy(conversation.context_snapshot),
                )

    conversation_ids: list[UUID] = []
    try:
        witness_conversation = start_new_interrogation(case_id, witness.id, "witness")
        conversation_ids.append(witness_conversation)
        suspect_conversation = start_new_interrogation(case_id, suspect.id, "suspect")
        conversation_ids.append(suspect_conversation)
        assert witness_conversation != suspect_conversation

        stub = _DialogueStub()
        orchestrator = AIOrchestrator(stub, fallback_enabled=False)
        first = asyncio.run(
            ask_character(
                case_id=case_id,
                character_id=witness.id,
                character_kind="witness",
                question="Co pani pamięta?",
                interrogation_id=witness_conversation,
                orchestrator=orchestrator,
            )
        )
        assert first.interrogation_id == witness_conversation
        assert first.reply == "Nie pamiętam szczegółów."

        asyncio.run(
            ask_character(
                case_id=case_id,
                character_id=witness.id,
                character_kind="witness",
                question="Czy pamięta pani swoją poprzednią odpowiedź?",
                interrogation_id=witness_conversation,
                orchestrator=orchestrator,
            )
        )
        assert "Nie pamiętam szczegółów." in stub.prompts[1]

        asyncio.run(
            ask_character(
                case_id=case_id,
                character_id=suspect.id,
                character_kind="suspect",
                question="Co ma pan do powiedzenia?",
                interrogation_id=suspect_conversation,
                orchestrator=orchestrator,
            )
        )
        assert "Nie pamiętam szczegółów." not in stub.prompts[2]

        witness_followup_conversation = start_new_interrogation(
            case_id, witness.id, "witness"
        )
        conversation_ids.append(witness_followup_conversation)
        asyncio.run(
            ask_character(
                case_id=case_id,
                character_id=witness.id,
                character_kind="witness",
                question="Czy coś jeszcze sobie pani przypomniała?",
                interrogation_id=witness_followup_conversation,
                orchestrator=orchestrator,
            )
        )
        assert "Nie pamiętam szczegółów." in stub.prompts[3]
        assert "Co pani pamięta?" in stub.prompts[3]

        # Each query uses a fresh SQLAlchemy session, like returning to the app later.
        witness_view = get_interrogation_view(
            case_id, witness.id, "witness", witness_conversation
        )
        suspect_view = get_interrogation_view(
            case_id, suspect.id, "suspect", suspect_conversation
        )
        witness_followup_view = get_interrogation_view(
            case_id, witness.id, "witness", witness_followup_conversation
        )
        assert witness_view.conversation_id == witness_conversation
        assert len(witness_view.history) == 4
        assert witness_view.history[0].speaker == "detective"
        assert witness_view.history[1].content == "Nie pamiętam szczegółów."
        assert witness_view.history[2].speaker == "detective"
        assert witness_view.history[3].content == "Tak, pamiętam, co powiedziałam wcześniej."
        assert suspect_view.conversation_id == suspect_conversation
        assert len(suspect_view.history) == 2
        assert all("Nie pamiętam szczegółów." not in line.content for line in suspect_view.history)
        assert witness_followup_view.conversation_id == witness_followup_conversation
        assert len(witness_followup_view.history) == 2

        with SessionLocal() as session:
            witness_memory = session.scalar(
                select(CharacterMemory).where(
                    CharacterMemory.case_id == case_id,
                    CharacterMemory.witness_id == witness.id,
                )
            )
            suspect_memory = session.scalar(
                select(CharacterMemory).where(
                    CharacterMemory.case_id == case_id,
                    CharacterMemory.suspect_id == suspect.id,
                )
            )
            assert witness_memory is not None and suspect_memory is not None
            witness_text = json.dumps(witness_memory.memory_data, ensure_ascii=False)
            suspect_text = json.dumps(suspect_memory.memory_data, ensure_ascii=False)
            assert "Nie pamiętam szczegółów." in witness_text
            assert "Nie pamiętam szczegółów." not in suspect_text
            witness_row = session.get(Interrogation, witness_conversation)
            suspect_row = session.get(Interrogation, suspect_conversation)
            witness_followup_row = session.get(Interrogation, witness_followup_conversation)
            assert witness_row.context_snapshot["api_request_count"] == 2
            assert suspect_row.context_snapshot["api_request_count"] == 1
            assert witness_followup_row.context_snapshot["api_request_count"] == 1

        with monkeypatch.context() as scoped:
            scoped.setattr(
                interview,
                "get_ai_preferences",
                lambda: AIPreferences(max_requests_per_interrogation=2),
            )
            with pytest.raises(AIRequestError, match="limit zapytań AI"):
                asyncio.run(
                    ask_character(
                        case_id=case_id,
                        character_id=witness.id,
                        character_kind="witness",
                        question="Jeszcze jedno pytanie.",
                        interrogation_id=witness_conversation,
                        orchestrator=orchestrator,
                    )
                )

        with pytest.raises(LookupError):
            get_interrogation_view(case_id, suspect.id, "suspect", witness_conversation)
        with pytest.raises(LookupError):
            get_interrogation_view(UUID(int=0), witness.id, "witness", witness_conversation)
    finally:
        with SessionLocal.begin() as session:
            if conversation_ids:
                session.execute(
                    delete(Message).where(Message.interrogation_id.in_(conversation_ids))
                )
                session.execute(
                    delete(Interrogation).where(Interrogation.id.in_(conversation_ids))
                )

            case = session.get(CaseRecord, case_id)
            investigation = session.get(InvestigationSession, state["investigation_id"])
            if case is not None:
                case.status = state["case_status"]
            if investigation is not None:
                investigation.status = state["investigation_status"]
                investigation.last_activity_at = state["investigation_last_activity_at"]

            witness = session.get(Witness, witness.id)
            suspect = session.get(Suspect, suspect.id)
            if witness is not None:
                witness.stress_level = state["witness_stress"]
            if suspect is not None:
                suspect.stress_level = state["suspect_stress"]

            for conversation_id, previous in state["old_conversations"].items():
                conversation = session.get(Interrogation, conversation_id)
                if conversation is not None:
                    (
                        conversation.status,
                        conversation.ended_at,
                        conversation.last_activity_at,
                        conversation.context_snapshot,
                    ) = previous

            for kind, character_id in (("witness", witness.id), ("suspect", suspect.id)):
                previous = state[f"{kind}_memory"]
                column = CharacterMemory.witness_id if kind == "witness" else CharacterMemory.suspect_id
                memory = session.scalar(
                    select(CharacterMemory).where(
                        CharacterMemory.case_id == case_id,
                        column == character_id,
                    )
                )
                if previous is None:
                    if memory is not None:
                        session.delete(memory)
                elif memory is not None:
                    memory.id, memory.memory_data, memory.updated_at = previous

