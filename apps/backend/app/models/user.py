from typing import TYPE_CHECKING

from sqlalchemy import Index, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, relationship

if TYPE_CHECKING:
    from app.models.course import CourseMember


class User(Base, TimestampMixin):
    """A person who signed in through the identity provider.

    `email` is in lowercase, so that one person has one row whatever case
    an address arrives in.
    """

    __tablename__ = "user_account"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    first_name: Mapped[str] = mapped_column(String(150), default="")
    last_name: Mapped[str] = mapped_column(String(150), default="")
    picture_url: Mapped[str | None] = mapped_column(String(2048), default=None)
    is_superuser: Mapped[bool] = mapped_column(
        default=False, server_default=false()
    )
    memberships: Mapped[list["CourseMember"]] = relationship(
        back_populates="user", passive_deletes="all"
    )


USER_EMAIL_KEY = Index("ix_user_account_email", User.email, unique=True)
"""One user for each address."""
