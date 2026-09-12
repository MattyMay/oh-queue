from datetime import datetime
from functools import partial

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.orm import relationship as _relationship  # noqa: TID251

relationship = partial(_relationship, lazy="raise")
"""Declare a relationship that raises when code reads it unloaded.

Takes the same arguments as `sqlalchemy.orm.relationship`. An async session
cannot run SQL when code reads an attribute, so load the relationship in the
query instead, with `selectinload` or `joinedload`. Pass `lazy` only for a
relationship that every query must load, such as `lazy="joined"`.
"""


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class TimestampMixin:
    """Adds created_at / updated_at columns managed by the database.

    Both hold an instant, with its time zone, like every other time column
    that is not wall time.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
