"""Fill an empty development database with sample users, courses, and queues.

Each queue is open, and has no hours.

Sign in as a sample user with the `dev_user` cookie. The seed runs only
with `DEV_AUTH` on, and only before any course exists. To seed again, wipe
the database first: `docker compose down -v`.

Usage:
    uv run python -m scripts.seed
"""

import asyncio
import sys
from zoneinfo import ZoneInfo

from app.core.config import Settings, get_settings
from app.core.roles import Role
from app.db.session import engine, new_transaction
from app.services.access import AccessService
from app.services.courses import CourseService
from app.services.entries import EntryService
from app.services.members import MemberService
from app.services.queues import QueueService
from app.services.system import SYSTEM

SUPERUSER = "admin@example.edu"
TIMEZONE = ZoneInfo("America/Detroit")
MEMBERS: dict[str, dict[str, Role]] = {
    "EECS 280": {
        "staff@example.edu": Role.staff,
        "student@example.edu": Role.student,
    },
    "EECS 281": {
        "staff@example.edu": Role.admin,
        "student@example.edu": Role.student,
    },
    "EECS 370": {},
}
QUEUES: dict[str, list[str]] = {
    "EECS 280": ["Office hours", "Lab"],
    "EECS 281": ["Office hours"],
    "EECS 370": ["Office hours"],
}


class SeedRefusedError(Exception):
    """The database or the settings are not fit to seed."""


def main() -> int:
    """Run the command. Return the process exit code."""
    return asyncio.run(_run(get_settings()))


async def _run(config: Settings) -> int:
    """Seed, then report. Return the process exit code."""
    try:
        async with new_transaction() as db:
            access = AccessService(db)
            courses = CourseService(db, access)
            queues = QueueService(db, access, courses)
            entries = EntryService(db, access, queues)
            await seed(
                courses,
                MemberService(db, access, courses, entries),
                queues,
                access,
                config,
            )
    except SeedRefusedError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        await engine.dispose()
    print(f"Super user: {SUPERUSER}")
    print("Members: staff@example.edu, student@example.edu")
    print("Sign in as one with the cookie dev_user=<email address>.")
    return 0


async def seed(
    courses: CourseService,
    members: MemberService,
    queues: QueueService,
    access: AccessService,
    config: Settings,
) -> None:
    """Add the sample super user, courses, members, and queues.

    Args:
        courses: The service that adds the courses.
        members: The service that adds the members.
        queues: The service that adds the queues.
        access: The service that grants super user status.
        config: The settings. `DEV_AUTH` must be on.

    Raises:
        SeedRefusedError: `DEV_AUTH` is off, or a course already exists.
    """
    if not config.DEV_AUTH:
        msg = "Seed only a development database: DEV_AUTH is off."
        raise SeedRefusedError(msg)
    if (await courses.list_with_roles(SYSTEM)).courses:
        msg = "The database already has courses. Wipe it first."
        raise SeedRefusedError(msg)
    await access.grant_superuser(SYSTEM, SUPERUSER)
    for name, roles in MEMBERS.items():
        course = await courses.create(SYSTEM, name, TIMEZONE)
        for email, role in roles.items():
            await members.add(SYSTEM, course.id, email, role)
        for queue in QUEUES[name]:
            added = await queues.create(SYSTEM, course.id, queue)
            await queues.open(SYSTEM, added.id)


if __name__ == "__main__":
    raise SystemExit(main())
