from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select

from app.database.models import CaseRecord, DetectiveNote, Evidence
from app.database.session import SessionLocal
from app.services.investigations.sessions import open_player_session, player_session_ids


NOTE_TYPES = {"note", "discovery", "contradiction", "question"}


@dataclass(frozen=True, slots=True)
class JournalEntry:
    id: UUID
    title: str
    note_type: str
    content: str
    created_at: datetime
    linked_evidence_code: str | None


@dataclass(frozen=True, slots=True)
class CaseJournal:
    case_id: UUID
    case_code: str
    case_title: str
    evidence: tuple[tuple[UUID, str, str], ...]
    entries: tuple[JournalEntry, ...]


def list_case_journal(case_id: UUID) -> CaseJournal:
    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        evidence_rows = session.scalars(
            select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.evidence_code)
        ).all()
        evidence_codes = {str(item.id): item.evidence_code for item in evidence_rows}
        evidence = tuple((item.id, item.evidence_code, item.name) for item in evidence_rows)
        notes = session.scalars(
            select(DetectiveNote)
            .where(
                DetectiveNote.case_id == case_id,
                DetectiveNote.session_id.in_(player_session_ids(session, case_id)),
            )
            .order_by(DetectiveNote.updated_at.desc(), DetectiveNote.created_at.desc())
        ).all()
        entries = tuple(
            JournalEntry(
                id=item.id,
                title=item.title or "Notatka bez tytułu",
                note_type=item.note_type,
                content=item.content,
                created_at=item.updated_at,
                linked_evidence_code=next(
                    (
                        evidence_codes[str(value)]
                        for value in item.linked_entity_ids
                        if str(value) in evidence_codes
                    ),
                    None,
                ),
            )
            for item in notes
        )
        return CaseJournal(case.id, case.case_code, case.title, evidence, entries)


def save_journal_entry(
    case_id: UUID,
    *,
    title: str,
    note_type: str,
    content: str,
    evidence_id: UUID | None = None,
    entry_id: UUID | None = None,
) -> UUID:
    title, content = title.strip(), content.strip()
    if not title or len(title) > 200:
        raise ValueError("Tytuł notatki musi zawierać od 1 do 200 znaków.")
    if not content or len(content) > 5000:
        raise ValueError("Treść musi zawierać od 1 do 5000 znaków.")
    if note_type not in NOTE_TYPES:
        raise ValueError("Nieznany rodzaj wpisu w dzienniku.")

    with SessionLocal.begin() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        if evidence_id is not None:
            evidence = session.get(Evidence, evidence_id)
            if evidence is None or evidence.case_id != case_id:
                raise ValueError("Wybrany dowód nie należy do tej sprawy.")
        if entry_id is None:
            investigation = open_player_session(session, case_id)
            entry = DetectiveNote(
                case_id=case_id,
                session_id=investigation.id,
                title=title,
                note_type=note_type,
                content=content,
                linked_entity_ids=[str(evidence_id)] if evidence_id else [],
            )
            session.add(entry)
        else:
            entry = session.scalar(
                select(DetectiveNote).where(
                    DetectiveNote.id == entry_id,
                    DetectiveNote.case_id == case_id,
                    DetectiveNote.session_id.in_(player_session_ids(session, case_id)),
                )
            )
            if entry is None:
                raise LookupError("Nie znaleziono tego wpisu w dzienniku.")
            entry.title = title
            entry.note_type = note_type
            entry.content = content
            entry.linked_entity_ids = [str(evidence_id)] if evidence_id else []
        session.flush()
        return entry.id


def delete_journal_entry(case_id: UUID, entry_id: UUID) -> None:
    with SessionLocal.begin() as session:
        entry = session.scalar(
            select(DetectiveNote).where(
                DetectiveNote.id == entry_id,
                DetectiveNote.case_id == case_id,
                DetectiveNote.session_id.in_(player_session_ids(session, case_id)),
            )
        )
        if entry is None:
            raise LookupError("Nie znaleziono tego wpisu w dzienniku.")
        session.delete(entry)
