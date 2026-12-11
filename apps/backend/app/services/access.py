from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app import models
from app.core.roles import Role
from app.services.errors import PermissionDeniedError
from app.services.system import System
from app.services.users import User, find_or_add_row, find_row, to_user

type Actor = User | System
"""Who asks a service to act: a signed-in user, or the app itself."""


class AccessService:
    """Decides who may do what, and grants the power to do it."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def role_in(self, actor: Actor, course_id: int) -> Role | None:
        """Return the role an actor has in a course.

        A super user, and the app itself, have the admin role in every
        course.

        Args:
            actor: Who asks.
            course_id: The course.

        Returns:
            The role, or None when the actor is not a member of the course.
        """
        if isinstance(actor, System) or actor.is_superuser:
            return Role.admin
        member = await self._db.get(models.CourseMember, (course_id, actor.id))
        return member.role if member is not None else None

    async def roles(self, actor: Actor) -> dict[int, Role]:
        """Return the role an actor has in each course they have one in.

        A super user, and the app itself, have the admin role in every
        course.

        Args:
            actor: Who asks.

        Returns:
            The role for each course id.
        """
        if isinstance(actor, System) or actor.is_superuser:
            ids = await self._db.scalars(select(models.Course.id))
            return dict.fromkeys(ids, Role.admin)
        members = await self._db.scalars(
            select(models.CourseMember).where(
                models.CourseMember.user_id == actor.id
            )
        )
        return {member.course_id: member.role for member in members}

    async def highest_shared_role(
        self, actor: Actor, user_id: int
    ) -> Role | None:
        """Return the actor's highest role in the courses a user is in.

        A super user, and the app itself, have the admin role.

        Args:
            actor: Who asks.
            user_id: The user whose courses count.

        Returns:
            The highest role the actor has in a course where the user is a
            member, or None when they share no course.
        """
        if isinstance(actor, System) or actor.is_superuser:
            return Role.admin
        theirs = aliased(models.CourseMember)
        roles = await self._db.scalars(
            select(models.CourseMember.role)
            .join(theirs, theirs.course_id == models.CourseMember.course_id)
            .where(
                models.CourseMember.user_id == actor.id,
                theirs.user_id == user_id,
            )
        )
        highest: Role | None = None
        for role in roles:
            if highest is None or not highest.includes(role):
                highest = role
        return highest

    async def grant_superuser(self, actor: Actor, email: str) -> User:
        """Make the user with an address a super user.

        Args:
            actor: Who asks. Only a super user may grant.
            email: The user's address. The user is added when they are new.

        Returns:
            The user.

        Raises:
            PermissionDeniedError: The actor is not a super user.
        """
        await self.require_superuser(actor)
        row = await find_or_add_row(self._db, email)
        row.is_superuser = True
        await self._db.flush()
        return to_user(row)

    async def revoke_superuser(self, actor: Actor, email: str) -> User | None:
        """Take super user status from the user with an address.

        A super user cannot revoke their own status.

        Args:
            actor: Who asks. Only a super user may revoke.
            email: The user's address.

        Returns:
            The user, or None when no user has the address.

        Raises:
            PermissionDeniedError: The actor is not a super user, or is the
                user with the address.
        """
        await self.require_superuser(actor)
        row = await find_row(self._db, email)
        if row is None:
            return None
        if isinstance(actor, User) and actor.id == row.id:
            msg = "A super user cannot revoke their own status"
            raise PermissionDeniedError(msg)
        row.is_superuser = False
        await self._db.flush()
        return to_user(row)

    async def require_superuser(self, actor: Actor) -> None:
        """Refuse an actor that is not a super user.

        Args:
            actor: Who asks.

        Raises:
            PermissionDeniedError: The actor is not a super user.
        """
        if not (isinstance(actor, System) or actor.is_superuser):
            msg = "Super users only"
            raise PermissionDeniedError(msg)
