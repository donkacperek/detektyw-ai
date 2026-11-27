"""Give every message a stable order within its conversation.

Revision ID: 8c7af119d2b0
Revises: 4e39b8c5a261
"""

from alembic import op
import sqlalchemy as sa


revision = "8c7af119d2b0"
down_revision = "4e39b8c5a261"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("sequence_no", sa.Integer(), nullable=True))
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
    op.alter_column("messages", "sequence_no", existing_type=sa.Integer(), nullable=False)
    op.create_check_constraint(
        "ck_messages_positive_sequence", "messages", "sequence_no > 0"
    )
    op.create_unique_constraint(
        "uq_messages_interrogation_sequence",
        "messages",
        ["interrogation_id", "sequence_no"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_messages_interrogation_sequence", "messages", type_="unique"
    )
    op.drop_constraint("ck_messages_positive_sequence", "messages", type_="check")
    op.drop_column("messages", "sequence_no")
