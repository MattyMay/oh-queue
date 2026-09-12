"""Allow each queue only one source of open times

Revision ID: da34a8b79d61
Revises: ea9a41f2ed37
Create Date: 2026-10-05 15:44:28.802500

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "da34a8b79d61"
down_revision: str | None = "ea9a41f2ed37"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


HOURS_SOURCE = postgresql.ENUM(
    "schedules", "calendar", name="hours_source", create_type=False
)
CHILDREN = {"queue_schedule": "schedules", "queue_calendar": "calendar"}


def upgrade() -> None:
    HOURS_SOURCE.create(op.get_bind())
    op.add_column("queue", sa.Column("hours_source", HOURS_SOURCE))
    op.create_unique_constraint(
        "queue_id_hours_source_key", "queue", ["id", "hours_source"]
    )
    for table, source in CHILDREN.items():
        queue = sa.table(
            "queue", sa.column("id"), sa.column("hours_source", HOURS_SOURCE)
        )
        child = sa.table(table, sa.column("queue_id"))
        op.execute(
            sa.update(queue)
            .where(queue.c.id.in_(sa.select(child.c.queue_id)))
            .values(hours_source=source)
        )
        op.add_column(
            table,
            sa.Column(
                "source", HOURS_SOURCE, server_default=source, nullable=False
            ),
        )
        op.create_check_constraint(
            f"{table}_source_{source}", table, f"source = '{source}'"
        )
        op.drop_constraint(f"{table}_queue_id_fkey", table, type_="foreignkey")
        op.create_foreign_key(
            f"{table}_queue_id_source_fkey",
            table,
            "queue",
            ["queue_id", "source"],
            ["id", "hours_source"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    for table, source in CHILDREN.items():
        op.drop_constraint(
            f"{table}_queue_id_source_fkey", table, type_="foreignkey"
        )
        op.create_foreign_key(
            f"{table}_queue_id_fkey",
            table,
            "queue",
            ["queue_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.drop_constraint(f"{table}_source_{source}", table, type_="check")
        op.drop_column(table, "source")
    op.drop_constraint("queue_id_hours_source_key", "queue", type_="unique")
    op.drop_column("queue", "hours_source")
    HOURS_SOURCE.drop(op.get_bind())
