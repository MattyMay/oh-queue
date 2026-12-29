from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app import models
from app.core.roles import Role, StaffRole
from app.services.access import AccessService, Actor
from app.services.courses import CourseAction, CourseService
from app.services.duplicates import refuse_duplicate
from app.services.entries import EntryService
from app.services.errors import NotFoundError, PermissionDeniedError
from app.services.rules import Action, Guard, Rule, is_admin
from app.services.system import System
from app.services.users import (
    User,
    find_or_add_row,
    find_or_add_rows,
    to_user,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _MemberState:
    """What the rules of a member decide from.

    `own` tells whether the member is the actor.
    """

    own: bool


class MemberAction(Action):
    """What a reader may do to a member of a course, and who may.

    An admin may not change or remove themselves, so that a course does not
    lose its last admin by mistake. The course's actions check each read.
    """

    change_role = Rule[_MemberState](
        who=is_admin,
        when=lambda m: not m.own,
        refusal=PermissionDeniedError,
    )
    remove = Rule[_MemberState](
        who=is_admin,
        when=lambda m: not m.own,
        refusal=PermissionDeniedError,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Member:
    """A user who has a role in a course.

    `allowed_actions` holds what the actor who asked for it may do to it now.
    """

    course_id: int
    user: User
    role: Role
    allowed_actions: frozenset[MemberAction]


@dataclass(frozen=True, slots=True, kw_only=True)
class RosterChange:
    """What a roster changes in the members of a course.

    `added` holds the addresses that become students. `removed` holds the
    students who are not on the roster, and `kept` counts those who are.
    `staff` holds the addresses on the roster of staff and admins, whose
    role does not change.
    """

    added: list[str]
    removed: list[User]
    kept: int
    staff: list[str]


@dataclass(frozen=True, slots=True, kw_only=True)
class StaffChange:
    """What happened to each address that was given a staff role.

    `added` holds the new members, and `raised` the members who had a lower
    role. `unchanged` holds those who had the role, or a higher one.
    """

    added: list[str]
    raised: list[str]
    unchanged: list[str]


class MemberService:
    """Lists, adds, changes, and removes the members of courses."""

    def __init__(
        self,
        db: AsyncSession,
        access: AccessService,
        courses: CourseService,
        entries: EntryService,
    ) -> None:
        self._db = db
        self._access = access
        self._courses = courses
        self._entries = entries
        self._guard = Guard[models.CourseMember, _MemberState, MemberAction](
            access, MemberAction, _states
        )

    async def list_for_course(
        self, actor: Actor, course_id: int
    ) -> list[Member]:
        """Return the members of a course: admins, then staff, then students.

        Args:
            actor: Who asks. Only an admin of the course may read them.
            course_id: The course.

        Returns:
            The members. Those with the same role are in order of address.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        await self._courses.load(actor, course_id, CourseAction.read_members)
        rows = sorted(
            await self._rows(course_id),
            key=lambda row: (_ORDER.index(row.role), row.user.email),
        )
        role = await self._access.role_in(actor, course_id)
        allowed_actions_per_member = await self._guard.allowed_actions_per_row(
            actor, role, rows
        )
        return [
            _to_member(row, allowed_actions)
            for row, allowed_actions in zip(
                rows, allowed_actions_per_member, strict=True
            )
        ]

    async def add(
        self, actor: Actor, course_id: int, email: str, role: Role
    ) -> Member:
        """Give the user with an address a role in a course.

        Args:
            actor: Who asks. Only an admin of the course may add a member.
            course_id: The course.
            email: The user's address. The user is added when they are new.
            role: The role to give.

        Returns:
            The new member.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
            ConflictError: The user is already a member of the course.
        """
        await self._courses.load(actor, course_id, CourseAction.add_member)
        user = await find_or_add_row(self._db, email)
        async with refuse_duplicate(
            self._db,
            models.COURSE_MEMBER_KEY,
            "Already a member of this course",
        ):
            self._db.add(
                models.CourseMember(
                    course_id=course_id, user_id=user.id, role=role
                )
            )
        return await self._read(actor, course_id, user.id)

    async def get(self, actor: Actor, course_id: int, user_id: int) -> Member:
        """Return a member of a course.

        Args:
            actor: Who asks. An admin of the course may read any member. A
                member may read themselves.
            course_id: The course.
            user_id: The member's user.

        Returns:
            The member.

        Raises:
            NotFoundError: The course does not exist, or the user is not a
                member of it.
            PermissionDeniedError: The actor is not a member of the course,
                or reads another member without the admin role.
        """
        action = (
            CourseAction.read
            if _user_id(actor) == user_id
            else CourseAction.read_members
        )
        await self._courses.load(actor, course_id, action)
        return await self._read(actor, course_id, user_id)

    async def change_role(
        self, actor: Actor, course_id: int, user_id: int, role: Role
    ) -> Member:
        """Give a member another role. Their open entries do not change.

        Args:
            actor: Who asks. Only an admin of the course may, and not for
                themselves.
            course_id: The course.
            user_id: The member's user.
            role: The new role.

        Returns:
            The member.

        Raises:
            NotFoundError: The course does not exist, or the user is not a
                member of it.
            PermissionDeniedError: The actor is not an admin of the course,
                or is the member.
        """
        await self._check(actor, course_id, user_id, MemberAction.change_role)
        changed = await self._db.scalar(
            update(models.CourseMember)
            .where(
                models.CourseMember.course_id == course_id,
                models.CourseMember.user_id == user_id,
            )
            .values(role=role)
            .returning(models.CourseMember.user_id)
        )
        if changed is None:
            raise _not_found()
        return await self._read(actor, course_id, user_id)

    async def remove(self, actor: Actor, course_id: int, user_id: int) -> None:
        """Remove a member from a course, and close their open entries.

        The entries close as `removed`. The user stays in the app.

        Args:
            actor: Who asks. Only an admin of the course may, and not for
                themselves.
            course_id: The course.
            user_id: The member's user.

        Raises:
            NotFoundError: The course does not exist, or the user is not a
                member of it.
            PermissionDeniedError: The actor is not an admin of the course,
                or is the member.
        """
        await self._check(actor, course_id, user_id, MemberAction.remove)
        removed = await self._db.scalar(
            delete(models.CourseMember)
            .where(
                models.CourseMember.course_id == course_id,
                models.CourseMember.user_id == user_id,
            )
            .returning(models.CourseMember.user_id)
        )
        if removed is None:
            raise _not_found()
        await self._entries.close_for_students(actor, course_id, [user_id])

    async def add_staff(
        self,
        actor: Actor,
        course_id: int,
        emails: Collection[str],
        staff_role: StaffRole,
    ) -> StaffChange:
        """Give each address a staff role in a course.

        A member with a lower role gets the new one. No role is lowered.

        Args:
            actor: Who asks. Only an admin of the course may.
            course_id: The course.
            emails: The addresses, in any case. A new user is added.
            staff_role: The role to give.

        Returns:
            What happened to each address.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        await self._courses.load(actor, course_id, CourseAction.add_member)
        await self._lock_members(course_id)
        role = Role(staff_role.value)
        members = {row.user.email: row for row in await self._rows(course_id)}
        wanted = {email.lower() for email in emails}
        raised = {
            email: row.user_id
            for email, row in members.items()
            if email in wanted and not row.role.includes(role)
        }
        added = wanted - members.keys()
        await self._add_all(course_id, added, role)
        await self._db.execute(
            update(models.CourseMember)
            .where(
                models.CourseMember.course_id == course_id,
                models.CourseMember.user_id.in_(raised.values()),
            )
            .values(role=role)
        )
        return StaffChange(
            added=sorted(added),
            raised=sorted(raised),
            unchanged=sorted(wanted - added - raised.keys()),
        )

    async def preview_roster(
        self, actor: Actor, course_id: int, emails: Collection[str]
    ) -> RosterChange:
        """Return what `set_roster` would change now. Nothing changes.

        Args:
            actor: Who asks. Only an admin of the course may.
            course_id: The course.
            emails: The address of each student, in any case.

        Returns:
            What would change.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        await self._courses.load(actor, course_id, CourseAction.set_roster)
        return await self._roster_change(course_id, emails)

    async def set_roster(
        self, actor: Actor, course_id: int, emails: Collection[str]
    ) -> RosterChange:
        """Make the students of a course those on a roster.

        A student who is not on the roster is removed, and their open
        entries close as `removed`. Staff and admins keep their role.

        Args:
            actor: Who asks. Only an admin of the course may.
            course_id: The course.
            emails: The address of each student, in any case. A new user is
                added.

        Returns:
            What changed.

        Raises:
            NotFoundError: The course does not exist.
            PermissionDeniedError: The actor is not an admin of the course.
        """
        await self._courses.load(actor, course_id, CourseAction.set_roster)
        await self._lock_members(course_id)
        change = await self._roster_change(course_id, emails)
        await self._add_all(course_id, change.added, Role.student)
        removed_ids = [user.id for user in change.removed]
        await self._db.execute(
            delete(models.CourseMember).where(
                models.CourseMember.course_id == course_id,
                models.CourseMember.user_id.in_(removed_ids),
            )
        )
        await self._entries.close_for_students(actor, course_id, removed_ids)
        return change

    async def _check(
        self, actor: Actor, course_id: int, user_id: int, action: MemberAction
    ) -> None:
        """Refuse a change to a member that the action's rule does not allow.

        Raises:
            NotFoundError: The course does not exist, or the user is not a
                member of it.
            PermissionDeniedError: The rule refuses the actor.
        """
        await self._courses.load(actor, course_id, CourseAction.read_members)
        await self._guard.check(
            actor, course_id, await self._row(course_id, user_id), action
        )

    async def _read(self, actor: Actor, course_id: int, user_id: int) -> Member:
        """Return a member as they are now, with what the actor may do.

        Raises:
            NotFoundError: The user is not a member of the course.
        """
        row = await self._row(course_id, user_id)
        role = await self._access.role_in(actor, course_id)
        return _to_member(
            row, await self._guard.allowed_actions(actor, role, row)
        )

    async def _row(self, course_id: int, user_id: int) -> models.CourseMember:
        """Return the row of a member, with its user loaded.

        Raises:
            NotFoundError: The user is not a member of the course.
        """
        row = await self._db.scalar(
            select(models.CourseMember)
            .where(
                models.CourseMember.course_id == course_id,
                models.CourseMember.user_id == user_id,
            )
            .options(joinedload(models.CourseMember.user))
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise _not_found()
        return row

    async def _rows(self, course_id: int) -> Sequence[models.CourseMember]:
        """Return the row of each member of a course, with its user loaded."""
        rows = await self._db.scalars(
            select(models.CourseMember)
            .where(models.CourseMember.course_id == course_id)
            .options(joinedload(models.CourseMember.user))
            .execution_options(populate_existing=True)
        )
        return rows.all()

    async def _lock_members(self, course_id: int) -> None:
        """Make other changes to many members of the course wait for this one.

        Two rosters at once would otherwise leave the students of both.
        """
        await self._db.execute(
            select(models.Course.id)
            .where(models.Course.id == course_id)
            .with_for_update(key_share=True)
        )

    async def _roster_change(
        self, course_id: int, emails: Collection[str]
    ) -> RosterChange:
        """Compare a roster with the members of a course."""
        rows = await self._rows(course_id)
        listed = {email.lower() for email in emails}
        students = [row.user for row in rows if row.role is Role.student]
        removed = [user for user in students if user.email not in listed]
        return RosterChange(
            added=sorted(listed - {row.user.email for row in rows}),
            removed=[
                to_user(user)
                for user in sorted(removed, key=lambda user: user.email)
            ],
            kept=len(students) - len(removed),
            staff=sorted(
                row.user.email
                for row in rows
                if row.role is not Role.student and row.user.email in listed
            ),
        )

    async def _add_all(
        self, course_id: int, emails: Collection[str], role: Role
    ) -> None:
        """Give each address a role, unless it became a member meanwhile."""
        if not emails:
            return
        users = await find_or_add_rows(self._db, emails)
        await self._db.execute(
            insert(models.CourseMember)
            .values(
                [
                    {"course_id": course_id, "user_id": user.id, "role": role}
                    for user in users
                ]
            )
            .on_conflict_do_nothing()
        )


_ORDER = [Role.admin, Role.staff, Role.student]


async def _states(
    actor: Actor, _role: Role | None, members: Sequence[models.CourseMember]
) -> list[_MemberState]:
    """Return the state of each member that the rules decide from."""
    actor_id = _user_id(actor)
    return [_MemberState(own=member.user_id == actor_id) for member in members]


def _user_id(actor: Actor) -> int | None:
    """Return the actor's user id, or None for the app itself."""
    return None if isinstance(actor, System) else actor.id


def _not_found() -> NotFoundError:
    """Return the error for a user who is not a member of the course."""
    return NotFoundError("Member not found")


def _to_member(
    row: models.CourseMember, allowed_actions: frozenset[MemberAction]
) -> Member:
    """Copy a member row into a `Member`, with what an actor may do to it."""
    return Member(
        course_id=row.course_id,
        user=to_user(row.user),
        role=row.role,
        allowed_actions=allowed_actions,
    )
