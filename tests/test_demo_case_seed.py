from uuid import uuid4

from sqlalchemy import delete, func, select

from app.database.models import (
    CaseRecord,
    CaseScenario,
    Evidence,
    InvestigationSession,
    Location,
    Suspect,
    TimelineEvent,
    Witness,
)
from app.database.session import SessionLocal
from app.services.cases.queries import get_case_details, start_investigation
from app.services.cases.seed_demo_case import seed_demo_case


def test_demo_case_seed_is_idempotent_and_does_not_publish_canonical_timeline(player):
    first_id = seed_demo_case()
    first_details = get_case_details(first_id)
    second_id = seed_demo_case()
    assert first_id == second_id

    with SessionLocal() as session:
        case = session.get(CaseRecord, first_id)
        scenario = session.scalar(
            select(CaseScenario).where(CaseScenario.case_id == first_id)
        )
        assert case is not None and case.case_code == "AID-001"
        assert scenario is not None and scenario.is_locked
        assert scenario.canonical_truth["truth"]["culprit_key"] == "marek_wrona"
        assert session.scalar(
            select(func.count()).select_from(TimelineEvent).where(
                TimelineEvent.case_id == first_id,
                # Players' own reconstructions belong to an investigation; the seed adds none.
                TimelineEvent.session_id.is_(None),
            )
        ) == 0
        assert session.scalar(
            select(func.count()).select_from(Evidence).where(Evidence.case_id == first_id)
        ) == 16
        assert session.scalar(
            select(func.count()).select_from(Location).where(Location.case_id == first_id)
        ) == 4
        person_count = session.scalar(
            select(func.count()).select_from(Suspect).where(Suspect.case_id == first_id)
        ) + session.scalar(
            select(func.count()).select_from(Witness).where(Witness.case_id == first_id)
        )
        assert person_count == 5

    details = get_case_details(first_id)
    assert details.summary.title == "Cisza przed północą"
    assert len(details.characters) == 5
    assert len(details.locations) == 4
    assert len(details.evidence) == 16
    assert details.active_session_id == first_details.active_session_id


def test_investigation_session_is_saved_and_resumed_without_duplicates(player):
    case_code = f"TEST-SESSION-{uuid4().hex[:12]}"
    with SessionLocal.begin() as session:
        case = CaseRecord(
            case_code=case_code,
            title="Test sesji",
            synopsis="Rekord tymczasowy testu integracyjnego.",
            difficulty=1,
            status="available",
            metadata_json={},
        )
        session.add(case)
        session.flush()
        case_id = case.id

    try:
        first_session = start_investigation(case_id)
        resumed_session = start_investigation(case_id)
        assert first_session == resumed_session
        assert get_case_details(case_id).active_session_id == first_session
    finally:
        with SessionLocal.begin() as session:
            case = session.scalar(select(CaseRecord).where(CaseRecord.case_code == case_code))
            if case is not None:
                session.execute(
                    delete(InvestigationSession).where(
                        InvestigationSession.case_id == case.id
                    )
                )
                session.delete(case)
