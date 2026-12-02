from datetime import datetime
from uuid import UUID

import pytest
from sqlalchemy import select

from app.database.models import CaseRecord, Evidence
from app.database.session import SessionLocal
from app.services.cases.journal import delete_journal_entry, list_case_journal, save_journal_entry
from app.services.cases.timeline import (
    add_reconstruction_event,
    delete_reconstruction_event,
    get_case_timeline,
)


def test_timeline_reconstruction_rejects_empty_title_before_database_access():
    with pytest.raises(ValueError, match="Tytuł zdarzenia"):
        add_reconstruction_event(
            UUID(int=1),
            title=" ",
            description="Opis zdarzenia.",
            occurred_at=datetime.now().astimezone(),
        )


def test_journal_rejects_unknown_note_type_before_database_access():
    with pytest.raises(ValueError, match="rodzaj wpisu"):
        save_journal_entry(
            UUID(int=1),
            title="Obserwacja",
            note_type="hidden_truth",
            content="Własna notatka.",
        )


def test_timeline_and_journal_entries_persist_then_clean_up_without_touching_existing_notes(player):
    with SessionLocal() as session:
        case = session.scalar(select(CaseRecord).where(CaseRecord.case_code == "AID-001"))
        if case is None:
            pytest.skip("Brak lokalnej sprawy demonstracyjnej AID-001.")
        evidence = session.scalar(select(Evidence).where(Evidence.case_id == case.id))
        assert evidence is not None
        case_id, evidence_id = case.id, evidence.id

    suffix = UUID(int=7).hex[:8]
    timeline_id = add_reconstruction_event(
        case_id,
        title=f"Testowa hipoteza {suffix}",
        description="Zdarzenie testowe, powiązane wyłącznie z jednym dowodem.",
        occurred_at=datetime.now().astimezone(),
        evidence_id=evidence_id,
    )
    journal_id = None
    try:
        timeline = get_case_timeline(case_id)
        entry = next(item for item in timeline.entries if item.id == timeline_id)
        assert entry.kind == "reconstruction"
        assert entry.evidence_codes

        journal_id = save_journal_entry(
            case_id,
            title=f"Testowa notatka {suffix}",
            note_type="contradiction",
            content="Treść wpisu testowego.",
            evidence_id=evidence_id,
        )
        journal = list_case_journal(case_id)
        saved = next(item for item in journal.entries if item.id == journal_id)
        assert saved.note_type == "contradiction"
        assert saved.linked_evidence_code is not None
    finally:
        if journal_id is not None:
            delete_journal_entry(case_id, journal_id)
        delete_reconstruction_event(case_id, timeline_id)
