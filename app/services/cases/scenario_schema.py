from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Key = str


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CaseInfo(StrictModel):
    case_code: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=200)
    synopsis: str = Field(min_length=1)
    difficulty: int = Field(ge=1, le=5)
    estimated_minutes: int | None = Field(default=None, gt=0)


class LocationSpec(StrictModel):
    key: Key = Field(min_length=1)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1)


class CharacterSpec(StrictModel):
    key: Key = Field(min_length=1)
    kind: Literal["suspect", "witness"]
    full_name: str = Field(min_length=1, max_length=160)
    # These optional profile fields keep older locked scenarios readable while
    # allowing new cases to state Polish grammatical gender and address rules.
    gender: Literal["female", "male", "nonbinary", "unspecified"] = "unspecified"
    formality: Literal["formal", "neutral", "informal"] = "formal"
    address_style: Literal["pan_pani", "first_name", "ty"] = "pan_pani"
    age: int | None = Field(default=None, ge=0, le=130)
    occupation: str = Field(min_length=1, max_length=160)
    biography: str = Field(min_length=1)
    personality: dict[str, object]
    speech_style: str
    motivations: list[str]
    secrets: list[str]
    stress_level: float = Field(ge=0, le=1)
    credibility: float = Field(ge=0, le=1)
    attitude: str = Field(min_length=1, max_length=40)
    relationships: dict[str, str]


class EvidenceSpec(StrictModel):
    key: Key = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    category: Literal[
        "document", "object", "recording", "testimony", "digital_trace", "photo", "analysis", "other"
    ]
    location_key: Key
    found_at: datetime
    related_character_keys: list[Key]
    related_event_keys: list[Key]
    importance: int = Field(ge=1, le=5)
    source: str = Field(min_length=1, max_length=200)
    analysis_status: Literal["unexamined", "in_progress", "analyzed"]
    significance: str


class FactSpec(StrictModel):
    key: Key = Field(min_length=1)
    statement: str = Field(min_length=1)
    evidence_keys: list[Key]


class TimelineSpec(StrictModel):
    key: Key = Field(min_length=1)
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    location_key: Key
    participant_keys: list[Key]
    fact_keys: list[Key]
    description: str = Field(min_length=1)


class CharacterKnowledge(StrictModel):
    known_fact_keys: list[Key]
    unknown_fact_keys: list[Key]
    secret_keys: list[Key]
    lie_keys: list[Key]


class SecretSpec(StrictModel):
    key: Key = Field(min_length=1)
    character_key: Key
    description: str = Field(min_length=1)


class LieSpec(StrictModel):
    key: Key = Field(min_length=1)
    character_key: Key
    claim: str = Field(min_length=1)
    truth: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    reveal_evidence_keys: list[Key]


class ContradictionSpec(StrictModel):
    key: Key = Field(min_length=1)
    lie_key: Key
    evidence_keys: list[Key]


class CanonicalTruth(StrictModel):
    culprit_key: Key
    motive_key: Key
    motive_explanation: str = Field(min_length=1)
    method_steps: list[str] = Field(min_length=1)
    required_timeline_keys: list[Key]


class SolutionWeights(StrictModel):
    culprit: int = Field(ge=0)
    motive: int = Field(ge=0)
    timeline: int = Field(ge=0)
    evidence: int = Field(ge=0)
    contradictions: int = Field(ge=0)

    @model_validator(mode="after")
    def weights_sum_to_one_hundred(self) -> SolutionWeights:
        if sum(self.model_dump().values()) != 100:
            raise ValueError("Solution weights must add up to 100")
        return self


class SolutionCriteria(StrictModel):
    culprit_key: Key
    motive_key: Key
    required_timeline_keys: list[Key] = Field(min_length=1)
    required_evidence_keys: list[Key] = Field(min_length=1)
    required_contradiction_keys: list[Key] = Field(min_length=1)
    weights: SolutionWeights


class CaseScenarioPackage(StrictModel):
    schema_version: Literal[1]
    case: CaseInfo
    locations: list[LocationSpec] = Field(min_length=1)
    characters: list[CharacterSpec] = Field(min_length=2)
    evidence: list[EvidenceSpec] = Field(min_length=1)
    facts: list[FactSpec] = Field(min_length=1)
    canonical_timeline: list[TimelineSpec] = Field(min_length=1)
    character_knowledge: dict[Key, CharacterKnowledge]
    secrets: list[SecretSpec]
    lies: list[LieSpec]
    contradictions: list[ContradictionSpec]
    truth: CanonicalTruth
    solution_criteria: SolutionCriteria

    @model_validator(mode="after")
    def validate_cross_references(self) -> CaseScenarioPackage:
        location_keys = self._unique(self.locations, "location")
        character_keys = self._unique(self.characters, "character")
        evidence_keys = self._unique(self.evidence, "evidence")
        fact_keys = self._unique(self.facts, "fact")
        event_keys = self._unique(self.canonical_timeline, "timeline event")
        secret_keys = self._unique(self.secrets, "secret")
        lie_keys = self._unique(self.lies, "lie")
        contradiction_keys = self._unique(self.contradictions, "contradiction")

        if set(self.character_knowledge) != character_keys:
            raise ValueError("character_knowledge must contain exactly one entry per character")
        for key, knowledge in self.character_knowledge.items():
            if not set(knowledge.known_fact_keys) <= fact_keys:
                raise ValueError(f"{key} refers to an unknown fact")
            if not set(knowledge.unknown_fact_keys) <= fact_keys:
                raise ValueError(f"{key} refers to an unknown fact")
            if set(knowledge.known_fact_keys) & set(knowledge.unknown_fact_keys):
                raise ValueError(f"{key} cannot both know and not know the same fact")
            if set(knowledge.known_fact_keys) | set(knowledge.unknown_fact_keys) != fact_keys:
                raise ValueError(f"knowledge scope for {key} must classify every fact")
            if not set(knowledge.secret_keys) <= secret_keys or not set(knowledge.lie_keys) <= lie_keys:
                raise ValueError(f"{key} refers to an unknown secret or lie")

        secret_owners = {item.key: item.character_key for item in self.secrets}
        lie_owners = {item.key: item.character_key for item in self.lies}
        for character_key, knowledge in self.character_knowledge.items():
            if any(secret_owners[item] != character_key for item in knowledge.secret_keys):
                raise ValueError(f"{character_key} is assigned another character's secret")
            if any(lie_owners[item] != character_key for item in knowledge.lie_keys):
                raise ValueError(f"{character_key} is assigned another character's lie")

        for character in self.characters:
            if not set(character.relationships) <= character_keys:
                raise ValueError(f"{character.key} has a relationship to an unknown character")
        for item in self.evidence:
            if item.location_key not in location_keys:
                raise ValueError(f"{item.key} refers to an unknown location")
            if item.found_at.tzinfo is None or item.found_at.utcoffset() is None:
                raise ValueError(f"{item.key}.found_at must include a timezone")
            self._check_refs(item.related_character_keys, character_keys, item.key, "character")
            self._check_refs(item.related_event_keys, event_keys, item.key, "event")
        for fact in self.facts:
            self._check_refs(fact.evidence_keys, evidence_keys, fact.key, "evidence")
        for event in self.canonical_timeline:
            if event.location_key not in location_keys:
                raise ValueError(f"{event.key} refers to an unknown location")
            self._check_refs(event.participant_keys, character_keys, event.key, "character")
            self._check_refs(event.fact_keys, fact_keys, event.key, "fact")
        self._validate_timeline_order()
        for secret in self.secrets:
            if secret.character_key not in character_keys:
                raise ValueError(f"{secret.key} refers to an unknown character")
        for lie in self.lies:
            if lie.character_key not in character_keys:
                raise ValueError(f"{lie.key} refers to an unknown character")
            self._check_refs(lie.reveal_evidence_keys, evidence_keys, lie.key, "evidence")
        for contradiction in self.contradictions:
            if contradiction.lie_key not in lie_keys:
                raise ValueError(f"{contradiction.key} refers to an unknown lie")
            self._check_refs(contradiction.evidence_keys, evidence_keys, contradiction.key, "evidence")

        suspect_keys = {person.key for person in self.characters if person.kind == "suspect"}
        if self.truth.culprit_key not in suspect_keys:
            raise ValueError("The culprit must be one of the case suspects")
        if self.solution_criteria.culprit_key != self.truth.culprit_key:
            raise ValueError("Solution criteria disagree with canonical culprit")
        if self.solution_criteria.motive_key != self.truth.motive_key:
            raise ValueError("Solution criteria disagree with canonical motive")
        self._check_refs(self.truth.required_timeline_keys, event_keys, "truth", "event")
        self._check_refs(self.solution_criteria.required_timeline_keys, event_keys, "solution", "event")
        self._check_refs(self.solution_criteria.required_evidence_keys, evidence_keys, "solution", "evidence")
        self._check_refs(
            self.solution_criteria.required_contradiction_keys,
            contradiction_keys,
            "solution",
            "contradiction",
        )
        return self

    @staticmethod
    def _unique(items: list[object], label: str) -> set[str]:
        keys = [getattr(item, "key") for item in items]
        if len(keys) != len(set(keys)):
            raise ValueError(f"Duplicate {label} key")
        return set(keys)

    @staticmethod
    def _check_refs(refs: list[str], allowed: set[str], owner: str, label: str) -> None:
        unknown = set(refs) - allowed
        if unknown:
            raise ValueError(f"{owner} refers to unknown {label}(s): {', '.join(sorted(unknown))}")

    def _validate_timeline_order(self) -> None:
        day = 0
        previous = -1
        for event in self.canonical_timeline:
            hour, minute = (int(part) for part in event.time.split(":"))
            raw_time = hour * 60 + minute
            if not day and raw_time < previous:
                day = 1
            current = raw_time + day * 1440
            if current < previous:
                raise ValueError("Canonical timeline must be ordered by event time")
            previous = current
