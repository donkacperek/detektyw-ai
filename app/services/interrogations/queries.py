from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select

from app.database.models import (
    CaseScenario,
    Evidence,
    InvestigationSession,
    Interrogation,
    Message,
    Suspect,
    Witness,
)
from app.database.session import SessionLocal
from app.services.cases.scenario_schema import CaseScenarioPackage
from app.services.interrogations.personality import resolve_gender
from app.services.interrogations.state import initial_state
from app.services.investigations.sessions import find_player_session, player_session_ids


CharacterKind = Literal["suspect", "witness"]


@dataclass(frozen=True, slots=True)
class EvidenceChoice:
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class ConversationLine:
    speaker: Literal["detective", "character", "system"]
    content: str
    created_at: str


@dataclass(frozen=True, slots=True)
class ConversationChoice:
    id: UUID
    label: str
    status: Literal["active", "paused", "closed"]
    investigation_session_id: UUID | None
    can_continue: bool


@dataclass(frozen=True, slots=True)
class InterrogationView:
    character_name: str
    occupation: str
    biography: str
    kind: CharacterKind
    gender: str
    evidence: tuple[EvidenceChoice, ...]
    history: tuple[ConversationLine, ...]
    conversation_id: UUID | None
    conversation_status: str | None
    conversations: tuple[ConversationChoice, ...]
    can_continue: bool
    can_start_new: bool
    conversation_state: dict[str, float]


def get_interrogation_view(
    case_id: UUID,
    character_id: UUID,
    kind: CharacterKind,
    conversation_id: UUID | None = None,
) -> InterrogationView:
    with SessionLocal() as session:
        person = session.get(Suspect if kind == "suspect" else Witness, character_id)
        if person is None or person.case_id != case_id:
            raise LookupError("Nie znaleziono tej postaci w wybranej sprawie.")

        case_scenario = session.scalar(
            select(CaseScenario).where(CaseScenario.case_id == case_id)
        )
        gender = "unspecified"
        if case_scenario is not None and case_scenario.is_locked:
            package = CaseScenarioPackage.model_validate(case_scenario.canonical_truth)
            profile = next(
                (
                    character
                    for character in package.characters
                    if character.kind == kind and character.full_name == person.full_name
                ),
                None,
            )
            if profile is not None:
                gender = resolve_gender(profile)

        active_investigation = find_player_session(session, case_id, statuses=("active",))
        person_filter = (
            Interrogation.suspect_id == character_id
            if kind == "suspect"
            else Interrogation.witness_id == character_id
        )
        conversations = session.scalars(
            select(Interrogation)
            .where(
                Interrogation.case_id == case_id,
                person_filter,
                Interrogation.investigation_session_id.in_(player_session_ids(session, case_id)),
            )
            .order_by(Interrogation.started_at.asc(), Interrogation.id.asc())
        ).all()

        choices: list[ConversationChoice] = []
        for index, item in enumerate(conversations, start=1):
            count = session.scalar(
                select(func.count()).select_from(Message).where(Message.interrogation_id == item.id)
            ) or 0
            investigation = session.get(InvestigationSession, item.investigation_session_id)
            can_continue = (
                item.status != "closed"
                and investigation is not None
                and investigation.status == "active"
            )
            stamp = _format_timestamp(item.started_at)
            choices.append(
                ConversationChoice(
                    id=item.id,
                    label=f"{index:02d}  ·  {stamp}  ·  {count} wiadomości",
                    status=item.status,
                    investigation_session_id=item.investigation_session_id,
                    can_continue=can_continue,
                )
            )

        selected = None
        if conversation_id is not None:
            selected = next((item for item in conversations if item.id == conversation_id), None)
            if selected is None:
                raise LookupError("To przesłuchanie nie należy do tej sprawy i postaci.")
        elif active_investigation is not None:
            selected = next(
                (
                    item
                    for item in reversed(conversations)
                    if item.investigation_session_id == active_investigation.id
                    and item.status == "active"
                ),
                None,
            )
            if selected is None:
                selected = next(
                    (
                        item
                        for item in reversed(conversations)
                        if item.investigation_session_id == active_investigation.id
                        and item.status == "paused"
                    ),
                    None,
                )

        history: tuple[ConversationLine, ...] = ()
        state: dict[str, float]
        can_continue = False
        if selected is not None:
            messages = session.scalars(
                select(Message)
                .where(Message.interrogation_id == selected.id)
                .order_by(Message.sequence_no)
            ).all()
            history = tuple(
                ConversationLine(
                    speaker=item.speaker,
                    content=item.content,
                    created_at=item.created_at.astimezone().strftime("%H:%M"),
                )
                for item in messages
            )
            snapshot = selected.context_snapshot or {}
            state = _valid_state(snapshot.get("state"), person.attitude, person.stress_level)
            selected_investigation = session.get(
                InvestigationSession, selected.investigation_session_id
            )
            can_continue = (
                selected.status != "closed"
                and selected_investigation is not None
                and selected_investigation.status == "active"
            )
        else:
            state = initial_state(person.attitude, person.stress_level)

        evidence = tuple(
            EvidenceChoice(item.evidence_code, item.name)
            for item in session.scalars(
                select(Evidence)
                .where(Evidence.case_id == case_id)
                .order_by(Evidence.evidence_code)
            )
        )
        return InterrogationView(
            character_name=person.full_name,
            occupation=person.occupation,
            biography=person.biography,
            kind=kind,
            gender=gender,
            evidence=evidence,
            history=history,
            conversation_id=selected.id if selected is not None else None,
            conversation_status=selected.status if selected is not None else None,
            conversations=tuple(choices),
            can_continue=can_continue,
            can_start_new=active_investigation is not None,
            conversation_state=state,
        )


def _format_timestamp(value: datetime) -> str:
    return value.astimezone().strftime("%d.%m.%Y %H:%M")


def _valid_state(value: object, attitude: str, stress: float) -> dict[str, float]:
    return initial_state(attitude, stress, value)
