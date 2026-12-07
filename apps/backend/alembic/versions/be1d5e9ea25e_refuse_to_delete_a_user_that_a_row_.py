"""Refuse to delete a user that a row refers to

Revision ID: be1d5e9ea25e
Revises: 2ab9af94140c
Create Date: 2026-12-07 00:17:52.186886

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "be1d5e9ea25e"
down_revision: str | None = "2ab9af94140c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


FOREIGN_KEYS = [
    ("course_member_user_id_fkey", "course_member", "user_id"),
    ("entry_student_id_fkey", "entry", "student_id"),
]
"""The name, table, and column of each foreign key that changes."""


def upgrade() -> None:
    for name, table, column in FOREIGN_KEYS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, "user_account", [column], ["id"])


def downgrade() -> None:
    for name, table, column in FOREIGN_KEYS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(
            name,
            table,
            "user_account",
            [column],
            ["id"],
            ondelete="CASCADE",
        )
