"""Bind conversations to investigation sessions and add scoped character memory.

Revision ID: 4e39b8c5a261
Revises: 2510e6e3cdfd
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "4e39b8c5a261"
down_revision = "2510e6e3cdfd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "interrogations",
        sa.Column("investigation_session_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "interrogations",
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_interrogations_session_id",
        "interrogations",
        "investigation_sessions",
        ["investigation_session_id"],
        ["id"],
    )
    # Existing conversations predate this relationship. Attach each to the
    # nearest investigation from the same case without touching its messages.
    op.execute(
        """
        UPDATE interrogations AS i
        SET investigation_session_id = (
            SELECT s.id
            FROM investigation_sessions AS s
            WHERE s.case_id = i.case_id
            ORDER BY abs(extract(epoch FROM (s.started_at - i.started_at))),
                     s.last_activity_at DESC
            LIMIT 1
        )
        WHERE i.investigation_session_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE interrogations AS i
        SET last_activity_at = COALESCE(
            (SELECT max(m.created_at) FROM messages AS m WHERE m.interrogation_id = i.id),
            i.started_at
        )
        WHERE i.last_activity_at IS NULL
        """
    )
    op.alter_column(
        "interrogations",
        "last_activity_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )
    op.create_index(
        "ix_interrogations_session_person",
        "interrogations",
        ["investigation_session_id", "suspect_id", "witness_id", "status"],
        unique=False,
    )

    op.create_table(
        "character_memories",
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("witness_id", sa.Uuid(), nullable=True),
        sa.Column("suspect_id", sa.Uuid(), nullable=True),
        sa.Column(
            "memory_data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "(witness_id IS NOT NULL AND suspect_id IS NULL) OR "
            "(witness_id IS NULL AND suspect_id IS NOT NULL)",
            name="ck_character_memories_exactly_one_character",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"]),
        sa.ForeignKeyConstraint(["suspect_id"], ["suspects.id"]),
        sa.ForeignKeyConstraint(["witness_id"], ["witnesses.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "suspect_id", name="uq_character_memory_case_suspect"),
        sa.UniqueConstraint("case_id", "witness_id", name="uq_character_memory_case_witness"),
    )
    op.create_index(
        "ix_character_memories_case_updated",
        "character_memories",
        ["case_id", "updated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_character_memories_case_updated", table_name="character_memories")
    op.drop_table("character_memories")
    op.drop_index("ix_interrogations_session_person", table_name="interrogations")
    op.drop_constraint(
        "fk_interrogations_session_id",
        "interrogations",
        type_="foreignkey",
    )
    op.drop_column("interrogations", "last_activity_at")
    op.drop_column("interrogations", "investigation_session_id")
