import asyncio
import json
from uuid import UUID

import pytest
from sqlalchemy import delete, func, select

from app.ai.orchestrator import AIOrchestrator
from app.ai.simulated_provider import SimulatedProvider
from app.database.models import (
    CaseRecord,
    CaseScenario,
    InvestigationSession,
    Interrogation,
    Message,
    Suspect,
)
from app.database.session import SessionLocal
from app.services.cases.queries import start_investigation
from app.services.interrogations.interview import (
    INTERVIEW_SYSTEM_PROMPT,
    InterviewDecision,
    PreparedInterview,
    ask_character,
    prepare_interview,
    render_character_reply,
    validate_and_filter_decision,
)


def test_ai_decision_is_filtered_to_character_known_claims():
    decision, filtered = validate_and_filter_decision(
        '{"tone":"defensive","fact_keys":["F01","F99"],"lie_keys":["L_UNKNOWN"]}',
        allowed_fact_keys={"F01"},
        allowed_lie_keys=set(),
    )

    assert filtered is True
    assert decision == InterviewDecision(tone="defensive", fact_keys=["F01"], lie_keys=[])


def test_malformed_ai_output_becomes_neutral_without_fabricated_dialogue():
    decision, filtered = validate_and_filter_decision(
        "Wszedłem do archiwum o 23:16 i ukradłem płytę.",
        allowed_fact_keys={"F01"},
        allowed_lie_keys=set(),
    )

    assert filtered is True
    assert decision.fact_keys == []
    assert decision.lie_keys == []


def test_renderer_uses_only_prepared_canonical_statements():
    prepared = PreparedInterview(
        case_id=UUID(int=1),
        character_id=UUID(int=2),
        character_kind="suspect",
        character_key="marek_wrona",
        character_name="Marek Wrona",
        case_code="AID-001",
        system_prompt=INTERVIEW_SYSTEM_PROMPT,
        user_prompt="{}",
        known_fact_statements={"F01": "Oryginał był widziany o 21:02."},
        repeatable_lies={"L01": "Nie wchodziłem do archiwum."},
        newly_revealed_lies={"L01": "Wszedłem do archiwum o 23:16."},
        presented_evidence_id=None,
        proposed_evidence_keys=("E03",),
        proposed_revealed_lies=("L01",),
        existing_interrogation_id=None,
        session_id=UUID(int=3),
        used_provider="simulated",
        max_output_tokens=400,
    )
    decision, _ = validate_and_filter_decision(
        '{"tone":"guarded","fact_keys":["F01","F99"],"lie_keys":["L99"]}',
        allowed_fact_keys={"F01"},
        allowed_lie_keys=set(),
    )

    text = render_character_reply(prepared, decision)
    assert "Oryginał był widziany o 21:02." in text
    assert "Wszedłem do archiwum o 23:16." in text
    assert "F99" not in text and "L99" not in text
    assert "ukradłem płytę" not in text


def test_prepare_interview_requires_an_active_saved_investigation():
    with SessionLocal() as session:
        case = session.scalar(select(CaseRecord).where(CaseRecord.case_code == "AID-001"))
        assert case is not None
        suspect = session.scalar(select(Suspect).where(Suspect.case_id == case.id))
        assert suspect is not None
        has_session = session.scalar(
            select(func.count()).select_from(InvestigationSession).where(
                InvestigationSession.case_id == case.id
            )
        )
        if has_session:
            pytest.skip("Sprawa ma już zapisaną sesję użytkownika; test nie zmienia jej stanu.")
        case_id, suspect_id = case.id, suspect.id

    with pytest.raises(RuntimeError, match="Najpierw rozpocznij śledztwo"):
        prepare_interview(
            case_id=case_id,
            character_id=suspect_id,
            character_kind="suspect",
            question="Gdzie byłeś?",
        )


def test_offline_interrogation_persists_question_and_safe_reply_then_cleans_test_state():
    with SessionLocal() as session:
        case = session.scalar(select(CaseRecord).where(CaseRecord.case_code == "AID-001"))
        assert case is not None
        existing_sessions = session.scalar(
            select(func.count()).select_from(InvestigationSession).where(
                InvestigationSession.case_id == case.id
            )
        )
        existing_interviews = session.scalar(
            select(func.count()).select_from(Interrogation).where(
                Interrogation.case_id == case.id
            )
        )
        if existing_sessions or existing_interviews or case.status != "available":
            pytest.skip("Sprawa ma już własny postęp; test nie modyfikuje zapisanych akt.")
        suspect = session.scalar(select(Suspect).where(Suspect.case_id == case.id))
        scenario = session.scalar(select(CaseScenario).where(CaseScenario.case_id == case.id))
        assert suspect is not None and scenario is not None and scenario.is_locked
        case_id, suspect_id = case.id, suspect.id
        old_stress = suspect.stress_level
        old_status = case.status
        truth_before = scenario.canonical_truth

    start_investigation(case_id)
    try:
        prepared = prepare_interview(
            case_id=case_id,
            character_id=suspect_id,
            character_kind="suspect",
            question="Gdzie byłeś o 23:16?",
        )
        payload = json.loads(prepared.user_prompt)
        assert "culprit_key" not in prepared.user_prompt
        assert "motive_explanation" not in prepared.user_prompt
        assert "Wszedłem do archiwum o 23:16." not in prepared.user_prompt
        assert "S_MAREK" not in prepared.user_prompt
        assert {item["key"] for item in payload["known_facts"]} == set(
            scenario.canonical_truth["character_knowledge"]["marek_wrona"]["known_fact_keys"]
        )
        assert "F08" not in {item["key"] for item in payload["known_facts"]}

        turn = asyncio.run(
            ask_character(
                case_id=case_id,
                character_id=suspect_id,
                character_kind="suspect",
                question="Gdzie byłeś o 23:16?",
                orchestrator=AIOrchestrator(SimulatedProvider()),
            )
        )
        assert turn.provider == "simulated"
        assert "23:16" in turn.reply
        assert "pobrał klucz do archiwum" in turn.reply
        assert "L_MAREK" not in turn.reply
        with SessionLocal() as session:
            transcript = session.scalars(
                select(Message)
                .where(Message.interrogation_id == turn.interrogation_id)
                .order_by(Message.created_at)
            ).all()
            assert len(transcript) == 2
            assert transcript[0].content == "Gdzie byłeś o 23:16?"
            assert transcript[0].speaker == "detective"
            assert transcript[1].speaker == "character"
    finally:
        with SessionLocal.begin() as session:
            scenario = session.scalar(select(CaseScenario).where(CaseScenario.case_id == case_id))
            assert scenario is not None and scenario.canonical_truth == truth_before
            interviews = select(Interrogation.id).where(Interrogation.case_id == case_id)
            session.execute(delete(Message).where(Message.interrogation_id.in_(interviews)))
            session.execute(delete(Interrogation).where(Interrogation.case_id == case_id))
            session.execute(
                delete(InvestigationSession).where(InvestigationSession.case_id == case_id)
            )
            case = session.get(CaseRecord, case_id)
            suspect = session.get(Suspect, suspect_id)
            if case is not None:
                case.status = old_status
            if suspect is not None:
                suspect.stress_level = old_stress
