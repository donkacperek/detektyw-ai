"""Player accounts: unique nicknames and investigation progress owned by an account.

Revision ID: a3c91e5d7f20
Revises: f47b3c8d6a21

Investigations saved before accounts existed keep ``profile_id = NULL``. They are
not deleted, but no account sees them, so every player starts every case fresh.
"""

from alembic import op
import sqlalchemy as sa


revision = "a3c91e5d7f20"
down_revision = "f47b3c8d6a21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Accounts -----------------------------------------------------------
    op.add_column("detective_profiles", sa.Column("nickname_key", sa.String(120), nullable=True))
    op.add_column(
        "detective_profiles",
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Profiles were never created by the app before, but keep any manual rows valid:
    # duplicates get the row id appended so the unique constraint can be added.
    op.execute(
        """
        UPDATE detective_profiles AS p
        SET nickname_key = CASE
            WHEN ranked.position = 1 THEN ranked.key
            ELSE left(ranked.key, 80) || '#' || p.id::text
        END
        FROM (
            SELECT id,
                   lower(trim(display_name)) AS key,
                   row_number() OVER (
                       PARTITION BY lower(trim(display_name)) ORDER BY created_at, id
                   ) AS position
            FROM detective_profiles
        ) AS ranked
        WHERE ranked.id = p.id
        """
    )
    op.alter_column("detective_profiles", "nickname_key", existing_type=sa.String(120), nullable=False)
    op.create_unique_constraint(
        "uq_detective_profiles_nickname_key", "detective_profiles", ["nickname_key"]
    )

    # --- Investigation sessions belong to one account ----------------------
    op.add_column("investigation_sessions", sa.Column("profile_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_investigation_sessions_profile_id_detective_profiles",
        "investigation_sessions",
        "detective_profiles",
        ["profile_id"],
        ["id"],
    )
    op.create_index(
        "ix_investigation_sessions_profile_id", "investigation_sessions", ["profile_id"]
    )
    op.create_unique_constraint(
        "uq_investigation_sessions_profile_case",
        "investigation_sessions",
        ["profile_id", "case_id"],
    )

    # --- Character memory is scoped to one investigation -------------------
    op.add_column("character_memories", sa.Column("session_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_character_memories_session_id_investigation_sessions",
        "character_memories",
        "investigation_sessions",
        ["session_id"],
        ["id"],
    )
    op.drop_constraint("uq_character_memory_case_suspect", "character_memories", type_="unique")
    op.drop_constraint("uq_character_memory_case_witness", "character_memories", type_="unique")
    op.create_unique_constraint(
        "uq_character_memory_session_suspect", "character_memories", ["session_id", "suspect_id"]
    )
    op.create_unique_constraint(
        "uq_character_memory_session_witness", "character_memories", ["session_id", "witness_id"]
    )

    # --- Player reconstructions on the timeline ----------------------------
    op.add_column("timeline_events", sa.Column("session_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_timeline_events_session_id_investigation_sessions",
        "timeline_events",
        "investigation_sessions",
        ["session_id"],
        ["id"],
    )

    # --- Evidence analysis and notes per investigation ---------------------
    op.create_table(
        "evidence_progress",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_status", sa.String(20), nullable=False),
        sa.Column("detective_notes", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "analysis_status IN ('unexamined', 'in_progress', 'analyzed')",
            name="ck_evidence_progress_valid_analysis_status",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["investigation_sessions.id"],
            name="fk_evidence_progress_session_id_investigation_sessions",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_id"], ["evidence.id"], name="fk_evidence_progress_evidence_id_evidence"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_progress"),
        sa.UniqueConstraint(
            "session_id", "evidence_id", name="uq_evidence_progress_session_evidence"
        ),
    )


def downgrade() -> None:
    op.drop_table("evidence_progress")
    op.drop_constraint(
        "fk_timeline_events_session_id_investigation_sessions", "timeline_events", type_="foreignkey"
    )
    op.drop_column("timeline_events", "session_id")

    op.drop_constraint("uq_character_memory_session_witness", "character_memories", type_="unique")
    op.drop_constraint("uq_character_memory_session_suspect", "character_memories", type_="unique")
    # Account-scoped memories cannot be folded back into one row per case.
    op.execute("DELETE FROM character_memories WHERE session_id IS NOT NULL")
    op.create_unique_constraint(
        "uq_character_memory_case_witness", "character_memories", ["case_id", "witness_id"]
    )
    op.create_unique_constraint(
        "uq_character_memory_case_suspect", "character_memories", ["case_id", "suspect_id"]
    )
    op.drop_constraint(
        "fk_character_memories_session_id_investigation_sessions",
        "character_memories",
        type_="foreignkey",
    )
    op.drop_column("character_memories", "session_id")

    op.drop_constraint(
        "uq_investigation_sessions_profile_case", "investigation_sessions", type_="unique"
    )
    op.drop_index("ix_investigation_sessions_profile_id", table_name="investigation_sessions")
    op.drop_constraint(
        "fk_investigation_sessions_profile_id_detective_profiles",
        "investigation_sessions",
        type_="foreignkey",
    )
    op.drop_column("investigation_sessions", "profile_id")

    op.drop_constraint("uq_detective_profiles_nickname_key", "detective_profiles", type_="unique")
    op.drop_column("detective_profiles", "last_login_at")
    op.drop_column("detective_profiles", "nickname_key")
