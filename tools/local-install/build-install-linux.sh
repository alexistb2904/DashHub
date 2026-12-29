#!/bin/sh
# Builds DashHub from the current repository (web, bundled server, app), then installs it with
# install-linux.sh, passing its options along (--udev). To install the last build without rebuilding,
# run install-linux.sh alone. Needs the tools listed in docs/development/building-desktop.md.
set -eu

repo=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
python=${PYTHON:-python3}
[ -x "$repo/apps/server/.venv/bin/python" ] && python="$repo/apps/server/.venv/bin/python"

echo "Building the web pages and the server"
(cd "$repo" && "$python" tools/bundle/build.py)

echo "Building the app"
cd "$repo/apps/desktop/src-tauri"
if cargo tauri --version >/dev/null 2>&1; then
    cargo tauri build --no-bundle
else
    # Without the Tauri CLI installed, pnpm fetches it for this run.
    pnpm dlx @tauri-apps/cli@2 build --no-bundle
fi

exec sh "$repo/tools/local-install/install-linux.sh" "$@"
