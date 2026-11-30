"""add entries and the log of their changes

Revision ID: 2ab9af94140c
Revises: 4c399ecdef61
Create Date: 2026-11-30 11:44:24.110950

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2ab9af94140c"
down_revision: str | None = "4c399ecdef61"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OUTCOME = postgresql.ENUM(
    "helped", "not_found", "removed", "left", name="outcome", create_type=False
)


def upgrade() -> None:
    OUTCOME.create(op.get_bind())
    op.create_table(
        "entry",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("queue_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column(
            "status",
            sa.Enum("waiting", "being_helped", "closed", name="entry_status"),
            server_default="waiting",
            nullable=False,
        ),
        sa.Column("helper_id", sa.Integer(), nullable=True),
        sa.Column("outcome", OUTCOME, nullable=True),
        sa.Column(
            "pinned",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("priority", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'being_helped') = (helper_id IS NOT NULL)",
            name="entry_helper_while_being_helped",
        ),
        sa.CheckConstraint(
            "(status = 'closed') = (outcome IS NOT NULL)",
            name="entry_outcome_when_closed",
        ),
        sa.ForeignKeyConstraint(
            ["helper_id"],
            ["user_account.id"],
        ),
        sa.ForeignKeyConstraint(["queue_id"], ["queue.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["student_id"], ["user_account.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "entry_one_open_per_student_key",
        "entry",
        ["queue_id", "student_id"],
        unique=True,
        postgresql_where=sa.text("status != 'closed'"),
    )
    op.create_index(
        op.f("ix_entry_queue_id"), "entry", ["queue_id"], unique=False
    )
    op.create_table(
        "entry_event",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entry_id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "joined",
                "edited",
                "help_started",
                "help_stopped",
                "handed_off",
                "pinned",
                "unpinned",
                "closed",
                name="entry_event_kind",
            ),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("helper_id", sa.Integer(), nullable=True),
        sa.Column("outcome", OUTCOME, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'closed') = (outcome IS NOT NULL)",
            name="entry_event_outcome_when_closed",
        ),
        sa.CheckConstraint(
            "(kind IN ('help_started', 'handed_off')) = "
            "(helper_id IS NOT NULL)",
            name="entry_event_helper_when_help_starts",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["user_account.id"],
        ),
        sa.ForeignKeyConstraint(["entry_id"], ["entry.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["helper_id"],
            ["user_account.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_entry_event_entry_id"),
        "entry_event",
        ["entry_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_entry_event_entry_id"), table_name="entry_event")
    op.drop_table("entry_event")
    op.drop_index(op.f("ix_entry_queue_id"), table_name="entry")
    op.drop_index(
        "entry_one_open_per_student_key",
        table_name="entry",
        postgresql_where=sa.text("status != 'closed'"),
    )
    op.drop_table("entry")
    OUTCOME.drop(op.get_bind())
    sa.Enum(name="entry_event_kind").drop(op.get_bind())
    sa.Enum(name="entry_status").drop(op.get_bind())
