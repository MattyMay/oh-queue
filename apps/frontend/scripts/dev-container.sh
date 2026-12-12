#!/bin/sh
# Start the Vite dev server in the dev container.
#
# node_modules lives in a volume, which keeps the packages it was first
# filled with. Install again when package-lock.json no longer matches the
# lockfile those packages came from.
#
# Usage: LISTEN_HOST=<address> sh scripts/dev-container.sh
#
# LISTEN_HOST is the address the dev server listens on.
set -eu

STAMP=node_modules/.lockfile-sha256

lockfile_sum=$(sha256sum package-lock.json | cut -d ' ' -f 1)

if [ "$(cat "$STAMP" 2>/dev/null)" != "$lockfile_sum" ]; then
  echo "package-lock.json changed. Installing dependencies."
  npm ci
  echo "$lockfile_sum" > "$STAMP"
fi

exec npm run dev -- --host "$LISTEN_HOST" --port 5173
