from dataclasses import dataclass
from datetime import datetime, timezone
from math import isfinite
from uuid import UUID

from sqlalchemy import select

from app.database.models import CaseRecord, Evidence, InvestigationSession, Location
from app.database.session import SessionLocal


@dataclass(frozen=True, slots=True)
class BoardEvidence:
    id: UUID
    code: str
    name: str
    description: str
    category: str
    location_name: str
    importance: int


@dataclass(frozen=True, slots=True)
class DeductionBoard:
    case_id: UUID
    session_id: UUID
    case_code: str
    case_title: str
    evidence: tuple[BoardEvidence, ...]
    layout: dict[str, object]


def open_deduction_board(case_id: UUID) -> DeductionBoard:
    """Open a saved board or start an investigation for a case with no session."""
    with SessionLocal.begin() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        investigation = session.scalar(
            select(InvestigationSession)
            .where(
                InvestigationSession.case_id == case_id,
                InvestigationSession.status.in_(("active", "paused")),
            )
            .order_by(InvestigationSession.last_activity_at.desc())
        )
        if investigation is None:
            if case.status in {"solved", "archived"}:
                investigation = session.scalar(
                    select(InvestigationSession)
                    .where(InvestigationSession.case_id == case_id)
                    .order_by(InvestigationSession.last_activity_at.desc())
                )
                if investigation is None:
                    raise ValueError("Zamknięta sprawa nie ma zapisanej tablicy dedukcji.")
            else:
                investigation = InvestigationSession(case_id=case_id, status="active", board_layout={})
                session.add(investigation)
                case.status = "active"
        else:
            investigation.status = "active"
            investigation.last_activity_at = datetime.now(timezone.utc)
            case.status = "active"

        evidence_rows = session.execute(
            select(Evidence, Location)
            .outerjoin(Location, Evidence.location_id == Location.id)
            .where(Evidence.case_id == case_id)
            .order_by(Evidence.evidence_code)
        ).all()
        items = tuple(
            BoardEvidence(
                id=evidence.id,
                code=evidence.evidence_code,
                name=evidence.name,
                description=evidence.description,
                category=evidence.category,
                location_name=location.name if location else "Nieustalona",
                importance=evidence.importance,
            )
            for evidence, location in evidence_rows
        )
        session.flush()
        return DeductionBoard(
            case_id=case.id,
            session_id=investigation.id,
            case_code=case.case_code,
            case_title=case.title,
            evidence=items,
            layout=dict(investigation.board_layout or {}),
        )


def save_deduction_layout(session_id: UUID, layout: dict[str, object]) -> None:
    """Persist only board positions, player links and player-written notes."""
    with SessionLocal.begin() as session:
        investigation = session.get(InvestigationSession, session_id)
        if investigation is None:
            raise LookupError("Nie znaleziono aktywnej sesji śledztwa.")
        evidence_ids = {
            str(item)
            for item in session.scalars(
                select(Evidence.id).where(Evidence.case_id == investigation.case_id)
            )
        }

        raw_positions = layout.get("positions", {})
        positions: dict[str, list[float]] = {}
        if isinstance(raw_positions, dict):
            for key, value in raw_positions.items():
                if str(key) not in evidence_ids or not isinstance(value, (tuple, list)) or len(value) != 2:
                    continue
                try:
                    x, y = float(value[0]), float(value[1])
                except (TypeError, ValueError):
                    continue
                if isfinite(x) and isfinite(y) and 0 <= x <= 20000 and 0 <= y <= 20000:
                    positions[str(key)] = [round(x, 1), round(y, 1)]

        raw_links = layout.get("connections", [])
        links: list[dict[str, str]] = []
        if isinstance(raw_links, list):
            for link in raw_links[:500]:
                if not isinstance(link, dict):
                    continue
                source, target = str(link.get("source", "")), str(link.get("target", ""))
                if source in evidence_ids and target in evidence_ids and source != target:
                    links.append({"source": source, "target": target})

        raw_notes = layout.get("notes", [])
        notes: list[dict[str, object]] = []
        if isinstance(raw_notes, list):
            for note in raw_notes[:200]:
                if not isinstance(note, dict):
                    continue
                title, body = str(note.get("title", ""))[:100], str(note.get("body", ""))[:3000]
                try:
                    x, y = float(note.get("x", 0)), float(note.get("y", 0))
                except (TypeError, ValueError):
                    continue
                if title and body and isfinite(x) and isfinite(y) and 0 <= x <= 20000 and 0 <= y <= 20000:
                    notes.append({"title": title, "body": body, "x": round(x, 1), "y": round(y, 1)})

        raw_layers = layout.get("layers", {})
        layers: dict[str, float] = {}
        if isinstance(raw_layers, dict):
            for key, value in list(raw_layers.items())[:700]:
                key = str(key)
                valid_note_key = key.startswith("note:") and key[5:].isdigit() and int(key[5:]) < len(notes)
                if key not in evidence_ids and not valid_note_key:
                    continue
                try:
                    layer = float(value)
                except (TypeError, ValueError):
                    continue
                if isfinite(layer) and -4 <= layer <= 10_000:
                    layers[key] = layer

        investigation.board_layout = {
            "positions": positions,
            "layers": layers,
            "connections": links,
            "notes": notes,
        }
        investigation.last_activity_at = datetime.now(timezone.utc)
