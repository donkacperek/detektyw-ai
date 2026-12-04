"""Journal notebooks: the detective's journal becomes calendar notebooks.

Revision ID: b5d2e8f1c904
Revises: a3c91e5d7f20

Every journal entry becomes one page of a notebook, dated by calendar day. Notes
written before this change are moved into a notebook called "Notes służbowy" in
their own investigation; notes from the same day are joined into one page, with
their old titles kept as headings, so nothing is lost.
"""

from collections import OrderedDict
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision = "b5d2e8f1c904"
down_revision = "a3c91e5d7f20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "journal_notebooks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("investigation_sessions.id", name="fk_journal_notebooks_session_id_investigation_sessions"),
            nullable=False,
        ),
        sa.Column("title", sa.String(60), nullable=False),
        sa.Column("color", sa.String(20), nullable=False, server_default="black"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "color IN ('black', 'oxblood', 'green', 'brown', 'navy')",
            name="ck_journal_notebooks_valid_color",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_journal_notebooks"),
    )
    op.create_index("ix_journal_notebooks_session_id", "journal_notebooks", ["session_id"])
    op.add_column(
        "detective_notes",
        sa.Column(
            "notebook_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey(
                "journal_notebooks.id",
                name="fk_detective_notes_notebook_id_journal_notebooks",
                ondelete="CASCADE",
            ),
            nullable=True,
        ),
    )
    op.add_column("detective_notes", sa.Column("entry_date", sa.Date(), nullable=True))
    op.create_index("ix_detective_notes_notebook_id", "detective_notes", ["notebook_id"])

    bind = op.get_bind()
    notes = bind.execute(
        sa.text(
            """
            SELECT id, session_id, title, content, created_at::date AS day
            FROM detective_notes
            WHERE session_id IS NOT NULL
            ORDER BY session_id, created_at, id
            """
        )
    ).all()
    pages: "OrderedDict[tuple, list]" = OrderedDict()
    for note in notes:
        pages.setdefault((note.session_id, note.day), []).append(note)
    notebooks: dict = {}
    for (session_id, day), same_day in pages.items():
        if session_id not in notebooks:
            notebooks[session_id] = uuid4()
            bind.execute(
                sa.text(
                    "INSERT INTO journal_notebooks (id, session_id, title, color) "
                    "VALUES (:id, :session_id, 'Notes służbowy', 'black')"
                ),
                {"id": notebooks[session_id], "session_id": session_id},
            )
        keeper = same_day[0]
        if len(same_day) == 1:
            content = keeper.content
        else:
            content = "\n\n".join(
                f"{item.title}\n{item.content}" if item.title else item.content
                for item in same_day
            )
        bind.execute(
            sa.text(
                "UPDATE detective_notes SET notebook_id = :notebook, entry_date = :day, "
                "content = :content WHERE id = :id"
            ),
            {"notebook": notebooks[session_id], "day": day, "content": content, "id": keeper.id},
        )
        for item in same_day[1:]:
            bind.execute(sa.text("DELETE FROM detective_notes WHERE id = :id"), {"id": item.id})

    op.create_unique_constraint(
        "uq_detective_notes_notebook_date", "detective_notes", ["notebook_id", "entry_date"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_detective_notes_notebook_date", "detective_notes", type_="unique")
    op.drop_index("ix_detective_notes_notebook_id", table_name="detective_notes")
    op.drop_column("detective_notes", "entry_date")
    op.drop_column("detective_notes", "notebook_id")
    op.drop_index("ix_journal_notebooks_session_id", table_name="journal_notebooks")
    op.drop_table("journal_notebooks")
