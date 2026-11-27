from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select

from app.database.models import (
    CaseRecord,
    Evidence,
    InvestigationSession,
    Location,
    Suspect,
    Witness,
)
from app.database.session import SessionLocal


@dataclass(frozen=True, slots=True)
class CaseSummary:
    id: UUID
    case_code: str
    title: str
    synopsis: str
    difficulty: int
    status: str
    estimated_minutes: int | None


@dataclass(frozen=True, slots=True)
class DashboardSummary:
    total_cases: int
    active_cases: int
    available_cases: int
    solved_cases: int


@dataclass(frozen=True, slots=True)
class DashboardNoteSummary:
    case_code: str
    case_title: str
    evidence_code: str
    evidence_name: str
    note: str


@dataclass(frozen=True, slots=True)
class CharacterSummary:
    id: UUID
    name: str
    occupation: str
    biography: str
    kind: str
    character_type: str


@dataclass(frozen=True, slots=True)
class LocationSummary:
    name: str
    description: str


@dataclass(frozen=True, slots=True)
class EvidenceSummary:
    code: str
    name: str
    description: str
    category: str
    location_name: str


@dataclass(frozen=True, slots=True)
class CaseDetails:
    summary: CaseSummary
    characters: tuple[CharacterSummary, ...]
    locations: tuple[LocationSummary, ...]
    evidence: tuple[EvidenceSummary, ...]
    active_session_id: UUID | None
    session_is_active: bool


def list_cases(search: str = "") -> list[CaseSummary]:
    statement = select(CaseRecord).order_by(CaseRecord.created_at.desc())
    if search.strip():
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            CaseRecord.title.ilike(pattern)
            | CaseRecord.case_code.ilike(pattern)
            | CaseRecord.synopsis.ilike(pattern)
        )

    with SessionLocal() as session:
        records = session.scalars(statement).all()
        return [
            CaseSummary(
                id=record.id,
                case_code=record.case_code,
                title=record.title,
                synopsis=record.synopsis,
                difficulty=record.difficulty,
                status=record.status,
                estimated_minutes=record.estimated_minutes,
            )
            for record in records
        ]


def get_dashboard_summary() -> DashboardSummary:
    with SessionLocal() as session:
        total, active, available, solved = session.execute(
            select(
                func.count(CaseRecord.id),
                func.count(CaseRecord.id).filter(CaseRecord.status == "active"),
                func.count(CaseRecord.id).filter(CaseRecord.status == "available"),
                func.count(CaseRecord.id).filter(CaseRecord.status == "solved"),
            )
        ).one()
        return DashboardSummary(total, active, available, solved)


def get_recent_dashboard_notes(limit: int = 3) -> list[DashboardNoteSummary]:
    with SessionLocal() as session:
        rows = session.execute(
            select(CaseRecord, Evidence)
            .join(Evidence, Evidence.case_id == CaseRecord.id)
            .where(func.length(func.trim(Evidence.detective_notes)) > 0)
            .order_by(Evidence.updated_at.desc())
            .limit(limit)
        ).all()
        return [
            DashboardNoteSummary(
                case_code=case.case_code,
                case_title=case.title,
                evidence_code=evidence.evidence_code,
                evidence_name=evidence.name,
                note=evidence.detective_notes,
            )
            for case, evidence in rows
        ]


def get_recent_cases(limit: int = 3, case_ids: list[UUID] | None = None) -> list[CaseSummary]:
    with SessionLocal() as session:
        if case_ids:
            rows = session.scalars(select(CaseRecord).where(CaseRecord.id.in_(case_ids))).all()
            by_id = {record.id: record for record in rows}
            records = [by_id[case_id] for case_id in case_ids if case_id in by_id][:limit]
        else:
            records = session.scalars(
                select(CaseRecord)
                .order_by(CaseRecord.updated_at.desc(), CaseRecord.created_at.desc())
                .limit(limit)
            ).all()
        return [
            CaseSummary(
                id=record.id,
                case_code=record.case_code,
                title=record.title,
                synopsis=record.synopsis,
                difficulty=record.difficulty,
                status=record.status,
                estimated_minutes=record.estimated_minutes,
            )
            for record in records
        ]


def check_database() -> str:
    from sqlalchemy import text

    with SessionLocal() as session:
        return str(session.scalar(text("SELECT current_database()")))


def get_case_details(case_id: UUID) -> CaseDetails:
    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")

        characters = [
            CharacterSummary(
                person.id,
                person.full_name,
                person.occupation,
                person.biography,
                "Podejrzany",
                "suspect",
            )
            for person in session.scalars(
                select(Suspect).where(Suspect.case_id == case_id).order_by(Suspect.full_name)
            )
        ]
        characters.extend(
            CharacterSummary(
                person.id,
                person.full_name,
                person.occupation,
                person.biography,
                "Świadek",
                "witness",
            )
            for person in session.scalars(
                select(Witness).where(Witness.case_id == case_id).order_by(Witness.full_name)
            )
        )
        locations = tuple(
            LocationSummary(item.name, item.description)
            for item in session.scalars(
                select(Location).where(Location.case_id == case_id).order_by(Location.name)
            )
        )
        evidence = tuple(
            EvidenceSummary(
                item.evidence_code,
                item.name,
                item.description,
                item.category,
                location.name if location else "Nieustalona",
            )
            for item, location in session.execute(
                select(Evidence, Location)
                .outerjoin(Location, Evidence.location_id == Location.id)
                .where(Evidence.case_id == case_id)
                .order_by(Evidence.evidence_code)
            )
        )
        active_session = session.scalar(
            select(InvestigationSession)
            .where(
                InvestigationSession.case_id == case_id,
                InvestigationSession.status.in_(("active", "paused")),
            )
            .order_by(InvestigationSession.last_activity_at.desc())
        )
        summary = CaseSummary(
            id=case.id,
            case_code=case.case_code,
            title=case.title,
            synopsis=case.synopsis,
            difficulty=case.difficulty,
            status=case.status,
            estimated_minutes=case.estimated_minutes,
        )
        return CaseDetails(
            summary=summary,
            characters=tuple(characters),
            locations=locations,
            evidence=evidence,
            active_session_id=active_session.id if active_session else None,
            session_is_active=active_session is not None and active_session.status == "active",
        )


def start_investigation(case_id: UUID) -> UUID:
    with SessionLocal.begin() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        if case.status in {"solved", "archived"}:
            raise ValueError("Ta sprawa nie jest już dostępna do prowadzenia.")

        current = session.scalar(
            select(InvestigationSession)
            .where(
                InvestigationSession.case_id == case_id,
                InvestigationSession.status.in_(("active", "paused")),
            )
            .order_by(InvestigationSession.last_activity_at.desc())
        )
        now = datetime.now(timezone.utc)
        if current is None:
            current = InvestigationSession(case_id=case_id, status="active", board_layout={})
            session.add(current)
        else:
            current.status = "active"
            current.last_activity_at = now
        case.status = "active"
        session.flush()
        return current.id
