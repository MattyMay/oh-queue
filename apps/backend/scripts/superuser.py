"""Grant or revoke super user status.

A super user creates and deletes courses, and has the admin role in every
course. `grant` adds the user when nobody with the address has signed in
yet. Their name comes from the identity provider when they first sign in.

Usage:
    uv run python -m scripts.superuser grant <email>
    uv run python -m scripts.superuser revoke <email>
"""

import argparse
import asyncio
import sys

from app.db.session import engine, new_transaction
from app.services.access import AccessService
from app.services.system import SYSTEM


def main(argv: list[str] | None = None) -> int:
    """Run the command. Return the process exit code.

    Args:
        argv: The arguments, without the program name. Defaults to the
            arguments the process was started with.
    """
    parser = argparse.ArgumentParser(prog="python -m scripts.superuser")
    parser.add_argument("action", choices=["grant", "revoke"])
    parser.add_argument("email")
    args = parser.parse_args(argv)
    return asyncio.run(_run(args.action, args.email))


async def _run(action: str, email: str) -> int:
    """Grant or revoke, then report. Return the process exit code."""
    async with new_transaction() as db:
        access = AccessService(db)
        if action == "grant":
            await access.grant_superuser(SYSTEM, email)
            print(f"{email} is a super user.")
            code = 0
        elif await access.revoke_superuser(SYSTEM, email) is None:
            print(f"No user has the address {email}.", file=sys.stderr)
            code = 1
        else:
            print(f"{email} is not a super user.")
            code = 0
    await engine.dispose()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
