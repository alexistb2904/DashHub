#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"

step() { printf '\033[36m==> %s\033[0m\n' "$1"; }
fail() { printf '\033[31mError: %s\033[0m\n' "$1"; exit 1; }
hash_of() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

command -v pnpm >/dev/null || fail "pnpm is missing. Install Node.js, then run: corepack enable"

venv=server/.venv
py=$venv/bin/python
if [ -x "$py" ] && ! "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  step "The Python environment is broken or too old, rebuilding it"
  rm -rf "$venv"
fi
if [ ! -x "$py" ]; then
  base=$(command -v python3.11 || command -v python3 || command -v python) || fail "Python 3.11 is missing"
  step "Creating the Python environment in $venv"
  "$base" -m venv "$venv" || fail "could not create the Python environment (on Debian or Ubuntu: apt install python3-venv)"
fi

stamp=$venv/.requirements
want=$(hash_of server/requirements.txt)
if [ "$(cat "$stamp" 2>/dev/null)" != "$want" ]; then
  step "Installing the server requirements"
  "$py" -m pip install --disable-pip-version-check -q -r server/requirements.txt || fail "pip install failed"
  echo "$want" > "$stamp"
fi

stamp=web/node_modules/.lock
want=$(hash_of web/pnpm-lock.yaml)
if [ "$(cat "$stamp" 2>/dev/null)" != "$want" ]; then
  step "Installing the web dependencies"
  pnpm --dir web install --frozen-lockfile || fail "pnpm install failed"
  echo "$want" > "$stamp"
fi

step "Starting the web app (live reload) and the server. Ctrl+C stops both."
echo "    Hub:    http://localhost:5173/"
echo "    Editor: http://localhost:5173/edit.html"
trap 'trap - EXIT; kill 0' EXIT INT TERM
pnpm --dir web dev &
cd server && .venv/bin/python -m dashhub
