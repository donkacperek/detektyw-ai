from datetime import date, datetime
from uuid import UUID

import pytest
from sqlalchemy import select

from app.database.models import CaseRecord, Evidence
from app.database.session import SessionLocal
from app.services.cases.journal import (
    JournalError,
    create_notebook,
    delete_notebook,
    list_notebooks,
    list_pages,
    save_page,
)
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


def test_notebook_rejects_unknown_cover_before_database_access():
    with pytest.raises(JournalError, match="kolor"):
        create_notebook(UUID(int=1), "Notes", "purple")


def test_notebook_rejects_empty_name_before_database_access():
    with pytest.raises(JournalError, match="Nazwa notesu"):
        create_notebook(UUID(int=1), "   ")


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

        notebook_id = create_notebook(case_id, f"Notes testowy {suffix}", "oxblood")
        day = date(2026, 12, 4)
        save_page(case_id, notebook_id, day, "21:40 — własna godzina wpisana ręcznie.")
        save_page(case_id, notebook_id, day, "Poprawiona treść strony.")
        pages = list_pages(case_id, notebook_id)
        assert [(page.entry_date, page.content) for page in pages] == [
            (day, "Poprawiona treść strony.")
        ]
        notebook = next(item for item in list_notebooks(case_id).notebooks if item.id == notebook_id)
        assert notebook.page_count == 1 and notebook.color == "oxblood"
        # Clearing a page removes it instead of keeping an empty sheet.
        save_page(case_id, notebook_id, day, "   ")
        assert list_pages(case_id, notebook_id) == ()
        save_page(case_id, notebook_id, day, "Znowu coś.")
        journal_id = notebook_id
    finally:
        if journal_id is not None:
            delete_notebook(case_id, journal_id)
            assert all(item.id != journal_id for item in list_notebooks(case_id).notebooks)
        delete_reconstruction_event(case_id, timeline_id)
