"""Put legacy question/answer pairs back in speaking order.

Revision ID: f47b3c8d6a21
Revises: d192a6f05c31
"""

from alembic import op
import sqlalchemy as sa


revision = "f47b3c8d6a21"
down_revision = "d192a6f05c31"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_messages_interrogation_sequence", "messages", type_="unique"
    )
    op.execute(
        """
        WITH ordered_messages AS (
            SELECT id,
                   row_number() OVER (
                       PARTITION BY interrogation_id
                       ORDER BY created_at,
                           CASE speaker
                               WHEN 'detective' THEN 0
                               WHEN 'character' THEN 1
                               ELSE 2
                           END,
                           id
                   )::integer AS sequence_no
            FROM messages
        )
        UPDATE messages AS message
        SET sequence_no = ordered_messages.sequence_no
        FROM ordered_messages
        WHERE message.id = ordered_messages.id
        """
    )
    op.create_unique_constraint(
        "uq_messages_interrogation_sequence",
        "messages",
        ["interrogation_id", "sequence_no"],
    )


def downgrade() -> None:
    # The original UUID-based ordering was never meaningful; keep the stable
    # sequence when rolling back this data-only correction.
    pass
