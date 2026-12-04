from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKey


class InvestigationSession(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "investigation_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'paused', 'submitted', 'completed')", name="valid_status"
        ),
        Index("ix_investigation_sessions_case_updated", "case_id", "updated_at"),
        UniqueConstraint("profile_id", "case_id", name="uq_investigation_sessions_profile_case"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    # NULL only for investigations saved before player accounts existed.
    profile_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("detective_profiles.id"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    board_layout: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class Interrogation(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "interrogations"
    __table_args__ = (
        CheckConstraint(
            "(witness_id IS NOT NULL AND suspect_id IS NULL) OR "
            "(witness_id IS NULL AND suspect_id IS NOT NULL)",
            name="exactly_one_interviewee",
        ),
        CheckConstraint("status IN ('active', 'paused', 'closed')", name="valid_status"),
        Index("ix_interrogations_case_started", "case_id", "started_at"),
        Index(
            "ix_interrogations_session_person",
            "investigation_session_id",
            "suspect_id",
            "witness_id",
            "status",
        ),
        Index(
            "uq_active_interrogation_session_suspect",
            "investigation_session_id",
            "suspect_id",
            unique=True,
            postgresql_where=text("status = 'active' AND suspect_id IS NOT NULL"),
        ),
        Index(
            "uq_active_interrogation_session_witness",
            "investigation_session_id",
            "witness_id",
            unique=True,
            postgresql_where=text("status = 'active' AND witness_id IS NOT NULL"),
        ),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    investigation_session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("investigation_sessions.id", name="fk_interrogations_session_id"),
    )
    witness_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("witnesses.id"))
    suspect_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("suspects.id"))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    context_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class CharacterMemory(UUIDPrimaryKey, TimestampMixin, Base):
    """Durable memory of one character in one player's investigation.

    It cannot cross characters, cases or player accounts.
    """

    __tablename__ = "character_memories"
    __table_args__ = (
        CheckConstraint(
            "(witness_id IS NOT NULL AND suspect_id IS NULL) OR "
            "(witness_id IS NULL AND suspect_id IS NOT NULL)",
            name="exactly_one_character",
        ),
        UniqueConstraint("session_id", "witness_id", name="uq_character_memory_session_witness"),
        UniqueConstraint("session_id", "suspect_id", name="uq_character_memory_session_suspect"),
        Index("ix_character_memories_case_updated", "case_id", "updated_at"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigation_sessions.id")
    )
    witness_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("witnesses.id")
    )
    suspect_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suspects.id")
    )
    memory_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )


class Message(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "speaker IN ('detective', 'character', 'system')", name="valid_speaker"
        ),
        CheckConstraint("sequence_no > 0", name="positive_sequence"),
        UniqueConstraint(
            "interrogation_id", "sequence_no", name="uq_messages_interrogation_sequence"
        ),
        Index("ix_messages_interrogation_created", "interrogation_id", "created_at"),
    )

    interrogation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("interrogations.id"), nullable=False
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("evidence.id"))
    model_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class DetectiveNote(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "detective_notes"
    __table_args__ = (
        CheckConstraint(
            "note_type IN ('note', 'discovery', 'contradiction', 'question')",
            name="valid_note_type",
        ),
        Index("ix_detective_notes_case_created", "case_id", "created_at"),
        UniqueConstraint("notebook_id", "entry_date", name="uq_detective_notes_notebook_date"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigation_sessions.id")
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    note_type: Mapped[str] = mapped_column(String(30), nullable=False, default="note")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    linked_entity_ids: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    # A journal page: one page per calendar day in one of the player's notebooks.
    notebook_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("journal_notebooks.id", ondelete="CASCADE"), index=True
    )
    entry_date: Mapped[date | None] = mapped_column(Date)


class JournalNotebook(UUIDPrimaryKey, TimestampMixin, Base):
    """A work notebook (calendar diary) the player keeps for one case."""

    __tablename__ = "journal_notebooks"
    __table_args__ = (
        CheckConstraint(
            "color IN ('black', 'oxblood', 'green', 'brown', 'navy')", name="valid_color"
        ),
    )

    session_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigation_sessions.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(60), nullable=False)
    color: Mapped[str] = mapped_column(String(20), nullable=False, default="black")


class Hypothesis(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "hypotheses"
    __table_args__ = (
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence_range"),
        CheckConstraint(
            "status IN ('open', 'supported', 'rejected')", name="valid_status"
        ),
        Index("ix_hypotheses_case_status", "case_id", "status"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigation_sessions.id")
    )
    suspect_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("suspects.id"))
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    evidence_ids: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)


class CaseSolution(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "case_solutions"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),
        Index("ix_case_solutions_case_submitted", "case_id", "submitted_at"),
    )

    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id"), nullable=False
    )
    session_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigation_sessions.id")
    )
    chosen_suspect_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suspects.id")
    )
    motive: Mapped[str] = mapped_column(Text, nullable=False, default="")
    event_reconstruction: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_ids: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    contradictions_explained: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    score: Mapped[int | None] = mapped_column(Integer)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvidenceProgress(UUIDPrimaryKey, TimestampMixin, Base):
    """One player's analysis status and notes for one evidence item."""

    __tablename__ = "evidence_progress"
    __table_args__ = (
        CheckConstraint(
            "analysis_status IN ('unexamined', 'in_progress', 'analyzed')",
            name="valid_analysis_status",
        ),
        UniqueConstraint("session_id", "evidence_id", name="uq_evidence_progress_session_evidence"),
    )

    session_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("investigation_sessions.id"), nullable=False
    )
    evidence_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("evidence.id"), nullable=False
    )
    analysis_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unexamined")
    detective_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
