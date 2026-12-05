"""The Postgres server that the tests and the `migrations` check run on.

It is the server of `docker-compose.test.yml`, apart from the development
database.
"""

import fcntl
import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy.engine import URL

COMPOSE_FILE = (
    Path(__file__).resolve().parent.parent / "docker-compose.test.yml"
)
LOCK_FILE = Path(tempfile.gettempdir()) / "oh-queue-check-server.lock"

SERVER = URL.create(
    "postgresql+asyncpg",
    username="ohqueue",
    password="ohqueue",  # noqa: S106
    host="localhost",
    port=5433,
    database="ohqueue",
)


def start() -> URL:
    """Start the server, unless it is already up.

    It returns when the server accepts connections.

    Returns:
        The URL of the server's own database. Make other databases from it.

    Raises:
        FileNotFoundError: When Docker is not installed.
        subprocess.CalledProcessError: When the server does not start.
    """
    docker = shutil.which("docker")
    if docker is None:
        msg = "Install Docker. The tests start their Postgres server with it."
        raise FileNotFoundError(msg)
    # The checks run in parallel. When two of them start a server that is not
    # there yet, both make its container, and the second fails on the name.
    with LOCK_FILE.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        subprocess.run(  # noqa: S603
            [
                docker,
                "compose",
                "--file",
                str(COMPOSE_FILE),
                "up",
                "--detach",
                "--wait",
                "--quiet-pull",
            ],
            check=True,
        )
    return SERVER
