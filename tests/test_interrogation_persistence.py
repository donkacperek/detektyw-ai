from __future__ import annotations

import asyncio
import json
from uuid import UUID

import pytest
from sqlalchemy import select

from app.ai.errors import AIRequestError
from app.ai.settings import AIPreferences
from app.ai.base import ProviderText
from app.ai.gemini_provider import GeminiProvider
from app.ai.orchestrator import AIOrchestrator
from app.database.models import (
    CharacterMemory,
    Interrogation,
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


def test_conversations_persist_resume_and_isolate_character_memory(monkeypatch, player):
    case_id = seed_demo_case()
    investigation_id = start_investigation(case_id)

    with SessionLocal() as session:
        witness = session.scalar(
            select(Witness).where(Witness.case_id == case_id).order_by(Witness.full_name)
        )
        suspect = session.scalar(
            select(Suspect).where(Suspect.case_id == case_id).order_by(Suspect.full_name)
        )
        assert witness is not None and suspect is not None

    conversation_ids: list[UUID] = []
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
                CharacterMemory.session_id == investigation_id,
                CharacterMemory.witness_id == witness.id,
            )
        )
        suspect_memory = session.scalar(
            select(CharacterMemory).where(
                CharacterMemory.session_id == investigation_id,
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
