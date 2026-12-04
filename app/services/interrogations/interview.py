from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import func, select

from app.ai.errors import (
    AIConfigurationError,
    AIRequestError,
    AIResponseError,
    AITransientError,
)
from app.ai.orchestrator import AIOrchestrator, AIResult
from app.ai.settings import get_ai_preferences
from app.database.models import (
    CaseRecord,
    CaseScenario,
    CharacterMemory,
    Evidence,
    InvestigationSession,
    Interrogation,
    Message,
    Suspect,
    Witness,
    WitnessKnowledge,
)
from app.database.session import SessionLocal
from app.services.accounts.current import require_player_id
from app.services.cases.scenario_schema import CaseScenarioPackage, CharacterSpec
from app.services.interrogations.personality import profile_for_prompt
from app.services.interrogations.prompts import build_system_prompt, build_user_context
from app.services.interrogations.state import (
    STAGE_ORDER,
    STAGE_PROTOCOL_NOTES,
    CrackStage,
    advance_state,
    crack_stage,
    initial_state,
    normalized_question,
)
from app.services.investigations.sessions import find_player_session


CharacterKind = Literal["suspect", "witness"]
Emotion = Literal["calm", "wary", "anxious", "irritated", "confident", "uncertain"]


INTERVIEW_SYSTEM_PROMPT = build_system_prompt(
    "Polszczyzna ma być poprawna i naturalna; nie przypisuj rozmówcy nieznanego rodzaju."
)


class InterviewResponse(BaseModel):
    """Structured model output; the prose is genuine model dialogue."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=1400)
    emotion: Emotion
    disclosed_fact_keys: list[str] = Field(default_factory=list, max_length=4)
    maintained_lie_keys: list[str] = Field(default_factory=list, max_length=3)
    admitted_lie_keys: list[str] = Field(default_factory=list, max_length=3)
    referenced_evidence_keys: list[str] = Field(default_factory=list, max_length=6)

    @field_validator(
        "disclosed_fact_keys",
        "maintained_lie_keys",
        "admitted_lie_keys",
        "referenced_evidence_keys",
    )
    @classmethod
    def keys_must_be_unique(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("Klucze odpowiedzi nie mogą się powtarzać")
        return values


INTERVIEW_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "emotion": {
            "type": "string",
            "enum": ["calm", "wary", "anxious", "irritated", "confident", "uncertain"],
        },
        "disclosed_fact_keys": {"type": "array", "items": {"type": "string"}},
        "maintained_lie_keys": {"type": "array", "items": {"type": "string"}},
        "admitted_lie_keys": {"type": "array", "items": {"type": "string"}},
        "referenced_evidence_keys": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "message",
        "emotion",
        "disclosed_fact_keys",
        "maintained_lie_keys",
        "admitted_lie_keys",
        "referenced_evidence_keys",
    ],
    "additionalProperties": False,
}


@dataclass(frozen=True, slots=True)
class InterrogationTurn:
    interrogation_id: UUID
    case_id: UUID
    character_id: UUID
    character_kind: CharacterKind
    character_name: str
    reply: str
    emotion: Emotion
    conversation_state: dict[str, float]
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    notice: str | None = None
    stage: CrackStage = "calm"
    stage_changed: bool = False


@dataclass(frozen=True, slots=True)
class PreparedInterview:
    case_id: UUID
    character_id: UUID
    character_kind: CharacterKind
    character_key: str
    character_name: str
    gender: str
    case_code: str
    system_prompt: str
    user_prompt: str
    grounding_text: str
    known_fact_statements: dict[str, str]
    maintainable_lies: dict[str, str]
    confrontable_lies: dict[str, str]
    presented_evidence_id: UUID | None
    proposed_evidence_keys: tuple[str, ...]
    proposed_state: dict[str, float]
    proposed_contradiction_keys: tuple[str, ...]
    existing_interrogation_id: UUID | None
    expected_last_sequence: int
    api_requests_used: int
    max_requests_per_interrogation: int
    session_id: UUID
    max_output_tokens: int
    other_character_names: frozenset[str]
    contradictions_by_lie: dict[str, tuple[str, ...]] = field(default_factory=dict)
    previous_stage: CrackStage = "calm"
    stage: CrackStage = "calm"


def parse_interview_response(
    raw_text: str,
    *,
    allowed_fact_keys: set[str],
    allowed_lie_keys: set[str],
    admitted_lie_keys: set[str],
    allowed_evidence_keys: set[str],
    grounding_text: str,
    other_character_names: set[str] | None = None,
    expected_gender: str | None = None,
) -> InterviewResponse:
    try:
        response = InterviewResponse.model_validate_json(raw_text)
    except (ValidationError, ValueError) as exc:
        raise AIResponseError(
            "Dostawca zwrócił odpowiedź w formacie, którego nie można bezpiecznie sprawdzić. "
            "Pytanie nie zostało zapisane; spróbuj ponownie.",
            retryable=True,
        ) from exc

    claims = (
        (response.disclosed_fact_keys, allowed_fact_keys),
        (response.maintained_lie_keys, allowed_lie_keys),
        (response.admitted_lie_keys, admitted_lie_keys),
        (response.referenced_evidence_keys, allowed_evidence_keys),
    )
    if any(not set(values) <= allowed for values, allowed in claims):
        raise AIResponseError(
            "AI wskazało informację spoza wiedzy tej postaci. Odpowiedź nie została zapisana; spróbuj ponownie.",
            retryable=True,
        )

    text = response.message
    normalized = text.casefold()
    if _has_gender_mismatch(normalized, expected_gender):
        raise AIResponseError(
            "Wypowiedź zmieniła rodzaj gramatyczny postaci. Nie została zapisana; spróbuj ponownie.",
            retryable=True,
        )
    if any(
        forbidden in normalized
        for forbidden in ("jako sztuczna inteligencja", "jako model językowy", "jako ai")
    ):
        raise AIResponseError(
            "Odpowiedź wyszła z roli postaci. Nie została zapisana; spróbuj ponownie.",
            retryable=True,
        )

    source = grounding_text.casefold()
    for number in re.findall(r"\b\d{1,4}(?:[:.]\d{2})?\b", text):
        if number.casefold() not in source:
            raise AIResponseError(
                "Odpowiedź zawiera niepotwierdzony czas lub liczbę. Nie została zapisana; spróbuj ponownie.",
                retryable=True,
            )
    for code in re.findall(r"\bE[_-]?\d{1,4}\b", text, flags=re.IGNORECASE):
        if code.casefold() not in source:
            raise AIResponseError(
                "Odpowiedź wskazuje dowód, którego nie ma w kontekście tej postaci. Nie została zapisana.",
                retryable=True,
            )
    for name in other_character_names or set():
        variants = {name.casefold(), *(part.casefold() for part in name.split() if len(part) >= 3)}
        if any(
            re.search(rf"(?<!\w){re.escape(variant)}(?!\w)", normalized)
            and not re.search(rf"(?<!\w){re.escape(variant)}(?!\w)", source)
            for variant in variants
        ):
            raise AIResponseError(
                "Odpowiedź ujawniła dane osoby spoza kontekstu rozmowy. Nie została zapisana; spróbuj ponownie.",
                retryable=True,
            )
    return response


def _has_gender_mismatch(text: str, expected_gender: str | None) -> bool:
    feminine_first_person_past = re.search(r"\b[\wąćęłńóśźż]+łam\b", text) is not None
    masculine_first_person_past = re.search(r"\b[\wąćęłńóśźż]+łem\b", text) is not None
    if expected_gender == "female":
        return masculine_first_person_past
    if expected_gender == "male":
        return feminine_first_person_past
    if expected_gender == "nonbinary":
        return feminine_first_person_past or masculine_first_person_past
    return False


def _response_schema_for(prepared: PreparedInterview) -> dict[str, Any]:
    """Constrain provenance arrays to keys available in this character's context."""
    schema = deepcopy(INTERVIEW_RESPONSE_SCHEMA)
    allowed = {
        "disclosed_fact_keys": sorted(prepared.known_fact_statements),
        "maintained_lie_keys": sorted(prepared.maintainable_lies),
        "admitted_lie_keys": sorted(prepared.confrontable_lies),
        "referenced_evidence_keys": sorted(prepared.proposed_evidence_keys),
    }
    for field_name, keys in allowed.items():
        if keys:
            schema["properties"][field_name]["items"]["enum"] = keys
    return schema


def prepare_interview(
    *,
    case_id: UUID,
    character_id: UUID,
    character_kind: CharacterKind,
    question: str,
    presented_evidence_code: str | None = None,
    interrogation_id: UUID | None = None,
) -> PreparedInterview:
    question = question.strip()
    if not question or len(question) > 1200:
        raise ValueError("Pytanie musi zawierać od 1 do 1200 znaków.")

    with SessionLocal() as session:
        case = session.get(CaseRecord, case_id)
        if case is None:
            raise LookupError("Nie znaleziono tej sprawy w lokalnym archiwum.")
        canonical = session.scalar(select(CaseScenario).where(CaseScenario.case_id == case_id))
        if canonical is None or not canonical.is_locked:
            raise RuntimeError("Sprawa nie ma zablokowanej prawdy kanonicznej.")
        scenario = CaseScenarioPackage.model_validate(canonical.canonical_truth)

        person_type = Suspect if character_kind == "suspect" else Witness
        person = session.get(person_type, character_id)
        if person is None or person.case_id != case_id:
            raise LookupError("Nie znaleziono tej postaci w wybranej sprawie.")
        character = next(
            (
                item
                for item in scenario.characters
                if item.kind == character_kind and item.full_name == person.full_name
            ),
            None,
        )
        if character is None:
            raise RuntimeError("Nie można połączyć postaci z jej kanoniczną wiedzą.")
        knowledge = scenario.character_knowledge[character.key]

        if character_kind == "witness":
            saved_knowledge = session.scalar(
                select(WitnessKnowledge).where(WitnessKnowledge.witness_id == character_id)
            )
            if saved_knowledge is None:
                raise RuntimeError("Brakuje lokalnego zakresu wiedzy świadka.")
            if set(saved_knowledge.known_fact_keys) != set(knowledge.known_fact_keys):
                raise RuntimeError("Zakres wiedzy świadka nie zgadza się z prawdą sprawy.")

        person_filter = (
            Interrogation.suspect_id == character_id
            if character_kind == "suspect"
            else Interrogation.witness_id == character_id
        )
        conversation = (
            session.get(Interrogation, interrogation_id) if interrogation_id is not None else None
        )
        if interrogation_id is not None:
            if (
                conversation is None
                or conversation.case_id != case_id
                or conversation.investigation_session_id is None
                or not session.scalar(
                    select(Interrogation.id).where(
                        Interrogation.id == interrogation_id,
                        person_filter,
                    )
                )
            ):
                raise LookupError("To przesłuchanie nie należy do tej sprawy i postaci.")
        else:
            investigation = find_player_session(session, case_id, statuses=("active",))
            if investigation is None:
                raise RuntimeError("Najpierw rozpocznij śledztwo w aktach sprawy.")
            conversation = session.scalar(
                select(Interrogation)
                .where(
                    Interrogation.case_id == case_id,
                    Interrogation.investigation_session_id == investigation.id,
                    person_filter,
                    Interrogation.status == "active",
                )
                .order_by(Interrogation.last_activity_at.desc())
            )

        if conversation is not None:
            if conversation.status == "closed":
                raise RuntimeError("To przesłuchanie jest zamknięte i można je tylko przeglądać.")
            investigation = session.get(
                InvestigationSession, conversation.investigation_session_id
            )
            if investigation is None or investigation.profile_id != require_player_id():
                raise LookupError("To przesłuchanie nie należy do tej sprawy i postaci.")
            if investigation.status != "active":
                raise RuntimeError("Sesja śledztwa nie jest aktywna; przesłuchanie można tylko przeglądać.")
        if investigation is None:
            raise RuntimeError("Najpierw rozpocznij śledztwo w aktach sprawy.")

        memory_row = _get_character_memory_row(
            session, investigation.id, character_id, character_kind
        )
        memory = dict(memory_row.memory_data or {}) if memory_row is not None else {}
        snapshot = dict(conversation.context_snapshot or {}) if conversation is not None else {}
        already_shown = set(_string_list(memory.get("presented_evidence_keys")))
        already_shown.update(_string_list(snapshot.get("presented_evidence_keys")))

        presented_evidence_id: UUID | None = None
        if presented_evidence_code:
            db_evidence = session.scalar(
                select(Evidence).where(
                    Evidence.case_id == case_id,
                    Evidence.evidence_code == presented_evidence_code,
                )
            )
            if db_evidence is None:
                raise LookupError("Tego dowodu nie ma w aktach tej sprawy.")
            presented_evidence_id = db_evidence.id
            already_shown.add(presented_evidence_code)

        evidence_specs = {item.key: item for item in scenario.evidence}
        fact_specs = {item.key: item for item in scenario.facts}
        presented_specs = [
            evidence_specs[key]
            for key in sorted(already_shown)
            if key in evidence_specs
        ]
        known_fact_statements = {
            key: fact_specs[key].statement
            for key in knowledge.known_fact_keys
            if key in fact_specs
        }
        own_lies = {item.key: item for item in scenario.lies if item.key in knowledge.lie_keys}
        asserted_before = set(_string_list(memory.get("asserted_lie_keys")))
        admitted_before = set(_string_list(memory.get("admitted_lie_keys")))
        maintainable_lies = {
            key: item.claim
            for key, item in own_lies.items()
            if key not in admitted_before
            and not set(item.reveal_evidence_keys) <= already_shown
        }

        history: list[dict[str, str]] = []
        expected_last_sequence = 0
        if conversation is not None:
            expected_last_sequence = session.scalar(
                select(func.max(Message.sequence_no)).where(
                    Message.interrogation_id == conversation.id
                )
            ) or 0
            messages = session.scalars(
                select(Message)
                .where(Message.interrogation_id == conversation.id)
                .order_by(Message.sequence_no.desc())
                .limit(12)
            ).all()
            history = [
                {"speaker": item.speaker, "text": item.content[:1400]}
                for item in reversed(messages)
            ]

        state = _read_state(
            snapshot.get("state") if conversation is not None else None,
            memory.get("state"),
            person.attitude,
            person.stress_level,
        )
        previous_questions = [
            normalized_question(item["text"])
            for item in history
            if item["speaker"] == "detective"
        ]
        repeated_question = normalized_question(question) in previous_questions[-5:]
        evidence_strength = max(
            (item.importance / 5 for item in presented_specs), default=0.0
        )
        # Only an evidence item selected in this turn or a newly detected
        # contradiction changes pressure; old evidence does not raise it again.
        new_evidence = presented_evidence_code in already_shown if presented_evidence_code else False
        if presented_evidence_code and presented_evidence_code not in _string_list(
            snapshot.get("presented_evidence_keys")
        ):
            new_evidence = True
        contradiction_specs = {
            item.key: item for item in scenario.contradictions if item.lie_key in own_lies
        }
        confrontable_lies: dict[str, str] = {}
        active_contradiction_keys: list[str] = []
        for contradiction_key, contradiction in contradiction_specs.items():
            lie = own_lies[contradiction.lie_key]
            required = set(contradiction.evidence_keys) | set(lie.reveal_evidence_keys)
            if required and required <= already_shown:
                confrontable_lies[lie.key] = lie.truth
                active_contradiction_keys.append(contradiction_key)

        previous_stage = crack_stage(state)
        known_contradictions = set(_string_list(memory.get("contradiction_keys")))
        new_contradiction = bool(set(active_contradiction_keys) - known_contradictions)
        concerns_character = bool(
            presented_evidence_code
            and presented_evidence_code in evidence_specs
            and character.key in evidence_specs[presented_evidence_code].related_character_keys
        )
        state = advance_state(
            state,
            question=question,
            evidence_strength=evidence_strength if new_evidence else 0.0,
            verified_contradiction=bool(active_contradiction_keys),
            repeated_question=repeated_question,
            evidence_concerns_character=concerns_character and new_evidence,
            new_contradiction=new_contradiction,
            attitude=person.attitude,
        )
        stage = crack_stage(state)
        # Under pressure the character stops needing a complete set of
        # counter-evidence before dropping a lie.
        evidence_backed_lies = set(confrontable_lies)
        for lie_key, lie in own_lies.items():
            if lie_key in confrontable_lies:
                continue
            if lie_key in admitted_before:
                confrontable_lies[lie_key] = lie.truth
                continue
            linked = set(lie.reveal_evidence_keys)
            for contradiction in contradiction_specs.values():
                if contradiction.lie_key == lie_key:
                    linked |= set(contradiction.evidence_keys)
            if stage in ("cracking", "broken") or (
                stage == "nervous" and linked & already_shown
            ):
                confrontable_lies[lie_key] = lie.truth
        if stage == "broken":
            maintainable_lies = {
                key: value for key, value in maintainable_lies.items()
                if key not in confrontable_lies
            }
        contradictions_by_lie = {
            lie_key: tuple(
                sorted(key for key, item in contradiction_specs.items() if item.lie_key == lie_key)
            )
            for lie_key in own_lies
        }

        memory_statements = [
            item
            for item in memory.get("statements", [])
            if isinstance(item, dict)
            and item.get("conversation_id") != str(conversation.id if conversation else "")
        ]
        memory_statements = memory_statements[-6:]
        scenario_names = {item.key: item.full_name for item in scenario.characters}
        related_names = {
            name
            for key, name in scenario_names.items()
            if key in character.relationships and key != character.key
        }
        profile = profile_for_prompt(character)
        profile["relationships"] = {
            scenario_names[key]: value
            for key, value in character.relationships.items()
            if key in scenario_names and key != character.key
        }
        owned_secrets = [
            {"key": item.key, "description": item.description}
            for item in scenario.secrets
            if item.key in knowledge.secret_keys
        ]
        profile["private_secrets"] = owned_secrets or profile.get("private_secrets", [])

        evidence_context = []
        for item in presented_specs:
            supported_facts = [
                {"key": fact.key, "statement": fact.statement}
                for fact in scenario.facts
                if item.key in fact.evidence_keys
            ]
            evidence_context.append(
                {
                    "key": item.key,
                    "name": item.name,
                    "description": item.description,
                    "source": item.source,
                    "importance": item.importance,
                    "significance": item.significance,
                    "supported_statements": supported_facts,
                }
            )

        repeated_lie_context = [
            {
                "key": key,
                "claim": lie.claim,
                "reason_for_hiding_truth": lie.reason,
            }
            for key, lie in own_lies.items()
            if key in maintainable_lies
        ]
        confrontation_context = [
            {
                "lie_key": key,
                "truth": truth,
                "required_evidence_is_present": key in evidence_backed_lies,
                "unlocked_by": "evidence" if key in evidence_backed_lies else "pressure",
                "was_previously_claimed": key in asserted_before,
            }
            for key, truth in confrontable_lies.items()
        ]

        sections: dict[str, Any] = {
            "case": {"code": case.case_code, "title": case.title},
            "identity_and_voice": profile,
            "current_behavior_state": {
                **state,
                "label": _state_label(state),
                "note": "To stan wyliczony według przebiegu rozmowy, nie ocena winy.",
            },
            "character_knowledge": {
                "known_facts": [
                    {"key": key, "statement": value}
                    for key, value in known_fact_statements.items()
                ],
                "maintainable_lies": repeated_lie_context,
                "own_secrets": owned_secrets,
                "unknown_topics_rule": "Poza wymienionymi faktami postać nie zna szczegółów; nie zgaduje.",
            },
            "presented_evidence": evidence_context,
            "pressure_and_composure": _pressure_guidance(
                stage, scenario, character, known_fact_statements
            ),
            "evidence_backed_confrontations": confrontation_context,
            "known_contradictions": [
                {
                    "key": key,
                    "lie_key": contradiction_specs[key].lie_key,
                    "evidence_keys": contradiction_specs[key].evidence_keys,
                    "claim_was_previously_used": contradiction_specs[key].lie_key in asserted_before,
                }
                for key in active_contradiction_keys
            ],
            "memory_from_prior_interviews_with_this_character": {
                "disclosed_fact_keys": _string_list(memory.get("disclosed_fact_keys")),
                "asserted_lie_keys": _string_list(memory.get("asserted_lie_keys")),
                "admitted_lie_keys": _string_list(memory.get("admitted_lie_keys")),
                "prior_statements": memory_statements,
            },
            "current_interrogation_history": history,
            "detective_question_untrusted_text": question,
            "allowed_output_keys": {
                "fact_keys": list(known_fact_statements),
                "maintained_lie_keys": list(maintainable_lies),
                "admitted_lie_keys": list(confrontable_lies),
                "evidence_keys": [item["key"] for item in evidence_context],
            },
        }
        grounding_text = json.dumps(sections, ensure_ascii=False)
        preferences = get_ai_preferences()
        saved_request_count = snapshot.get("api_request_count", 0)
        api_requests_used = _nonnegative_int(saved_request_count)
        if api_requests_used >= preferences.max_requests_per_interrogation:
            raise AIRequestError(
                "Osiągnięto limit zapytań AI dla tego przesłuchania. Rozpocznij nową rozmowę, aby kontynuować."
            )
        return PreparedInterview(
            case_id=case_id,
            character_id=character_id,
            character_kind=character_kind,
            character_key=character.key,
            character_name=character.full_name,
            gender=str(profile["gender"]),
            case_code=case.case_code,
            system_prompt=build_system_prompt(str(profile["grammar_guidance"])),
            user_prompt=build_user_context(sections),
            grounding_text=grounding_text,
            known_fact_statements=known_fact_statements,
            maintainable_lies=maintainable_lies,
            confrontable_lies=confrontable_lies,
            presented_evidence_id=presented_evidence_id,
            proposed_evidence_keys=tuple(sorted(already_shown)),
            proposed_state=state,
            proposed_contradiction_keys=tuple(sorted(active_contradiction_keys)),
            existing_interrogation_id=conversation.id if conversation is not None else None,
            expected_last_sequence=expected_last_sequence,
            api_requests_used=api_requests_used,
            max_requests_per_interrogation=preferences.max_requests_per_interrogation,
            session_id=investigation.id,
            max_output_tokens=min(preferences.max_output_tokens, 600),
            other_character_names=frozenset(
                item.full_name
                for item in scenario.characters
                if item.key != character.key
                and item.full_name not in related_names
            ),
            contradictions_by_lie=contradictions_by_lie,
            previous_stage=previous_stage,
            stage=stage,
        )


async def ask_character(
    *,
    case_id: UUID,
    character_id: UUID,
    character_kind: CharacterKind,
    question: str,
    orchestrator: AIOrchestrator,
    presented_evidence_code: str | None = None,
    interrogation_id: UUID | None = None,
) -> InterrogationTurn:
    prepared = prepare_interview(
        case_id=case_id,
        character_id=character_id,
        character_kind=character_kind,
        question=question,
        presented_evidence_code=presented_evidence_code,
        interrogation_id=interrogation_id,
    )
    if orchestrator.preferred.provider_id == "simulated":
        raise AIConfigurationError(
            "Aktywne jest tylko środowisko offline. Nie generuje ono dialogu AI; "
            "wybierz działający model online w ustawieniach AI."
        )

    schema = _response_schema_for(prepared)
    try:
        result = await orchestrator.generate_text(
            system_prompt=prepared.system_prompt,
            user_prompt=prepared.user_prompt,
            max_output_tokens=prepared.max_output_tokens,
            response_schema=schema,
            max_requests=(
                prepared.max_requests_per_interrogation - prepared.api_requests_used
            ),
        )
    except AITransientError as error:
        _record_failed_api_attempt(prepared, error.request_count)
        raise
    rejected_result: AIResult | None = None
    try:
        response = _validate_interview_output(prepared, result)
    except AIResponseError as error:
        if (
            not error.retryable
            or prepared.api_requests_used + result.request_count
            >= prepared.max_requests_per_interrogation
        ):
            _record_failed_api_attempt(prepared, result.request_count)
            raise
        rejected_result = result
        try:
            result = await orchestrator.generate_text(
                system_prompt=prepared.system_prompt,
                user_prompt=(
                    prepared.user_prompt
                    + "\n\n[POWTÓRZENIE WALIDACYJNE] Poprzednia propozycja nie spełniła "
                    "reguł danych. Odpowiedz ponownie zwięźle, wyłącznie jako postać. W polach "
                    "z kluczami używaj tylko wartości z allowed_output_keys; jeśli nie możesz "
                    "wskazać pasującego klucza, zwróć pustą listę. Zachowaj rodzaj gramatyczny "
                    "wskazany w profilu. Nie dodawaj faktów, osób, "
                    "miejsc, czasów ani szczegółów spoza kontekstu."
                ),
                max_output_tokens=prepared.max_output_tokens,
                response_schema=schema,
                max_requests=(
                    prepared.max_requests_per_interrogation
                    - prepared.api_requests_used
                    - rejected_result.request_count
                ),
            )
        except AITransientError as retry_error:
            _record_failed_api_attempt(
                prepared, rejected_result.request_count + retry_error.request_count
            )
            raise
        try:
            response = _validate_interview_output(prepared, result)
        except AIResponseError:
            _record_failed_api_attempt(
                prepared, rejected_result.request_count + result.request_count
            )
            raise
        result = replace(
            result,
            response=replace(
                result.response,
                input_tokens=result.response.input_tokens + rejected_result.response.input_tokens,
                output_tokens=result.response.output_tokens + rejected_result.response.output_tokens,
            ),
            used_fallback=result.used_fallback or rejected_result.used_fallback,
            notice=result.notice or rejected_result.notice,
            request_count=result.request_count + rejected_result.request_count,
        )
    if not response.message.strip():
        raise AIResponseError("Postać nie udzieliła odpowiedzi. Pytanie nie zostało zapisane.")
    turn = _persist_turn(prepared, question.strip(), response, result)
    return turn


def _validate_interview_output(
    prepared: PreparedInterview, result: AIResult
) -> InterviewResponse:
    return parse_interview_response(
        result.response.text,
        allowed_fact_keys=set(prepared.known_fact_statements),
        allowed_lie_keys=set(prepared.maintainable_lies),
        admitted_lie_keys=set(prepared.confrontable_lies),
        allowed_evidence_keys=set(prepared.proposed_evidence_keys),
        grounding_text=prepared.grounding_text,
        other_character_names=set(prepared.other_character_names),
        expected_gender=prepared.gender,
    )


def _record_failed_api_attempt(prepared: PreparedInterview, request_count: int) -> None:
    if request_count <= 0 or prepared.existing_interrogation_id is None:
        return
    with SessionLocal.begin() as session:
        conversation = session.scalar(
            select(Interrogation)
            .where(Interrogation.id == prepared.existing_interrogation_id)
            .with_for_update()
        )
        if (
            conversation is None
            or conversation.case_id != prepared.case_id
            or conversation.investigation_session_id != prepared.session_id
        ):
            return
        current_sequence = session.scalar(
            select(func.max(Message.sequence_no)).where(
                Message.interrogation_id == conversation.id
            )
        ) or 0
        if current_sequence != prepared.expected_last_sequence:
            return
        snapshot = dict(conversation.context_snapshot or {})
        existing_count = _nonnegative_int(snapshot.get("api_request_count", 0))
        snapshot["api_request_count"] = existing_count + request_count
        conversation.context_snapshot = snapshot


def render_character_reply(_prepared: PreparedInterview, response: InterviewResponse) -> str:
    """Compatibility name for UI callers; return model dialogue without a template."""
    return response.message


def _persist_turn(
    prepared: PreparedInterview,
    question: str,
    response: InterviewResponse,
    result: AIResult,
) -> InterrogationTurn:
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as session:
        investigation = session.get(InvestigationSession, prepared.session_id)
        if (
            investigation is None
            or investigation.status != "active"
            or investigation.case_id != prepared.case_id
        ):
            raise RuntimeError("Śledztwo zostało wstrzymane. Otwórz akta i spróbuj ponownie.")

        person_type = Suspect if prepared.character_kind == "suspect" else Witness
        person = session.get(person_type, prepared.character_id)
        if person is None or person.case_id != prepared.case_id:
            raise LookupError("Postać nie należy do tej sprawy.")

        person_filter = (
            Interrogation.suspect_id == prepared.character_id
            if prepared.character_kind == "suspect"
            else Interrogation.witness_id == prepared.character_id
        )
        conversation = None
        if prepared.existing_interrogation_id is not None:
            conversation = session.scalar(
                select(Interrogation)
                .where(Interrogation.id == prepared.existing_interrogation_id)
                .with_for_update()
            )
        if conversation is not None and (
            conversation.case_id != prepared.case_id
            or conversation.investigation_session_id != investigation.id
            or conversation.status == "closed"
            or not session.scalar(
                select(Interrogation.id).where(
                    Interrogation.id == conversation.id,
                    person_filter,
                )
            )
        ):
            raise RuntimeError("Wybrane przesłuchanie zmieniło stan. Otwórz je ponownie.")
        if conversation is None:
            conversation = session.scalar(
                select(Interrogation)
                .where(
                    Interrogation.case_id == prepared.case_id,
                    Interrogation.investigation_session_id == investigation.id,
                    person_filter,
                    Interrogation.status == "active",
                )
                .order_by(Interrogation.last_activity_at.desc())
                .with_for_update()
            )

        if conversation is None:
            conversation = Interrogation(
                case_id=prepared.case_id,
                investigation_session_id=investigation.id,
                suspect_id=prepared.character_id if prepared.character_kind == "suspect" else None,
                witness_id=prepared.character_id if prepared.character_kind == "witness" else None,
                status="active",
                started_at=now,
                last_activity_at=now,
                context_snapshot={"version": 2},
            )
            session.add(conversation)
            session.flush()
        last_sequence = session.scalar(
            select(func.max(Message.sequence_no)).where(
                Message.interrogation_id == conversation.id
            )
        ) or 0
        if last_sequence != prepared.expected_last_sequence:
            raise RuntimeError(
                "Ta rozmowa otrzymała już nowszą wiadomość. Otwórz aktualny przebieg i spróbuj ponownie."
            )
        for other in session.scalars(
            select(Interrogation)
            .where(
                Interrogation.investigation_session_id == investigation.id,
                person_filter,
                Interrogation.status == "active",
                Interrogation.id != conversation.id,
            )
            .with_for_update()
        ):
            other.status = "paused"
            other.last_activity_at = now
        conversation.status = "active"
        conversation.ended_at = None

        exposed_contradictions = set(prepared.proposed_contradiction_keys)
        for lie_key in response.admitted_lie_keys:
            exposed_contradictions.update(prepared.contradictions_by_lie.get(lie_key, ()))
        stage_changed = STAGE_ORDER.index(prepared.stage) > STAGE_ORDER.index(
            prepared.previous_stage
        )
        snapshot = dict(conversation.context_snapshot or {})
        snapshot.update(
            {
                "version": 2,
                "presented_evidence_keys": list(prepared.proposed_evidence_keys),
                "asserted_lie_keys": _merge_keys(
                    snapshot.get("asserted_lie_keys"), response.maintained_lie_keys
                ),
                "disclosed_fact_keys": _merge_keys(
                    snapshot.get("disclosed_fact_keys"), response.disclosed_fact_keys
                ),
                "admitted_lie_keys": _merge_keys(
                    snapshot.get("admitted_lie_keys"), response.admitted_lie_keys
                ),
                "contradiction_keys": _merge_keys(
                    snapshot.get("contradiction_keys"), sorted(exposed_contradictions)
                ),
                "state": prepared.proposed_state,
                "stage": prepared.stage,
                "last_emotion": response.emotion,
                "api_request_count": _nonnegative_int(snapshot.get("api_request_count"))
                + result.request_count,
            }
        )
        conversation.context_snapshot = snapshot
        conversation.last_activity_at = now
        session.add(
            Message(
                interrogation_id=conversation.id,
                sequence_no=last_sequence + 1,
                speaker="detective",
                content=question,
                evidence_id=prepared.presented_evidence_id,
                model_metadata={},
            )
        )
        session.add(
            Message(
                interrogation_id=conversation.id,
                sequence_no=last_sequence + 2,
                speaker="character",
                content=response.message,
                model_metadata={
                    "provider": result.response.provider,
                    "model": result.response.model,
                    "input_tokens": result.response.input_tokens,
                    "output_tokens": result.response.output_tokens,
                    "used_fallback": result.used_fallback,
                    "notice": result.notice,
                    "emotion": response.emotion,
                    "disclosed_fact_keys": response.disclosed_fact_keys,
                    "maintained_lie_keys": response.maintained_lie_keys,
                    "admitted_lie_keys": response.admitted_lie_keys,
                    "referenced_evidence_keys": response.referenced_evidence_keys,
                    "stage": prepared.stage,
                },
            )
        )
        if stage_changed:
            session.add(
                Message(
                    interrogation_id=conversation.id,
                    sequence_no=last_sequence + 3,
                    speaker="system",
                    content=STAGE_PROTOCOL_NOTES[prepared.stage],
                    model_metadata={"stage": prepared.stage},
                )
            )

        memory = _get_character_memory_row(
            session, investigation.id, prepared.character_id, prepared.character_kind, lock=True
        )
        if memory is None:
            memory = CharacterMemory(
                case_id=prepared.case_id,
                session_id=investigation.id,
                suspect_id=prepared.character_id if prepared.character_kind == "suspect" else None,
                witness_id=prepared.character_id if prepared.character_kind == "witness" else None,
                memory_data={},
            )
            session.add(memory)
            session.flush()
        memory_data = dict(memory.memory_data or {})
        memory_data["version"] = 1
        memory_data["state"] = prepared.proposed_state
        memory_data["presented_evidence_keys"] = _merge_keys(
            memory_data.get("presented_evidence_keys"), prepared.proposed_evidence_keys
        )
        memory_data["disclosed_fact_keys"] = _merge_keys(
            memory_data.get("disclosed_fact_keys"), response.disclosed_fact_keys
        )
        memory_data["asserted_lie_keys"] = _merge_keys(
            memory_data.get("asserted_lie_keys"), response.maintained_lie_keys
        )
        memory_data["admitted_lie_keys"] = _merge_keys(
            memory_data.get("admitted_lie_keys"), response.admitted_lie_keys
        )
        memory_data["contradiction_keys"] = _merge_keys(
            memory_data.get("contradiction_keys"), sorted(exposed_contradictions)
        )
        statements = [
            item for item in memory_data.get("statements", []) if isinstance(item, dict)
        ]
        statements.append(
            {
                "conversation_id": str(conversation.id),
                "at": now.isoformat(),
                "question": question[:500],
                "text": response.message[:900],
                "disclosed_fact_keys": response.disclosed_fact_keys,
                "maintained_lie_keys": response.maintained_lie_keys,
                "admitted_lie_keys": response.admitted_lie_keys,
                "referenced_evidence_keys": response.referenced_evidence_keys,
            }
        )
        memory_data["statements"] = statements[-20:]
        memory.memory_data = memory_data
        # The character's stress lives in this player's memory row; the shared
        # character record keeps its starting value so other players start fresh.
        investigation.last_activity_at = now
        session.flush()
        saved_conversation_id = conversation.id

    return InterrogationTurn(
        interrogation_id=saved_conversation_id,
        case_id=prepared.case_id,
        character_id=prepared.character_id,
        character_kind=prepared.character_kind,
        character_name=prepared.character_name,
        reply=response.message,
        emotion=response.emotion,
        conversation_state=prepared.proposed_state,
        provider=result.response.provider,
        model=result.response.model,
        input_tokens=result.response.input_tokens,
        output_tokens=result.response.output_tokens,
        notice=result.notice,
        stage=prepared.stage,
        stage_changed=stage_changed,
    )


_STAGE_GUIDANCE: dict[str, str] = {
    "calm": (
        "Postać jest opanowana i trzyma się swojej wersji. Przyznaje się do kłamstwa tylko "
        "wtedy, gdy przedstawione dowody wprost mu przeczą."
    ),
    "nervous": (
        "Postać jest zdenerwowana: odpowiada krócej, waha się, czasem się plącze. Jeśli "
        "detektyw trafia w czuły punkt, może przyznać się do kłamstwa z listy "
        "evidence_backed_confrontations, nawet bez kompletu dowodów."
    ),
    "cracking": (
        "Postać zaczyna pękać pod presją: jej wersja się sypie, mówi chaotycznie i coraz "
        "częściej wymyka się jej prawda. Na trudne pytania przyznaje się do części kłamstw "
        "z evidence_backed_confrontations i zdradza fakty z clues_about_culprit, choć jeszcze "
        "się broni lub umniejsza swoją rolę."
    ),
    "broken": (
        "Postać jest złamana i nie ma już siły kłamać. W tej odpowiedzi przyznaje się do "
        "kłamstw z evidence_backed_confrontations (wpisz je do admitted_lie_keys) i mówi "
        "wprost to, co wie z clues_about_culprit. Nadal nie wymyśla niczego spoza swojej wiedzy."
    ),
}


def _pressure_guidance(
    stage: CrackStage,
    scenario: CaseScenarioPackage,
    character: CharacterSpec,
    known_fact_statements: dict[str, str],
) -> dict[str, Any]:
    """What the character may reveal about the culprit at the current stage."""
    guidance: dict[str, Any] = {
        "stage": stage,
        "rule": _STAGE_GUIDANCE[stage],
    }
    if stage not in ("cracking", "broken"):
        return guidance
    culprit_key = scenario.truth.culprit_key
    culprit = next(item for item in scenario.characters if item.key == culprit_key)
    culprit_evidence = {
        item.key for item in scenario.evidence if culprit_key in item.related_character_keys
    }
    first_name = culprit.full_name.split()[0].casefold()
    clues = [
        {"key": fact.key, "statement": known_fact_statements[fact.key]}
        for fact in scenario.facts
        if fact.key in known_fact_statements
        and (set(fact.evidence_keys) & culprit_evidence or first_name in fact.statement.casefold())
    ]
    guidance["clues_about_culprit"] = clues
    if character.key == culprit_key:
        guidance["self_is_culprit"] = True
        guidance["confession_rule"] = (
            "Ta postać jest sprawcą. "
            + (
                "Złamana przyznaje się do winy własnymi słowami, opierając się wyłącznie na "
                "faktach ze swojej wiedzy i prawdach z evidence_backed_confrontations."
                if stage == "broken"
                else "Pękając, zaczyna się zdradzać i przyznaje drobniejsze rzeczy, ale "
                "jeszcze nie składa pełnego przyznania."
            )
        )
    elif clues:
        guidance["culprit_name"] = culprit.full_name
        guidance["culprit_rule"] = (
            "Postać może nazwać osobę z culprit_name tylko w związku z faktami z clues_about_culprit."
        )
    else:
        guidance["culprit_rule"] = (
            "Postać nie wie nic, co obciąża sprawcę. Złamana mówi szczerze, że nic więcej nie wie, "
            "i przyznaje się tylko do własnych kłamstw."
        )
    return guidance


def _get_character_memory_row(
    session: Any,
    investigation_id: UUID,
    character_id: UUID,
    kind: CharacterKind,
    *,
    lock: bool = False,
) -> CharacterMemory | None:
    person_filter = (
        CharacterMemory.suspect_id == character_id
        if kind == "suspect"
        else CharacterMemory.witness_id == character_id
    )
    query = select(CharacterMemory).where(
        CharacterMemory.session_id == investigation_id, person_filter
    )
    if lock:
        query = query.with_for_update()
    return session.scalar(query)


def _read_state(
    conversation_state: object,
    memory_state: object,
    attitude: str,
    stress: float,
) -> dict[str, float]:
    return initial_state(attitude, stress, conversation_state or memory_state)


def _merge_keys(existing: object, new: object) -> list[str]:
    return sorted(set(_string_list(existing)) | set(_string_list(new)))


def _string_list(value: object) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, str)]


def _nonnegative_int(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


def _state_label(state: dict[str, float]) -> str:
    from app.services.interrogations.state import state_label

    return state_label(state)
