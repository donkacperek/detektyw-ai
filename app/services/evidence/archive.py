from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select

from app.database.models import CaseRecord, Evidence, EvidenceProgress, Location
from app.database.session import SessionLocal
from app.services.investigations.sessions import open_player_session, player_session_ids


@dataclass(frozen=True, slots=True)
class EvidenceArchiveItem:
    id: UUID
    code: str
    name: str
    description: str
    category: str
    location_name: str
    found_at: str
    related_people: tuple[str, ...]
    related_events: tuple[str, ...]
    importance: int
    source: str
    analysis_status: str
    detective_notes: str


@dataclass(frozen=True, slots=True)
class EvidenceArchive:
    case_code: str
    case_title: str
    items: tuple[EvidenceArchiveItem, ...]


def _human_key(value: object) -> str:
    return str(value).replace("_", " ").strip().title()


EVENT_LABELS = {
    "verify_original": "Potwierdzenie oryginału",
    "oskar_refuses_purchase": "Oskar wycofuje ofertę",
    "ewa_leaves_archive": "Wyjście Ewy z archiwum",
    "swap_disc": "Zamiana płyty",
    "oskar_at_reception": "Obecność w sali sponsorskiej",
    "jan_smoke_break": "Przerwa Jana",
    "stage_silence": "Cisza emisyjna",
    "leave_with_disc": "Wyjście z budynku",
    "discover_substitution": "Odkrycie zamiany",
    "fabricate_work_order": "Wystawienie zlecenia",
}


def list_case_evidence(case_id: UUID) -> EvidenceArchive:
    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        rows = session.execute(
            select(Evidence, Location)
            .outerjoin(Location, Evidence.location_id == Location.id)
            .where(Evidence.case_id == case_id)
            .order_by(Evidence.evidence_code)
        ).all()
        # Each player sees only their own analysis and notes; without saved
        # progress an item shows the case's starting status and no notes.
        own = {
            item.evidence_id: item
            for item in session.scalars(
                select(EvidenceProgress).where(
                    EvidenceProgress.session_id.in_(player_session_ids(session, case_id))
                )
            )
        }
        items = tuple(
            EvidenceArchiveItem(
                id=evidence.id,
                code=evidence.evidence_code,
                name=evidence.name,
                description=evidence.description,
                category=evidence.category,
                location_name=location.name if location else "Nieustalona",
                found_at=(
                    evidence.found_at.astimezone().strftime("%d.%m.%Y · %H:%M")
                    if evidence.found_at
                    else "Czas zabezpieczenia nieznany"
                ),
                related_people=tuple(_human_key(item) for item in evidence.related_people),
                related_events=tuple(EVENT_LABELS.get(str(item), _human_key(item)) for item in evidence.related_events),
                importance=evidence.importance,
                source=evidence.source,
                analysis_status=(
                    own[evidence.id].analysis_status
                    if evidence.id in own
                    else evidence.analysis_status
                ),
                detective_notes=own[evidence.id].detective_notes if evidence.id in own else "",
            )
            for evidence, location in rows
        )
        return EvidenceArchive(case.case_code, case.title, items)


def save_evidence_notes(evidence_id: UUID, notes: str, analysis_status: str) -> None:
    if analysis_status not in {"unexamined", "in_progress", "analyzed"}:
        raise ValueError("Nieznany status analizy dowodu.")
    if len(notes) > 5000:
        raise ValueError("Notatka może zawierać najwyżej 5000 znaków.")
    with SessionLocal.begin() as session:
        evidence = session.get(Evidence, evidence_id)
        if evidence is None:
            raise LookupError("Nie znaleziono wskazanego dowodu.")
        investigation = open_player_session(session, evidence.case_id)
        progress = session.scalar(
            select(EvidenceProgress)
            .where(
                EvidenceProgress.session_id == investigation.id,
                EvidenceProgress.evidence_id == evidence.id,
            )
            .with_for_update()
        )
        if progress is None:
            progress = EvidenceProgress(session_id=investigation.id, evidence_id=evidence.id)
            session.add(progress)
        progress.detective_notes = notes
        progress.analysis_status = analysis_status
