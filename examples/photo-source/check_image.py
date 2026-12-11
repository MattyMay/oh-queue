"""Check that oh-queue fetches a photo with this source, in its own image.

Lays out an oh-queue checkout and a copy of this repo side by side, as a
deployment does, with placeholder settings and one photo. Builds oh-queue's
production backend with this repo's compose file. Then it runs oh-queue's app
in that image, and fetches the photo through the app's photo source. It also
checks that this repo's development compose file merges with oh-queue's.

It fails, and prints what went wrong, when a step fails or the photo that comes
back is not the one in the photo directory.

Usage: python check_image.py <oh-queue checkout>
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "school-photos"
USERNAME = "jdoe"
PHOTO = b"\x89PNG\r\n\x1a\n the photo of the check"

# The settings that oh-queue's production compose file requires. Nothing in
# the check connects to the services that they name.
OH_QUEUE_SETTINGS = {
    "POSTGRES_USER": "check",
    "POSTGRES_PASSWORD": "check",
    "POSTGRES_DB": "check",
    "PUBLIC_URL": "https://check.invalid",
    "OIDC_DISCOVERY_URL": "https://check.invalid/.well-known/openid-configuration",
    "OIDC_CLIENT_ID": "check",
    "OIDC_CLIENT_SECRET": "check",
    "ALLOWED_EMAIL_DOMAIN": "",
    "SECRET_KEY": "check",
    "APP_VERSION": "check",
    "TLS_CERT_FILE": "check.pem",
    "TLS_KEY_FILE": "check.key",
    "TLS_DIR": "/nonexistent",
}

# Runs in the backend container: fetch the photo of USERNAME through the
# source that oh-queue's app loaded. Print its type and size, or the source
# that had no photo.
FETCH = f"""
import asyncio
from app.core.photos import SignIn
from app.main import app
sign_in = SignIn(claims={{"preferred_username": "{USERNAME}"}}, access_token="")
source = app.state.photo_source
photo = asyncio.run(source.fetch(sign_in))
if photo is None:
    print("no photo from", type(source).__name__)
else:
    print(photo.content_type, len(photo.data))
"""


def main() -> None:
    """Run the check against the oh-queue checkout named on the command line."""
    oh_queue = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as workspace:
        root = Path(workspace)
        root.chmod(0o755)
        settings = lay_out(root, oh_queue)
        base, source = root / "oh-queue", root / NAME
        dev = (base / "docker-compose.yml", source / "docker-compose.yml")
        prod = (
            base / "docker-compose.prod.yml",
            source / "docker-compose.prod.yml",
        )
        try:
            compose(settings, dev, "config", "--quiet")
            compose(settings, prod, "build", "backend")
            fetched = compose(
                settings,
                prod,
                "run",
                "--rm",
                "--no-deps",
                "backend",
                "python",
                "-c",
                FETCH,
            )
        finally:
            compose(settings, prod, "down", "--remove-orphans")
    expected = f"image/png {len(PHOTO)}"
    if fetched.strip().splitlines()[-1:] != [expected]:
        sys.exit(
            f"Expected the photo {expected!r}, but the app gave:\n{fetched}"
        )


def lay_out(root: Path, oh_queue: Path) -> Path:
    """Lay out the checkouts, the settings, and a photo for the check.

    Args:
        root: An empty directory to lay them out in.
        oh_queue: The oh-queue checkout.

    Returns:
        The file of settings for oh-queue's compose files.
    """
    (root / "oh-queue").symlink_to(oh_queue)
    source = root / NAME
    shutil.copytree(
        HERE,
        source,
        ignore=shutil.ignore_patterns(
            ".venv", ".env", "photos", "__pycache__", ".*_cache"
        ),
    )
    shutil.copy(HERE / ".env.example", source / ".env")
    photos = source / "photos"
    photos.mkdir(mode=0o755)
    (photos / f"{USERNAME}.png").write_bytes(PHOTO)
    settings = root / "oh-queue.env"
    settings.write_text(
        "".join(f"{key}={value}\n" for key, value in OH_QUEUE_SETTINGS.items())
    )
    return settings


def compose(settings: Path, files: tuple[Path, ...], *args: str) -> str:
    """Run `docker compose` with compose files.

    The project directory is the directory of the first file. Compose resolves
    the paths in every file from there.

    Args:
        settings: The file of settings for the compose files.
        files: The compose files, merged in order.
        *args: The command and its arguments.

    Returns:
        What the command printed.

    Raises:
        ComposeError: The command failed.
    """
    command = [
        "docker",
        "compose",
        "--project-name",
        f"{NAME}-check",
        "--env-file",
        str(settings),
        *(arg for file in files for arg in ("-f", str(file))),
        *args,
    ]
    result = subprocess.run(
        command, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        msg = f"{' '.join(args)} failed:\n{result.stderr}"
        raise ComposeError(msg)
    return result.stdout


class ComposeError(Exception):
    """A `docker compose` command failed.

    It is an exception, not an exit, so that a failure in the cleanup chains
    to the failure that came before it, and both show.
    """


if __name__ == "__main__":
    main()
