from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy import select

from app.database.models import Evidence, Interrogation, Message, Suspect, Witness
from app.database.session import SessionLocal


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
class InterrogationView:
    character_name: str
    occupation: str
    biography: str
    kind: Literal["suspect", "witness"]
    evidence: tuple[EvidenceChoice, ...]
    history: tuple[ConversationLine, ...]


def get_interrogation_view(
    case_id: UUID,
    character_id: UUID,
    kind: Literal["suspect", "witness"],
) -> InterrogationView:
    with SessionLocal() as session:
        if kind == "suspect":
            person = session.get(Suspect, character_id)
        else:
            person = session.get(Witness, character_id)
        if person is None or person.case_id != case_id:
            raise LookupError("Nie znaleziono tej postaci w wybranej sprawie.")

        if kind == "suspect":
            interview = session.scalar(
                select(Interrogation)
                .where(
                    Interrogation.case_id == case_id,
                    Interrogation.suspect_id == character_id,
                    Interrogation.status == "active",
                )
                .order_by(Interrogation.started_at.desc())
            )
        else:
            interview = session.scalar(
                select(Interrogation)
                .where(
                    Interrogation.case_id == case_id,
                    Interrogation.witness_id == character_id,
                    Interrogation.status == "active",
                )
                .order_by(Interrogation.started_at.desc())
            )

        evidence = tuple(
            EvidenceChoice(item.evidence_code, item.name)
            for item in session.scalars(
                select(Evidence)
                .where(Evidence.case_id == case_id)
                .order_by(Evidence.evidence_code)
            )
        )
        history: tuple[ConversationLine, ...] = ()
        if interview is not None:
            messages = session.scalars(
                select(Message)
                .where(Message.interrogation_id == interview.id)
                .order_by(Message.created_at)
            ).all()
            history = tuple(
                ConversationLine(
                    speaker=item.speaker,
                    content=item.content,
                    created_at=item.created_at.astimezone().strftime("%H:%M"),
                )
                for item in messages
            )
        return InterrogationView(
            character_name=person.full_name,
            occupation=person.occupation,
            biography=person.biography,
            kind=kind,
            evidence=evidence,
            history=history,
        )
