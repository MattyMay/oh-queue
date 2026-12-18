"""store each user's address in lowercase

Revision ID: d4e799928ecf
Revises: 41ed4d5cddb4
Create Date: 2026-12-18 02:05:11.133946

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4e799928ecf"
down_revision: str | None = "41ed4d5cddb4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


USER = sa.table(
    "user_account", sa.column("id", sa.Integer), sa.column("email", sa.String)
)


def upgrade() -> None:
    clashes = (
        op.get_bind()
        .execute(
            sa.select(sa.func.array_agg(USER.c.id))
            .group_by(sa.func.lower(USER.c.email))
            .having(sa.func.count() > 1)
        )
        .scalars()
        .all()
    )
    if clashes:
        groups = "; ".join(
            ", ".join(str(user_id) for user_id in sorted(ids))
            for ids in sorted(clashes)
        )
        msg = (
            "These users have one address in different cases, by user id: "
            f"{groups}. Merge each group into one user by hand. Then upgrade "
            "again."
        )
        raise RuntimeError(msg)
    op.execute(
        sa.update(USER)
        .where(USER.c.email != sa.func.lower(USER.c.email))
        .values(email=sa.func.lower(USER.c.email))
    )


def downgrade() -> None:
    # The old case of each address is gone. The code before this revision
    # works with lowercase addresses, so they stay as they are.
    pass
