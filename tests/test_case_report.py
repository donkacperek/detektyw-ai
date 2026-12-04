from __future__ import annotations

import asyncio
import json

import pytest
from sqlalchemy import select

from app.ai.base import ProviderText
from app.ai.gemini_provider import GeminiProvider
from app.ai.orchestrator import AIOrchestrator
from app.database.models import Suspect, Witness
from app.database.session import SessionLocal
from app.services.accounts.progress import get_case_progress, get_leaderboard
from app.services.cases.queries import list_cases, start_investigation
from app.services.cases.seed_demo_case import seed_demo_case
from app.services.interrogations.conversations import start_new_interrogation
from app.services.interrogations.interview import ask_character
from app.services.investigations.report import ReportError, get_report_form, submit_report


KEY_EVIDENCE = ["E02", "E03", "E04", "E05", "E06", "E07", "E08", "E09", "E13", "E15"]


class _QuietStub(GeminiProvider):
    def __init__(self) -> None:
        super().__init__(api_key="test-only-not-a-real-key", model="test-only")

    async def generate_text(self, **_kwargs) -> ProviderText:
        body = {
            "message": "Nie mam nic do dodania.",
            "emotion": "wary",
            "disclosed_fact_keys": [],
            "maintained_lie_keys": [],
            "admitted_lie_keys": [],
            "referenced_evidence_keys": [],
        }
        return ProviderText(provider="gemini", model="test-only", text=json.dumps(body))


def _people(case_id):
    with SessionLocal() as session:
        suspects = {
            person.full_name: person.id
            for person in session.scalars(select(Suspect).where(Suspect.case_id == case_id))
        }
        witnesses = {
            person.full_name: person.id
            for person in session.scalars(select(Witness).where(Witness.case_id == case_id))
        }
    return suspects, witnesses


def _question(case_id, person_id, kind="suspect"):
    conversation = start_new_interrogation(case_id, person_id, kind)
    asyncio.run(
        ask_character(
            case_id=case_id,
            character_id=person_id,
            character_kind=kind,
            question="Co pan robił tego wieczoru?",
            interrogation_id=conversation,
            orchestrator=AIOrchestrator(_QuietStub(), fallback_enabled=False),
        )
    )


def test_report_needs_culprit_and_evidence_before_database_access():
    from uuid import UUID

    with pytest.raises(ReportError, match="sprawcę"):
        submit_report(UUID(int=1), culprit_id=None, evidence_codes=["E01"], questioned_ids=[])
    with pytest.raises(ReportError, match="dowód"):
        submit_report(UUID(int=1), culprit_id=UUID(int=2), evidence_codes=[], questioned_ids=[])


def test_filing_the_report_closes_the_case_and_sets_the_score(player):
    case_id = seed_demo_case()
    suspects, witnesses = _people(case_id)
    marek, ewa = suspects["Marek Wrona"], suspects["Ewa Radecka"]

    form = get_report_form(case_id)
    assert not form.started and not form.can_file

    start_investigation(case_id)
    _question(case_id, marek)
    form = get_report_form(case_id)
    assert form.can_file and form.filed is None
    questioned = {person.name for person in form.people if person.questioned}
    assert questioned == {"Marek Wrona"}

    # Only people who were really questioned may be listed.
    with pytest.raises(ReportError, match="przesłuchano"):
        submit_report(
            case_id, culprit_id=marek, evidence_codes=["E03"], questioned_ids=[ewa]
        )
    with pytest.raises(ReportError, match="spoza akt"):
        submit_report(
            case_id, culprit_id=marek, evidence_codes=["E99"], questioned_ids=[marek]
        )
    with pytest.raises(ReportError, match="podejrzanym"):
        submit_report(
            case_id,
            culprit_id=next(iter(witnesses.values())),
            evidence_codes=["E03"],
            questioned_ids=[marek],
        )

    filed = submit_report(
        case_id,
        culprit_id=marek,
        evidence_codes=KEY_EVIDENCE + ["E14"],
        questioned_ids=[marek],
        motive="Długi.",
        reconstruction="Zamienił płytę przed ciszą.",
    )
    parts = {part.key: part for part in filed.parts}
    assert filed.culprit_correct
    assert parts["culprit"].points == 50
    assert parts["evidence"].points == round(30 * (10 - 0.5) / 10)
    # Key people are Marek (culprit) and Oskar (his contradiction is required).
    assert parts["people"].points == 10
    assert filed.score == sum(part.points for part in filed.parts)
    assert filed.true_culprit_name == "Marek Wrona" and filed.truth_method

    # Filing is final; the case is closed for this player and scored on the board.
    with pytest.raises(ReportError, match="już złożony"):
        submit_report(case_id, culprit_id=ewa, evidence_codes=["E03"], questioned_ids=[marek])
    form = get_report_form(case_id)
    assert form.filed is not None and not form.can_file
    assert next(case for case in list_cases() if case.id == case_id).status == "solved"
    progress = get_case_progress(player.id, case_id)
    assert progress.report_score == filed.score == progress.percent
    row = next(row for row in get_leaderboard(case_id).rows if row.profile_id == player.id)
    assert row.percent == filed.score
    with pytest.raises(Exception):
        _question(case_id, marek)


def test_wrong_culprit_scores_low_and_names_the_real_one(new_player):
    new_player()
    case_id = seed_demo_case()
    suspects, _ = _people(case_id)
    start_investigation(case_id)
    _question(case_id, suspects["Ewa Radecka"])
    filed = submit_report(
        case_id,
        culprit_id=suspects["Ewa Radecka"],
        evidence_codes=["E11"],
        questioned_ids=[suspects["Ewa Radecka"]],
    )
    assert not filed.culprit_correct
    assert filed.score == 0
    assert filed.true_culprit_name == "Marek Wrona"
