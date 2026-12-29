#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"

step() { printf '\033[36m==> %s\033[0m\n' "$1"; }
fail() { printf '\033[31mError: %s\033[0m\n' "$1"; exit 1; }
hash_of() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

command -v pnpm >/dev/null || fail "pnpm is missing. Install Node.js, then run: corepack enable"

venv=apps/server/.venv
py=$venv/bin/python
if [ -x "$py" ] && ! "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  step "The Python environment is broken or too old, rebuilding it"
  rm -rf "$venv"
fi
if [ ! -x "$py" ]; then
  base=$(command -v python3.11 || command -v python3 || command -v python) || fail "Python 3.11 is missing"
  if [ -d server/.venv ]; then
    if [ -t 0 ]; then
      step "This checkout comes from DashHub 0.5.6 or older. What moves to the new folders:"
      "$base" tools/migrate.py || fail "the migration cannot run, nothing was changed"
      printf 'Do it now? [Y/n] '
      read -r answer || answer=n
      case $answer in
        '' | [Yy] | [Yy][Ee][Ss])
          "$base" tools/migrate.py --apply || fail "the migration stopped, see above"
          # not now: the hooks of AI agents run from server/.venv until DashHub starts and updates them
          echo "Once DashHub has started, you can delete the old folders with: $base tools/migrate.py --apply --clean" ;;
        *) echo "Not done. To do it later: $base tools/migrate.py --apply" ;;
      esac
    else
      echo "This checkout comes from DashHub 0.5.6 or older. To move your files to the new folders: $base tools/migrate.py --apply"
    fi
  fi
  step "Creating the Python environment in $venv"
  "$base" -m venv "$venv" || fail "could not create the Python environment (on Debian or Ubuntu: apt install python3-venv)"
fi

stamp=$venv/.requirements
want=$(hash_of apps/server/requirements.txt)
if [ "$(cat "$stamp" 2>/dev/null)" != "$want" ]; then
  step "Installing the server requirements"
  "$py" -m pip install --disable-pip-version-check -q -r apps/server/requirements.txt || fail "pip install failed"
  echo "$want" > "$stamp"
fi

stamp=apps/ui/node_modules/.lock
want=$(hash_of apps/ui/pnpm-lock.yaml)
if [ "$(cat "$stamp" 2>/dev/null)" != "$want" ]; then
  step "Installing the web dependencies"
  pnpm --dir apps/ui install --frozen-lockfile || fail "pnpm install failed"
  echo "$want" > "$stamp"
fi

step "Starting the web app (live reload) and the server (restarts when its code changes). Ctrl+C stops both."
echo "    Hub:    http://localhost:5173/"
echo "    Editor: http://localhost:5173/edit.html"
exec "$py" apps/server/dev.py
