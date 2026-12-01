"""Write or verify the committed OpenAPI schema and the link functions.

The schema is the contract for anyone who calls the API outside the web
interface. Committing it makes every change to that contract show up in the
diff of the pull request that causes it. The link functions in
`app/schemas/endpoints.py` come from the schema.

Both modes first check the schema names (`scripts.schema_names`) and the
response shapes (`scripts.response_shapes`), and stop when one fails.

Usage:
    uv run python -m scripts.openapi            # write the schema
    uv run python -m scripts.openapi --check    # fail if it is out of date
"""

import json
import sys
from pathlib import Path

from app.main import app
from scripts.endpoints import ENDPOINTS, render
from scripts.response_shapes import shape_problems
from scripts.schema_names import naming_problems

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "openapi.json"
WRITE = "npm run generate, from the repo root"


def main() -> int:
    """Run the command. Return the process exit code."""
    schema = app.openapi()
    messages = [
        *map(str, naming_problems(schema)),
        *map(str, shape_problems(schema)),
    ]
    if messages:
        print("\n".join(messages), file=sys.stderr)
        return 1

    files = {
        SCHEMA: json.dumps(schema, indent=2, sort_keys=True) + "\n",
        ROOT / ENDPOINTS: render(schema),
    }
    if "--check" not in sys.argv:
        for path, text in files.items():
            path.write_text(text)
        return 0
    stale = [path for path, text in files.items() if _stale(path, text)]
    for path in stale:
        print(
            f"{path.name} is out of date. Update it with: {WRITE}",
            file=sys.stderr,
        )
    return 1 if stale else 0


def _stale(path: Path, text: str) -> bool:
    """Tell whether a file is missing, or holds other text."""
    return not path.exists() or path.read_text() != text


if __name__ == "__main__":
    raise SystemExit(main())
