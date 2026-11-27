"""Normalize active chat state and enforce one active interview per person.

Revision ID: d192a6f05c31
Revises: 8c7af119d2b0
"""

from alembic import op
import sqlalchemy as sa


revision = "d192a6f05c31"
down_revision = "8c7af119d2b0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE interrogations AS i
        SET status = 'paused'
        FROM investigation_sessions AS s
        WHERE i.investigation_session_id = s.id
          AND i.status = 'active'
          AND s.status <> 'active'
        """
    )
    op.execute(
        "UPDATE interrogations SET status = 'paused' "
        "WHERE status = 'active' AND investigation_session_id IS NULL"
    )
    op.execute(
        """
        WITH ranked AS (
            SELECT id,
                   row_number() OVER (
                       PARTITION BY investigation_session_id,
                           CASE WHEN suspect_id IS NOT NULL THEN 'suspect' ELSE 'witness' END,
                           COALESCE(suspect_id, witness_id)
                       ORDER BY last_activity_at DESC, started_at DESC, id DESC
                   ) AS position
            FROM interrogations
            WHERE status = 'active'
              AND investigation_session_id IS NOT NULL
        )
        UPDATE interrogations AS i
        SET status = 'paused'
        FROM ranked
        WHERE i.id = ranked.id AND ranked.position > 1
        """
    )
    op.create_index(
        "uq_active_interrogation_session_suspect",
        "interrogations",
        ["investigation_session_id", "suspect_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND suspect_id IS NOT NULL"),
    )
    op.create_index(
        "uq_active_interrogation_session_witness",
        "interrogations",
        ["investigation_session_id", "witness_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND witness_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_active_interrogation_session_witness", table_name="interrogations"
    )
    op.drop_index(
        "uq_active_interrogation_session_suspect", table_name="interrogations"
    )
