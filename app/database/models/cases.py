from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKey


class CaseRecord(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="difficulty_range"),
        CheckConstraint(
            "status IN ('available', 'active', 'solved', 'archived')", name="valid_status"
        ),
        UniqueConstraint("case_code", name="uq_cases_case_code"),
    )

    case_code: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    synopsis: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available")
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )


class CaseScenario(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "case_scenarios"
    __table_args__ = (
        UniqueConstraint("case_id", name="uq_case_scenarios_case_id"),
        CheckConstraint("version > 0", name="positive_version"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    canonical_truth: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    solution_criteria: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Location(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "locations"
    __table_args__ = (Index("ix_locations_case_id", "case_id"),)

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    map_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class Suspect(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "suspects"
    __table_args__ = (
        CheckConstraint("age IS NULL OR age BETWEEN 0 AND 130", name="valid_age"),
        CheckConstraint("stress_level BETWEEN 0 AND 1", name="stress_range"),
        CheckConstraint("credibility BETWEEN 0 AND 1", name="credibility_range"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    age: Mapped[int | None] = mapped_column(Integer)
    occupation: Mapped[str] = mapped_column(String(160), nullable=False)
    biography: Mapped[str] = mapped_column(Text, nullable=False)
    personality: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    speech_style: Mapped[str] = mapped_column(Text, nullable=False)
    motivations: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    secrets: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    stress_level: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    credibility: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    attitude: Mapped[str] = mapped_column(String(40), nullable=False, default="neutral")
    relationship_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class Witness(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "witnesses"
    __table_args__ = (
        CheckConstraint("age IS NULL OR age BETWEEN 0 AND 130", name="valid_age"),
        CheckConstraint("stress_level BETWEEN 0 AND 1", name="stress_range"),
        CheckConstraint("credibility BETWEEN 0 AND 1", name="credibility_range"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    age: Mapped[int | None] = mapped_column(Integer)
    occupation: Mapped[str] = mapped_column(String(160), nullable=False)
    biography: Mapped[str] = mapped_column(Text, nullable=False)
    personality: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    speech_style: Mapped[str] = mapped_column(Text, nullable=False)
    motivations: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    secrets: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    stress_level: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    credibility: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    attitude: Mapped[str] = mapped_column(String(40), nullable=False, default="neutral")
    relationship_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class WitnessKnowledge(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "witness_knowledge"
    __table_args__ = (
        UniqueConstraint("witness_id", name="uq_witness_knowledge_witness_id"),
    )

    witness_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("witnesses.id"), nullable=False
    )
    known_fact_keys: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    unknown_fact_keys: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    secrets_known: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    lies: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    knowledge_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class Evidence(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint(
            "category IN ('document', 'object', 'recording', 'testimony', "
            "'digital_trace', 'photo', 'analysis', 'other')",
            name="valid_category",
        ),
        CheckConstraint("importance BETWEEN 1 AND 5", name="importance_range"),
        CheckConstraint(
            "analysis_status IN ('unexamined', 'in_progress', 'analyzed')",
            name="valid_analysis_status",
        ),
        Index("ix_evidence_case_id", "case_id"),
        Index("ix_evidence_location_id", "location_id"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    location_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("locations.id"))
    evidence_code: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    found_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    related_people: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    related_events: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    significance: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    importance: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    analysis_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unexamined"
    )
    detective_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class EvidenceConnection(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "evidence_connections"
    __table_args__ = (
        CheckConstraint("source_evidence_id <> target_evidence_id", name="different_endpoints"),
        UniqueConstraint(
            "source_evidence_id", "target_evidence_id", name="uq_evidence_connection_pair"
        ),
        Index("ix_evidence_connections_source", "source_evidence_id"),
        Index("ix_evidence_connections_target", "target_evidence_id"),
    )

    source_evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("evidence.id"), nullable=False
    )
    target_evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("evidence.id"), nullable=False
    )
    relation_type: Mapped[str] = mapped_column(String(60), nullable=False, default="supports")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")


class TimelineEvent(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "timeline_events"
    __table_args__ = (
        CheckConstraint("certainty BETWEEN 0 AND 1", name="certainty_range"),
        CheckConstraint(
            "end_at IS NULL OR start_at IS NULL OR end_at >= start_at", name="valid_time_range"
        ),
        Index("ix_timeline_events_case_start", "case_id", "start_at"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    # Player reconstructions belong to one investigation; canonical events have none.
    session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigation_sessions.id")
    )
    location_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("locations.id"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    participants: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    source_evidence_ids: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    certainty: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    is_canonical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
