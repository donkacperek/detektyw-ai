"""The final case report (protokół zamknięcia sprawy).

To close a case the player files a report naming the culprit, the evidence the
accusation rests on and the people who were questioned. Filing is final: the
investigation becomes ``submitted``, conversations can no longer continue and
the report's score becomes the player's result for the case on the leaderboard.

Scoring (out of 100):

=====================================================  ======
Part                                                   Points
=====================================================  ======
Correct culprit                                        50
Key evidence cited (wrong picks cost half a hit each)  30
Key people questioned and listed in the report         20
=====================================================  ======
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import (
    CaseRecord,
    CaseScenario,
    CaseSolution,
    Evidence,
    EvidenceProgress,
    InvestigationSession,
    Interrogation,
    Message,
    Suspect,
    Witness,
)
from app.database.session import SessionLocal
from app.services.accounts.current import current_player
from app.services.cases.scenario_schema import CaseScenarioPackage
from app.services.investigations.sessions import find_player_session


REPORT_WEIGHTS = {"culprit": 50, "evidence": 30, "people": 20}
MAX_TEXT = 4000


class ReportError(ValueError):
    """The report cannot be filed as it stands."""

    @property
    def user_message(self) -> str:
        return str(self)


@dataclass(frozen=True, slots=True)
class ReportEvidence:
    code: str
    name: str
    category: str
    analyzed: bool


@dataclass(frozen=True, slots=True)
class ReportPerson:
    id: UUID
    kind: str
    name: str
    occupation: str
    questioned: bool


@dataclass(frozen=True, slots=True)
class ReportScorePart:
    key: str
    label: str
    points: int
    max_points: int
    detail: str


@dataclass(frozen=True, slots=True)
class FiledReport:
    filed_at: datetime
    culprit_id: UUID | None
    culprit_name: str
    culprit_correct: bool
    evidence_codes: tuple[str, ...]
    questioned_ids: tuple[UUID, ...]
    motive: str
    reconstruction: str
    score: int
    parts: tuple[ReportScorePart, ...]
    true_culprit_name: str
    truth_motive: str
    truth_method: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReportForm:
    case_id: UUID
    case_code: str
    case_title: str
    detective: str
    started: bool
    can_file: bool
    evidence: tuple[ReportEvidence, ...]
    people: tuple[ReportPerson, ...]
    filed: FiledReport | None


def get_report_form(case_id: UUID) -> ReportForm:
    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        investigation = find_player_session(session, case_id, statuses=None)
        evidence_rows = session.scalars(
            select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.evidence_code)
        ).all()
        statuses = {}
        if investigation is not None:
            statuses = {
                evidence_id: status
                for evidence_id, status in session.execute(
                    select(EvidenceProgress.evidence_id, EvidenceProgress.analysis_status).where(
                        EvidenceProgress.session_id == investigation.id
                    )
                )
            }
        evidence = tuple(
            ReportEvidence(
                item.evidence_code,
                item.name,
                item.category,
                statuses.get(item.id, item.analysis_status) == "analyzed",
            )
            for item in evidence_rows
        )
        questioned = _questioned_ids(session, investigation)
        people = tuple(
            ReportPerson(person.id, kind, person.full_name, person.occupation, person.id in questioned)
            for kind, person in _people(session, case_id)
        )
        player = current_player()
        filed = _filed_report(session, investigation, case_id)
        return ReportForm(
            case_id=case.id,
            case_code=case.case_code,
            case_title=case.title,
            detective=player.nickname if player else "",
            started=investigation is not None,
            can_file=investigation is not None
            and investigation.status in ("active", "paused")
            and filed is None,
            evidence=evidence,
            people=people,
            filed=filed,
        )


def submit_report(
    case_id: UUID,
    *,
    culprit_id: UUID | None,
    evidence_codes: list[str],
    questioned_ids: list[UUID],
    motive: str = "",
    reconstruction: str = "",
) -> FiledReport:
    motive, reconstruction = motive.strip(), reconstruction.strip()
    if culprit_id is None:
        raise ReportError("Wskaż sprawcę, zanim złożysz raport.")
    if not evidence_codes:
        raise ReportError("Wskaż przynajmniej jeden dowód, na którym opierasz oskarżenie.")
    if len(motive) > MAX_TEXT or len(reconstruction) > MAX_TEXT:
        raise ReportError(f"Opis może mieć najwyżej {MAX_TEXT} znaków.")

    with SessionLocal.begin() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        investigation = find_player_session(session, case_id, statuses=None, lock=True)
        if investigation is None:
            raise ReportError("Najpierw rozpocznij śledztwo w tej sprawie.")
        if investigation.status not in ("active", "paused") or _solution_row(
            session, investigation.id
        ):
            raise ReportError("Raport w tej sprawie został już złożony.")
        suspect = session.get(Suspect, culprit_id)
        if suspect is None or suspect.case_id != case_id:
            raise ReportError("Wskazany sprawca nie jest podejrzanym w tej sprawie.")
        known_codes = set(
            session.scalars(select(Evidence.evidence_code).where(Evidence.case_id == case_id))
        )
        chosen_codes = sorted(set(evidence_codes))
        if not set(chosen_codes) <= known_codes:
            raise ReportError("Raport wskazuje dowód spoza akt tej sprawy.")
        questioned = _questioned_ids(session, investigation)
        chosen_people = sorted(set(questioned_ids), key=str)
        if not set(chosen_people) <= questioned:
            raise ReportError("W raporcie można wpisać tylko osoby, które naprawdę przesłuchano.")

        scenario = _scenario(session, case_id)
        parts = _score(scenario, suspect.full_name, chosen_codes, chosen_people, session, case_id)
        score = max(0, min(100, sum(part.points for part in parts)))
        now = datetime.now(timezone.utc)
        session.add(
            CaseSolution(
                case_id=case_id,
                session_id=investigation.id,
                chosen_suspect_id=suspect.id,
                motive=motive,
                event_reconstruction=reconstruction,
                evidence_ids=chosen_codes,
                contradictions_explained={"questioned_ids": [str(item) for item in chosen_people]},
                score_breakdown={
                    part.key: {
                        "points": part.points,
                        "max": part.max_points,
                        "label": part.label,
                        "detail": part.detail,
                    }
                    for part in parts
                },
                score=score,
                submitted_at=now,
            )
        )
        investigation.status = "submitted"
        investigation.last_activity_at = now
        for conversation in session.scalars(
            select(Interrogation).where(
                Interrogation.investigation_session_id == investigation.id,
                Interrogation.status != "closed",
            )
        ):
            conversation.status = "closed"
            conversation.ended_at = now
        session.flush()
        filed = _filed_report(session, investigation, case_id)
        assert filed is not None
        return filed


def solution_score(session: Session, investigation_id: UUID) -> int | None:
    """The filed report's score for an investigation, if one was filed."""
    row = _solution_row(session, investigation_id)
    return row.score if row is not None else None


def _solution_row(session: Session, investigation_id: UUID) -> CaseSolution | None:
    return session.scalar(
        select(CaseSolution)
        .where(CaseSolution.session_id == investigation_id, CaseSolution.submitted_at.is_not(None))
        .order_by(CaseSolution.submitted_at.desc())
    )


def _scenario(session: Session, case_id: UUID) -> CaseScenarioPackage:
    canonical = session.scalar(select(CaseScenario).where(CaseScenario.case_id == case_id))
    if canonical is None:
        raise RuntimeError("Sprawa nie ma zapisanej prawdy kanonicznej.")
    return CaseScenarioPackage.model_validate(canonical.canonical_truth)


def _people(session: Session, case_id: UUID) -> list[tuple[str, Suspect | Witness]]:
    people: list[tuple[str, Suspect | Witness]] = [
        ("suspect", person)
        for person in session.scalars(
            select(Suspect).where(Suspect.case_id == case_id).order_by(Suspect.full_name)
        )
    ]
    people.extend(
        ("witness", person)
        for person in session.scalars(
            select(Witness).where(Witness.case_id == case_id).order_by(Witness.full_name)
        )
    )
    return people


def _questioned_ids(session: Session, investigation: InvestigationSession | None) -> set[UUID]:
    if investigation is None:
        return set()
    rows = session.execute(
        select(Interrogation.suspect_id, Interrogation.witness_id)
        .join(Message, Message.interrogation_id == Interrogation.id)
        .where(
            Interrogation.investigation_session_id == investigation.id,
            Message.speaker == "character",
        )
        .distinct()
    ).all()
    return {suspect or witness for suspect, witness in rows if suspect or witness}


def _key_people(scenario: CaseScenarioPackage) -> set[str]:
    """Names of the people whose testimony matters for the solution."""
    criteria = scenario.solution_criteria
    lie_owner = {lie.key: lie.character_key for lie in scenario.lies}
    keys = {criteria.culprit_key}
    for contradiction in scenario.contradictions:
        if contradiction.key in criteria.required_contradiction_keys:
            keys.add(lie_owner[contradiction.lie_key])
    names = {item.key: item.full_name for item in scenario.characters}
    return {names[key] for key in keys if key in names}


def _score(
    scenario: CaseScenarioPackage,
    culprit_name: str,
    evidence_codes: list[str],
    questioned_ids: list[UUID],
    session: Session,
    case_id: UUID,
) -> tuple[ReportScorePart, ...]:
    names = {item.key: item.full_name for item in scenario.characters}
    true_culprit = names[scenario.truth.culprit_key]
    culprit_ok = culprit_name == true_culprit

    required = set(scenario.solution_criteria.required_evidence_keys)
    hits = len(required & set(evidence_codes))
    misses = len(set(evidence_codes) - required)
    evidence_ratio = max(0.0, (hits - 0.5 * misses) / len(required)) if required else 1.0
    evidence_points = round(REPORT_WEIGHTS["evidence"] * min(1.0, evidence_ratio))

    key_people = _key_people(scenario)
    listed_names = {
        person.full_name
        for _kind, person in _people(session, case_id)
        if person.id in set(questioned_ids)
    }
    people_hits = len(key_people & listed_names)
    people_points = (
        round(REPORT_WEIGHTS["people"] * people_hits / len(key_people)) if key_people else 0
    )
    return (
        ReportScorePart(
            "culprit",
            "Wskazanie sprawcy",
            REPORT_WEIGHTS["culprit"] if culprit_ok else 0,
            REPORT_WEIGHTS["culprit"],
            "prawidłowe" if culprit_ok else "błędne",
        ),
        ReportScorePart(
            "evidence",
            "Dowody w oskarżeniu",
            evidence_points,
            REPORT_WEIGHTS["evidence"],
            f"trafione {hits} z {len(required)} kluczowych"
            + (f", chybione {misses}" if misses else ""),
        ),
        ReportScorePart(
            "people",
            "Przesłuchania kluczowych osób",
            people_points,
            REPORT_WEIGHTS["people"],
            f"{people_hits} z {len(key_people)} kluczowych osób",
        ),
    )


def _filed_report(
    session: Session, investigation: InvestigationSession | None, case_id: UUID
) -> FiledReport | None:
    if investigation is None:
        return None
    row = _solution_row(session, investigation.id)
    if row is None or row.submitted_at is None:
        return None
    scenario = _scenario(session, case_id)
    names = {item.key: item.full_name for item in scenario.characters}
    true_culprit = names[scenario.truth.culprit_key]
    suspect = session.get(Suspect, row.chosen_suspect_id) if row.chosen_suspect_id else None
    breakdown = row.score_breakdown or {}
    parts = tuple(
        ReportScorePart(
            key,
            str(value.get("label", key)),
            int(value.get("points", 0)),
            int(value.get("max", REPORT_WEIGHTS.get(key, 0))),
            str(value.get("detail", "")),
        )
        for key, value in breakdown.items()
        if isinstance(value, dict)
    )
    questioned = (row.contradictions_explained or {}).get("questioned_ids", [])
    return FiledReport(
        filed_at=row.submitted_at,
        culprit_id=row.chosen_suspect_id,
        culprit_name=suspect.full_name if suspect else "—",
        culprit_correct=suspect is not None and suspect.full_name == true_culprit,
        evidence_codes=tuple(str(code) for code in row.evidence_ids or []),
        questioned_ids=tuple(UUID(str(item)) for item in questioned if item),
        motive=row.motive,
        reconstruction=row.event_reconstruction,
        score=int(row.score or 0),
        parts=parts,
        true_culprit_name=true_culprit,
        truth_motive=scenario.truth.motive_explanation,
        truth_method=tuple(scenario.truth.method_steps),
    )
