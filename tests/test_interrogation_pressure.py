from __future__ import annotations

import asyncio
import json

from sqlalchemy import select

from app.ai.base import ProviderText
from app.ai.gemini_provider import GeminiProvider
from app.ai.orchestrator import AIOrchestrator
from app.database.models import CharacterMemory, Interrogation, Message, Suspect
from app.database.session import SessionLocal
from app.services.accounts.progress import get_case_progress
from app.services.cases.queries import start_investigation
from app.services.cases.seed_demo_case import seed_demo_case
from app.services.interrogations.conversations import start_new_interrogation
from app.services.interrogations.interview import ask_character
from app.services.interrogations.state import (
    advance_state,
    crack_stage,
    initial_state,
    question_pressure,
)


HARD_QUESTIONS = (
    "Gdzie pan był, kiedy zapadła cisza? Kto może to potwierdzić?",
    "Nie wierzę panu. Wiem, że pan coś ukrywa.",
    "Dlaczego pobrał pan klucz do archiwum?",
    "Proszę wyjaśnić, co pan robił w archiwum.",
    "Pan kłamie. Przyznaj się wreszcie, co zrobiłeś z matrycą?",
    "Kto jeszcze wiedział o pana długu? Po co panu były pieniądze?",
    "Ten zapis rejestru się nie zgadza z pana wersją. Dlaczego?",
    "Dość kłamstw. Wiem, że to pan ukradł nagranie.",
    "Naprawdę był pan sam? Proszę powiedzieć prawdę.",
    "Pana alibi się sypie. Co pan robił przy wyjściu technicznym?",
    "Pan jest winny i dobrze pan o tym wie. Kto panu pomagał?",
    "Wiem, że pan kłamie od początku. Gdzie jest oryginał?",
)


class _CrackingStub(GeminiProvider):
    """Test-only provider: admits every lie the context allows it to admit."""

    def __init__(self) -> None:
        super().__init__(api_key="test-only-not-a-real-key", model="test-only")
        self.prompts: list[str] = []

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 700,
        response_schema: dict | None = None,
    ) -> ProviderText:
        self.prompts.append(user_prompt)
        context = json.loads(user_prompt)
        admitted = context["allowed_output_keys"]["admitted_lie_keys"]
        body = {
            "message": "Dobrze, powiem prawdę." if admitted else "Nie mam nic do dodania.",
            "emotion": "anxious" if admitted else "wary",
            "disclosed_fact_keys": [],
            "maintained_lie_keys": [],
            "admitted_lie_keys": admitted[:3],
            "referenced_evidence_keys": [],
        }
        return ProviderText(provider="gemini", model="test-only", text=json.dumps(body, ensure_ascii=False))


def test_hard_questions_press_harder_than_small_talk():
    assert question_pressure("Dobry wieczór, jak się pan czuje?") == 0
    assert question_pressure("Gdzie pan był o północy?") > 0
    assert question_pressure("Pan kłamie, wiem, że pan to ukradł!") == 1.0


def test_composure_falls_under_pressure_but_not_for_a_repeated_question():
    start = initial_state("defensive", 0.4)
    assert crack_stage(start) == "calm"
    pressed = advance_state(start, question="Pan kłamie! Dlaczego?", attitude="defensive")
    assert pressed["composure"] < start["composure"]
    repeated = advance_state(
        start, question="Pan kłamie! Dlaczego?", repeated_question=True, attitude="defensive"
    )
    assert repeated["composure"] == start["composure"]
    assert repeated["frustration"] > start["frustration"]

    with_evidence = advance_state(
        start,
        question="Proszę spojrzeć na ten dowód.",
        evidence_strength=1.0,
        evidence_concerns_character=True,
        attitude="defensive",
    )
    assert with_evidence["composure"] < pressed["composure"]


def test_states_saved_before_composure_existed_still_load():
    old = {"trust": 0.3, "stress": 0.6, "cooperation": 0.4, "frustration": 0.1}
    state = initial_state("neutral", 0.6, old)
    assert 0 < state["composure"] <= 1
    assert crack_stage(state) in ("calm", "nervous")


def test_culprit_cracks_under_hard_questions_and_reveals_the_truth(player):
    case_id = seed_demo_case()
    start_investigation(case_id)
    with SessionLocal() as session:
        marek = session.scalar(
            select(Suspect).where(Suspect.case_id == case_id, Suspect.full_name == "Marek Wrona")
        )
        assert marek is not None
    conversation = start_new_interrogation(case_id, marek.id, "suspect")
    stub = _CrackingStub()
    orchestrator = AIOrchestrator(stub, fallback_enabled=False)

    stages = []
    for question in HARD_QUESTIONS:
        turn = asyncio.run(
            ask_character(
                case_id=case_id,
                character_id=marek.id,
                character_kind="suspect",
                question=question,
                interrogation_id=conversation,
                orchestrator=orchestrator,
            )
        )
        stages.append(turn.stage)
        if turn.stage == "broken":
            break

    # No evidence was shown: hard questions alone wore him down step by step.
    assert stages[0] == "calm"
    assert "cracking" in stages and stages[-1] == "broken"
    assert stages.index("cracking") > stages.index("nervous") if "nervous" in stages else True

    first_prompt = json.loads(stub.prompts[0])
    assert first_prompt["allowed_output_keys"]["admitted_lie_keys"] == []
    last_prompt = json.loads(stub.prompts[-1])
    pressure = last_prompt["pressure_and_composure"]
    assert pressure["stage"] == "broken"
    assert pressure["self_is_culprit"] is True
    assert pressure["clues_about_culprit"]

    with SessionLocal() as session:
        notes = session.scalars(
            select(Message.content)
            .join(Interrogation, Interrogation.id == Message.interrogation_id)
            .where(Interrogation.id == conversation, Message.speaker == "system")
        ).all()
        memory = session.scalar(
            select(CharacterMemory).where(CharacterMemory.suspect_id == marek.id)
            .join(Interrogation, Interrogation.investigation_session_id == CharacterMemory.session_id)
            .where(Interrogation.id == conversation)
        )
    assert any("pękać" in note for note in notes)
    assert any("załamał" in note for note in notes)
    # Admitting the lies counts as exposing the contradictions for progress.
    assert {"C_MAREK_ACCESS", "C_POWER_FAILURE", "C_THEFT_DURING_SILENCE"} <= set(
        memory.memory_data["contradiction_keys"]
    )
    progress = get_case_progress(player.id, case_id)
    contradictions = next(part for part in progress.parts if part.key == "contradictions")
    assert contradictions.done >= 3
