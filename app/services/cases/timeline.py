from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select

from app.database.models import CaseRecord, Evidence, Location, TimelineEvent
from app.database.session import SessionLocal
from app.services.investigations.sessions import open_player_session, player_session_ids


@dataclass(frozen=True, slots=True)
class TimelineEntry:
    id: UUID
    kind: str
    occurred_at: datetime | None
    title: str
    description: str
    location: str
    evidence_codes: tuple[str, ...]
    certainty: float


@dataclass(frozen=True, slots=True)
class CaseTimeline:
    case_id: UUID
    case_code: str
    case_title: str
    evidence: tuple[tuple[UUID, str, str], ...]
    entries: tuple[TimelineEntry, ...]


def get_case_timeline(case_id: UUID) -> CaseTimeline:
    """Return player-visible evidence and player-authored events, never canonical truth."""
    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")

        evidence_rows = session.execute(
            select(Evidence, Location)
            .outerjoin(Location, Location.id == Evidence.location_id)
            .where(Evidence.case_id == case_id)
            .order_by(Evidence.found_at.asc().nulls_last(), Evidence.evidence_code.asc())
        ).all()
        evidence_names = {str(item.id): item.evidence_code for item, _location in evidence_rows}
        evidence = tuple(
            (item.id, item.evidence_code, item.name) for item, _location in evidence_rows
        )
        entries = [
            TimelineEntry(
                id=item.id,
                kind="evidence",
                occurred_at=item.found_at,
                title=item.name,
                description=item.description,
                location=location.name if location else "Miejsce nieustalone",
                evidence_codes=(item.evidence_code,),
                certainty=1.0,
            )
            for item, location in evidence_rows
        ]

        event_query = select(TimelineEvent).where(
            TimelineEvent.case_id == case_id,
            TimelineEvent.is_canonical.is_(False),
            TimelineEvent.session_id.in_(player_session_ids(session, case_id)),
        )
        for event in session.scalars(event_query).all():
            source_codes = tuple(
                evidence_names[str(value)]
                for value in event.source_evidence_ids
                if str(value) in evidence_names
            )
            entries.append(
                TimelineEntry(
                    id=event.id,
                    kind="reconstruction",
                    occurred_at=event.start_at,
                    title=event.title,
                    description=event.description,
                    location="Twoja rekonstrukcja",
                    evidence_codes=source_codes,
                    certainty=event.certainty,
                )
            )

        entries.sort(
            key=lambda item: (
                item.occurred_at is None,
                item.occurred_at.timestamp() if item.occurred_at else 0,
                item.kind,
                item.title.casefold(),
            )
        )
        return CaseTimeline(case_id, case.case_code, case.title, evidence, tuple(entries))


def add_reconstruction_event(
    case_id: UUID,
    *,
    title: str,
    description: str,
    occurred_at: datetime,
    evidence_id: UUID | None = None,
) -> UUID:
    title, description = title.strip(), description.strip()
    if not title or len(title) > 200:
        raise ValueError("Tytuł zdarzenia musi zawierać od 1 do 200 znaków.")
    if not description or len(description) > 3000:
        raise ValueError("Opis zdarzenia musi zawierać od 1 do 3000 znaków.")
    if occurred_at.tzinfo is None:
        raise ValueError("Wybierz datę i godzinę zdarzenia.")
    if not 1900 <= occurred_at.year <= 2100:
        raise ValueError("Data zdarzenia musi mieścić się między 1900 a 2100 rokiem.")

    with SessionLocal.begin() as session:
        if session.get(CaseRecord, case_id) is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        if evidence_id is not None:
            source = session.get(Evidence, evidence_id)
            if source is None or source.case_id != case_id:
                raise ValueError("Wybrany dowód nie należy do tej sprawy.")
        investigation = open_player_session(session, case_id)
        event = TimelineEvent(
            case_id=case_id,
            session_id=investigation.id,
            title=title,
            description=description,
            start_at=occurred_at,
            participants=[],
            source_evidence_ids=[str(evidence_id)] if evidence_id else [],
            certainty=0.5,
            is_canonical=False,
        )
        session.add(event)
        session.flush()
        return event.id


def delete_reconstruction_event(case_id: UUID, event_id: UUID) -> None:
    with SessionLocal.begin() as session:
        event = session.scalar(
            select(TimelineEvent).where(
                TimelineEvent.id == event_id,
                TimelineEvent.case_id == case_id,
                TimelineEvent.is_canonical.is_(False),
                TimelineEvent.session_id.in_(player_session_ids(session, case_id)),
            )
        )
        if event is None:
            raise LookupError("Nie znaleziono własnego zdarzenia do usunięcia.")
        session.delete(event)
