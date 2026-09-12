"""Write or verify the committed OpenAPI schema.

The schema is the contract for anyone who calls the API outside the web
interface. Committing it makes every change to that contract show up in the
diff of the pull request that causes it.

Both modes first check the schema names and the response shapes against
the conventions in `AGENTS.md`, and stop when one breaks them.

Usage:
    uv run python -m scripts.openapi            # write the schema
    uv run python -m scripts.openapi --check    # fail if it is out of date
"""

import json
import sys
from collections.abc import Sequence
from pathlib import Path

from app.main import app
from scripts.response_shapes import shape_problems
from scripts.schema_names import naming_problems

SCHEMA = Path(__file__).resolve().parent.parent / "openapi.json"
WRITE = "npm run generate, from the repo root"
NAMING = "See 'Response bodies' in apps/backend/AGENTS.md."
SHAPES = "See 'Response bodies' in apps/backend/AGENTS.md."


def main() -> int:
    """Run the command. Return the process exit code."""
    schema = app.openapi()
    messages = [
        *_explained(naming_problems(schema), NAMING),
        *_explained(shape_problems(schema), SHAPES),
    ]
    if messages:
        print("\n".join(messages), file=sys.stderr)
        return 1

    text = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    if "--check" not in sys.argv:
        SCHEMA.write_text(text)
        return 0
    if not SCHEMA.exists():
        print(
            f"{SCHEMA.name} is missing. Write it with: {WRITE}", file=sys.stderr
        )
        return 1
    if SCHEMA.read_text() != text:
        print(
            f"{SCHEMA.name} is out of date. Update it with: {WRITE}",
            file=sys.stderr,
        )
        return 1
    return 0


def _explained(problems: Sequence[object], pointer: str) -> list[str]:
    """Return each problem's message, then the pointer, or nothing."""
    return [*map(str, problems), pointer] if problems else []


if __name__ == "__main__":
    raise SystemExit(main())
