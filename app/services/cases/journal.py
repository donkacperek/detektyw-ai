"""The detective's journal: calendar notebooks kept for a case.

Each player keeps any number of notebooks per case (created and deleted at will).
A notebook is a diary: one page per calendar day. Pages carry only the date; the
game never stamps an hour, so the player writes the time themselves if they want.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import CaseRecord, DetectiveNote, JournalNotebook
from app.database.session import SessionLocal
from app.services.investigations.sessions import open_player_session, player_session_ids


NOTEBOOK_COLORS = ("black", "oxblood", "green", "brown", "navy")
MAX_NOTEBOOKS = 12
MAX_PAGE_LENGTH = 8000
DEFAULT_NOTEBOOK_TITLE = "Notes służbowy"


class JournalError(ValueError):
    """A journal change the player asked for is not allowed."""

    @property
    def user_message(self) -> str:
        return str(self)


@dataclass(frozen=True, slots=True)
class NotebookSummary:
    id: UUID
    title: str
    color: str
    page_count: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class JournalPage:
    id: UUID
    entry_date: date
    content: str
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CaseJournal:
    case_id: UUID
    case_code: str
    case_title: str
    notebooks: tuple[NotebookSummary, ...]


def list_notebooks(case_id: UUID) -> CaseJournal:
    with SessionLocal() as session:
        case = _case(session, case_id)
        session_ids = player_session_ids(session, case_id)
        counts = dict(
            session.execute(
                select(DetectiveNote.notebook_id, func.count())
                .where(DetectiveNote.session_id.in_(session_ids))
                .group_by(DetectiveNote.notebook_id)
            ).all()
        )
        notebooks = tuple(
            NotebookSummary(item.id, item.title, item.color, counts.get(item.id, 0), item.created_at)
            for item in session.scalars(
                select(JournalNotebook)
                .where(JournalNotebook.session_id.in_(session_ids))
                .order_by(JournalNotebook.created_at, JournalNotebook.title)
            )
        )
        return CaseJournal(case.id, case.case_code, case.title, notebooks)


def create_notebook(case_id: UUID, title: str, color: str = "black") -> UUID:
    title = " ".join(title.split())
    if not title or len(title) > 60:
        raise JournalError("Nazwa notesu musi mieć od 1 do 60 znaków.")
    if color not in NOTEBOOK_COLORS:
        raise JournalError("Nieznany kolor okładki.")
    with SessionLocal.begin() as session:
        _case(session, case_id)
        investigation = open_player_session(session, case_id)
        existing = session.scalar(
            select(func.count())
            .select_from(JournalNotebook)
            .where(JournalNotebook.session_id == investigation.id)
        ) or 0
        if existing >= MAX_NOTEBOOKS:
            raise JournalError(f"W jednej sprawie możesz prowadzić najwyżej {MAX_NOTEBOOKS} notesów.")
        notebook = JournalNotebook(session_id=investigation.id, title=title, color=color)
        session.add(notebook)
        session.flush()
        return notebook.id


def rename_notebook(case_id: UUID, notebook_id: UUID, title: str) -> None:
    title = " ".join(title.split())
    if not title or len(title) > 60:
        raise JournalError("Nazwa notesu musi mieć od 1 do 60 znaków.")
    with SessionLocal.begin() as session:
        _notebook(session, case_id, notebook_id).title = title


def delete_notebook(case_id: UUID, notebook_id: UUID) -> None:
    """Delete a notebook together with every page written in it."""
    with SessionLocal.begin() as session:
        notebook = _notebook(session, case_id, notebook_id)
        for page in session.scalars(
            select(DetectiveNote).where(DetectiveNote.notebook_id == notebook.id)
        ):
            session.delete(page)
        session.flush()
        session.delete(notebook)


def list_pages(case_id: UUID, notebook_id: UUID) -> tuple[JournalPage, ...]:
    with SessionLocal() as session:
        notebook = _notebook(session, case_id, notebook_id)
        return tuple(
            JournalPage(item.id, item.entry_date, item.content, item.updated_at)
            for item in session.scalars(
                select(DetectiveNote)
                .where(DetectiveNote.notebook_id == notebook.id, DetectiveNote.entry_date.is_not(None))
                .order_by(DetectiveNote.entry_date)
            )
        )


def save_page(case_id: UUID, notebook_id: UUID, entry_date: date, content: str) -> UUID | None:
    """Write a day's page. An empty page is removed; returns the page id or None."""
    content = content.rstrip()
    if len(content) > MAX_PAGE_LENGTH:
        raise JournalError(f"Strona może mieć najwyżej {MAX_PAGE_LENGTH} znaków.")
    with SessionLocal.begin() as session:
        notebook = _notebook(session, case_id, notebook_id)
        page = session.scalar(
            select(DetectiveNote).where(
                DetectiveNote.notebook_id == notebook.id,
                DetectiveNote.entry_date == entry_date,
            )
        )
        if not content.strip():
            if page is not None:
                session.delete(page)
            return None
        if page is None:
            page = DetectiveNote(
                case_id=case_id,
                session_id=notebook.session_id,
                notebook_id=notebook.id,
                entry_date=entry_date,
                note_type="note",
                title=entry_date.strftime("%d.%m.%Y"),
                content=content,
                linked_entity_ids=[],
            )
            session.add(page)
        else:
            page.content = content
        session.flush()
        return page.id


def _case(session: Session, case_id: UUID) -> CaseRecord:
    case = session.get(CaseRecord, case_id)
    if case is None:
        raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
    return case


def _notebook(session: Session, case_id: UUID, notebook_id: UUID) -> JournalNotebook:
    notebook = session.scalar(
        select(JournalNotebook).where(
            JournalNotebook.id == notebook_id,
            JournalNotebook.session_id.in_(player_session_ids(session, case_id)),
        )
    )
    if notebook is None:
        raise LookupError("Nie znaleziono tego notesu w twoich aktach.")
    return notebook
