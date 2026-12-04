"""How far each player has got in solving each case, and the leaderboard.

The percentage is computed from what the player has actually saved in their own
investigation, using the case's solution criteria so that work on the evidence
and contradictions that matter counts most:

=====================================================  ======
Part                                                   Weight
=====================================================  ======
Key evidence marked as analysed                        30 %
Key contradictions exposed in interrogations           25 %
Characters questioned (at least one answer)            20 %
Key evidence tied with a red string on the board       15 %
Own conclusions written down (up to 5 notes)           10 %
=====================================================  ======

Once the player files the final case report (see
``app.services.investigations.report``) the report's score replaces this
estimate: the case is closed and its result is final.

Notes count journal entries, timeline reconstructions, notes pinned on the board
and evidence notes. Nothing is stored: the value is always recomputed from the
saved investigation, so it cannot drift from what the player really did.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import (
    CaseRecord,
    CaseScenario,
    CharacterMemory,
    DetectiveNote,
    DetectiveProfile,
    Evidence,
    EvidenceProgress,
    InvestigationSession,
    Interrogation,
    Message,
    Suspect,
    TimelineEvent,
    Witness,
)
from app.database.session import SessionLocal
from app.services.accounts.current import current_player
from app.services.investigations.report import solution_score


WEIGHTS = {
    "evidence": 30,
    "contradictions": 25,
    "interrogations": 20,
    "board": 15,
    "notes": 10,
}
NOTES_FOR_FULL_SCORE = 5

PART_LABELS = {
    "evidence": "Kluczowe dowody przeanalizowane",
    "contradictions": "Ujawnione sprzeczności",
    "interrogations": "Przesłuchane postacie",
    "board": "Dowody połączone na tablicy",
    "notes": "Własne wnioski i notatki",
}


@dataclass(frozen=True, slots=True)
class ProgressPart:
    key: str
    label: str
    done: int
    total: int
    weight: int

    @property
    def points(self) -> float:
        return self.weight * (min(self.done, self.total) / self.total) if self.total else 0.0


@dataclass(frozen=True, slots=True)
class CaseProgress:
    case_id: UUID
    case_code: str
    case_title: str
    percent: int
    started: bool
    parts: tuple[ProgressPart, ...]
    last_activity_at: datetime | None
    report_score: int | None = None


@dataclass(frozen=True, slots=True)
class LeaderboardRow:
    rank: int
    profile_id: UUID
    nickname: str
    percent: int
    cases_started: int
    cases_total: int
    last_activity_at: datetime | None
    is_current: bool


@dataclass(frozen=True, slots=True)
class CaseChoice:
    id: UUID
    code: str
    title: str


@dataclass(frozen=True, slots=True)
class Leaderboard:
    cases: tuple[CaseChoice, ...]
    case_id: UUID | None
    rows: tuple[LeaderboardRow, ...]
    my_progress: tuple[CaseProgress, ...]


@dataclass(frozen=True, slots=True)
class _CaseFacts:
    id: UUID
    code: str
    title: str
    evidence_code_by_id: dict[str, str]
    default_status_by_id: dict[str, str]
    key_evidence: frozenset[str]
    key_contradictions: frozenset[str]
    character_count: int


def _case_facts(session: Session, case: CaseRecord) -> _CaseFacts:
    evidence = session.execute(
        select(Evidence.id, Evidence.evidence_code, Evidence.analysis_status).where(
            Evidence.case_id == case.id
        )
    ).all()
    code_by_id = {str(item_id): code for item_id, code, _status in evidence}
    criteria = session.scalar(
        select(CaseScenario.solution_criteria).where(CaseScenario.case_id == case.id)
    ) or {}
    all_codes = frozenset(code_by_id.values())
    key_evidence = frozenset(
        str(key) for key in criteria.get("required_evidence_keys", []) if str(key) in all_codes
    ) or all_codes
    key_contradictions = frozenset(str(key) for key in criteria.get("required_contradiction_keys", []))
    characters = (session.scalar(
        select(func.count()).select_from(Suspect).where(Suspect.case_id == case.id)
    ) or 0) + (session.scalar(
        select(func.count()).select_from(Witness).where(Witness.case_id == case.id)
    ) or 0)
    return _CaseFacts(
        id=case.id,
        code=case.case_code,
        title=case.title,
        evidence_code_by_id=code_by_id,
        default_status_by_id={str(item_id): status for item_id, _code, status in evidence},
        key_evidence=key_evidence,
        key_contradictions=key_contradictions,
        character_count=characters,
    )


def _session_progress(
    session: Session, facts: _CaseFacts, investigation: InvestigationSession | None
) -> CaseProgress:
    if investigation is None:
        parts = tuple(
            ProgressPart(key, PART_LABELS[key], 0, total, WEIGHTS[key])
            for key, total in (
                ("evidence", len(facts.key_evidence)),
                ("contradictions", len(facts.key_contradictions)),
                ("interrogations", facts.character_count),
                ("board", len(facts.key_evidence)),
                ("notes", NOTES_FOR_FULL_SCORE),
            )
        )
        return CaseProgress(facts.id, facts.code, facts.title, 0, False, parts, None)

    sid = investigation.id
    saved = {
        str(evidence_id): (status, notes)
        for evidence_id, status, notes in session.execute(
            select(
                EvidenceProgress.evidence_id,
                EvidenceProgress.analysis_status,
                EvidenceProgress.detective_notes,
            ).where(EvidenceProgress.session_id == sid)
        )
    }
    analyzed = {
        facts.evidence_code_by_id[evidence_id]
        for evidence_id, default in facts.default_status_by_id.items()
        if saved.get(evidence_id, (default, ""))[0] == "analyzed"
    }

    exposed: set[str] = set()
    for memory in session.scalars(
        select(CharacterMemory.memory_data).where(CharacterMemory.session_id == sid)
    ):
        values = (memory or {}).get("contradiction_keys", [])
        if isinstance(values, list):
            exposed.update(str(value) for value in values)

    questioned = session.execute(
        select(Interrogation.suspect_id, Interrogation.witness_id)
        .join(Message, Message.interrogation_id == Interrogation.id)
        .where(Interrogation.investigation_session_id == sid, Message.speaker == "character")
        .distinct()
    ).all()
    questioned_people = {suspect or witness for suspect, witness in questioned}

    layout = investigation.board_layout or {}
    tied: set[str] = set()
    for link in layout.get("connections", []) if isinstance(layout.get("connections"), list) else []:
        if isinstance(link, dict):
            for end in (link.get("source"), link.get("target")):
                code = facts.evidence_code_by_id.get(str(end))
                if code:
                    tied.add(code)

    board_notes = layout.get("notes", [])
    notes = (
        (session.scalar(
            select(func.count()).select_from(DetectiveNote).where(DetectiveNote.session_id == sid)
        ) or 0)
        + (session.scalar(
            select(func.count()).select_from(TimelineEvent).where(TimelineEvent.session_id == sid)
        ) or 0)
        + (len(board_notes) if isinstance(board_notes, list) else 0)
        + sum(1 for _status, text in saved.values() if text.strip())
    )

    parts = (
        ProgressPart("evidence", PART_LABELS["evidence"], len(analyzed & facts.key_evidence),
                     len(facts.key_evidence), WEIGHTS["evidence"]),
        ProgressPart("contradictions", PART_LABELS["contradictions"],
                     len(exposed & facts.key_contradictions), len(facts.key_contradictions),
                     WEIGHTS["contradictions"]),
        ProgressPart("interrogations", PART_LABELS["interrogations"], len(questioned_people),
                     facts.character_count, WEIGHTS["interrogations"]),
        ProgressPart("board", PART_LABELS["board"], len(tied & facts.key_evidence),
                     len(facts.key_evidence), WEIGHTS["board"]),
        ProgressPart("notes", PART_LABELS["notes"], min(notes, NOTES_FOR_FULL_SCORE),
                     NOTES_FOR_FULL_SCORE, WEIGHTS["notes"]),
    )
    # Parts with nothing to measure (e.g. a case without contradictions) do not
    # lower the score: the remaining weights are scaled up to 100 %.
    weight = sum(part.weight for part in parts if part.total)
    percent = round(100 * sum(part.points for part in parts) / weight) if weight else 0
    report_score = (
        solution_score(session, sid) if investigation.status in ("submitted", "completed") else None
    )
    if report_score is not None:
        percent = report_score
    return CaseProgress(
        facts.id, facts.code, facts.title, max(0, min(100, percent)), True, parts,
        investigation.last_activity_at, report_score,
    )


def _playable_cases(session: Session) -> list[CaseRecord]:
    return list(
        session.scalars(
            select(CaseRecord)
            .where(CaseRecord.status != "archived")
            .order_by(CaseRecord.case_code)
        )
    )


def get_case_progress(profile_id: UUID, case_id: UUID) -> CaseProgress:
    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        investigation = session.scalar(
            select(InvestigationSession).where(
                InvestigationSession.case_id == case_id,
                InvestigationSession.profile_id == profile_id,
            )
        )
        return _session_progress(session, _case_facts(session, case), investigation)


def get_leaderboard(case_id: UUID | None = None) -> Leaderboard:
    """Rank all accounts by their solving progress.

    With ``case_id`` the ranking uses that case only; otherwise it is the average
    over the whole pool of cases, counting cases not yet opened as 0 %.
    """
    me = current_player()
    with SessionLocal() as session:
        cases = _playable_cases(session)
        facts = {case.id: _case_facts(session, case) for case in cases}
        ranked_cases = [case_id] if case_id in facts else list(facts)

        sessions_by_profile: dict[UUID, dict[UUID, InvestigationSession]] = {}
        for investigation in session.scalars(
            select(InvestigationSession).where(InvestigationSession.profile_id.is_not(None))
        ):
            if investigation.case_id in facts:
                sessions_by_profile.setdefault(investigation.profile_id, {})[
                    investigation.case_id
                ] = investigation

        entries: list[tuple[int, int, datetime | None, DetectiveProfile]] = []
        my_progress: tuple[CaseProgress, ...] = ()
        for profile in session.scalars(select(DetectiveProfile)):
            own = sessions_by_profile.get(profile.id, {})
            progress = {
                cid: _session_progress(session, facts[cid], own.get(cid)) for cid in facts
            }
            if me is not None and profile.id == me.id:
                my_progress = tuple(progress[cid] for cid in facts)
            values = [progress[cid].percent for cid in ranked_cases]
            percent = round(sum(values) / len(values)) if values else 0
            started = sum(1 for cid in ranked_cases if progress[cid].started)
            activity = [
                progress[cid].last_activity_at
                for cid in ranked_cases
                if progress[cid].last_activity_at is not None
            ]
            entries.append((percent, started, max(activity) if activity else None, profile))

        # Higher progress first; on a tie whoever reached it earlier (older last
        # activity) ranks higher, accounts that never played go last, then by name.
        entries.sort(
            key=lambda item: (
                -item[0],
                item[2] is None,
                item[2].timestamp() if item[2] else 0,
                item[3].display_name.casefold(),
            )
        )
        rows: list[LeaderboardRow] = []
        previous: int | None = None
        rank = 0
        for position, (percent, started, activity, profile) in enumerate(entries, start=1):
            if percent != previous:
                rank, previous = position, percent
            rows.append(
                LeaderboardRow(
                    rank=rank,
                    profile_id=profile.id,
                    nickname=profile.display_name,
                    percent=percent,
                    cases_started=started,
                    cases_total=len(ranked_cases),
                    last_activity_at=activity,
                    is_current=me is not None and profile.id == me.id,
                )
            )
        return Leaderboard(
            cases=tuple(CaseChoice(case.id, case.case_code, case.title) for case in cases),
            case_id=case_id if case_id in facts else None,
            rows=tuple(rows),
            my_progress=my_progress,
        )
