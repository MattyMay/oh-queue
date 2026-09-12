"""The dev container's app, with a port for an editor's debugger.

`docker-compose.yml` serves this module instead of `app.main`. Uvicorn's
reloader does not import it, so only the process that serves requests
listens, and each reload listens again. Tests and scripts import `app.main`,
so they never listen.
"""

import debugpy

from app.main import app

DEBUGPY_PORT = 5678

debugpy.listen(("0.0.0.0", DEBUGPY_PORT))  # noqa: S104

__all__ = ["app"]
