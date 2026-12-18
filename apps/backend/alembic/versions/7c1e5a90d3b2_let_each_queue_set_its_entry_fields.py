"""let each queue set its entry fields

Revision ID: 7c1e5a90d3b2
Revises: d4e799928ecf
Create Date: 2026-12-18 13:05:12.418306

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7c1e5a90d3b2"
down_revision: str | None = "d4e799928ecf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FIELD_SETTING = postgresql.ENUM(
    "required", "optional", "off", name="field_setting", create_type=False
)


def upgrade() -> None:
    FIELD_SETTING.create(op.get_bind())
    for column, default in (
        ("description_setting", "required"),
        ("location_setting", "off"),
        ("meeting_link_setting", "off"),
    ):
        op.add_column(
            "queue",
            sa.Column(
                column, FIELD_SETTING, server_default=default, nullable=False
            ),
        )
    op.add_column(
        "entry", sa.Column("location", sa.String(length=200), nullable=True)
    )
    op.add_column(
        "entry",
        sa.Column("meeting_link", sa.String(length=2000), nullable=True),
    )
    op.alter_column(
        "entry",
        "description",
        existing_type=sa.String(length=500),
        nullable=True,
    )


def downgrade() -> None:
    op.execute("UPDATE entry SET description = '' WHERE description IS NULL")
    op.alter_column(
        "entry",
        "description",
        existing_type=sa.String(length=500),
        nullable=False,
    )
    op.drop_column("entry", "meeting_link")
    op.drop_column("entry", "location")
    op.drop_column("queue", "meeting_link_setting")
    op.drop_column("queue", "location_setting")
    op.drop_column("queue", "description_setting")
    FIELD_SETTING.drop(op.get_bind())
