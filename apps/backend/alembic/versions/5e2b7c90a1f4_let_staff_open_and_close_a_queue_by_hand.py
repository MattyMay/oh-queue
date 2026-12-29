"""let staff open and close a queue by hand

Revision ID: 5e2b7c90a1f4
Revises: 7c1e5a90d3b2
Create Date: 2026-12-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5e2b7c90a1f4"
down_revision: str | None = "7c1e5a90d3b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "queue", sa.Column("override_open", sa.Boolean(), nullable=True)
    )
    op.add_column(
        "queue",
        sa.Column("override_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "queue_override_open_with_at",
        "queue",
        "(override_open IS NULL) = (override_at IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("queue_override_open_with_at", "queue", type_="check")
    op.drop_column("queue", "override_at")
    op.drop_column("queue", "override_open")
