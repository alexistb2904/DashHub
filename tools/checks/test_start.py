"""The first ./start.sh after the move of the folders: it shows the migration, asks, and does it only with a yes."""
import os
import pty
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TMP = Path(tempfile.mkdtemp(prefix="dashhub-start-")).resolve()
OLD, NEW = "market/.env", "apps/website/.env"
# Makes no environment and starts no server. The unit does not exist, so the service of this computer is never read.
PYTHON = f"""#!/bin/sh
case "$*" in
  "-m venv "*) mkdir -p "$3/bin"; cp "$0" "$3/bin/python" ;;
  tools/migrate.py*) exec "{sys.executable}" "$@" --unit "{TMP}/none.service" ;;
  *dev.py) echo STARTED ;;
esac
"""


def write(path, text="", mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    path.chmod(mode)


def checkout(name):
    root = TMP / name
    for file in ("start.sh", "tools/migrate.py"):
        (root / file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / file, root / file)
    for file in ("apps/server/dashhub/__init__.py", "apps/server/requirements.txt", "apps/ui/pnpm-lock.yaml", "apps/ui/node_modules/x", "server/.venv/x", OLD):
        write(root / file)
    return root


def start(root, answer=None):
    env = {**os.environ, "PATH": f"{TMP / 'bin'}:{os.environ['PATH']}"}
    if answer is None:
        done = subprocess.run(["sh", str(root / "start.sh")], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    else:
        keyboard, terminal = pty.openpty()
        os.write(keyboard, answer.encode())
        done = subprocess.run(["sh", str(root / "start.sh")], env=env, stdin=terminal, capture_output=True, text=True, timeout=60)
        os.close(keyboard)
        os.close(terminal)
    assert done.returncode == 0 and "STARTED" in done.stdout, done.stdout + done.stderr
    return done.stdout


try:
    write(TMP / "bin/pnpm", "#!/bin/sh\n", 0o755)
    write(TMP / "bin/python3.11", PYTHON, 0o755)

    root = checkout("yes")
    out = start(root, "\n")
    assert f"{OLD} would move to {NEW}" in out and f"{OLD} moved to {NEW}" in out, out
    assert (root / NEW).exists() and not (root / OLD).exists()
    assert (root / "server/.venv/x").exists() and "--apply --clean" in out, out
    assert "0.5.6" not in start(root, "\n"), "asked again"

    root = checkout("no")
    out = start(root, "n\n")
    assert "would move" in out and "Not done" in out and (root / OLD).exists() and not (root / NEW).exists(), out

    root = checkout("no-terminal")
    out = start(root)
    assert "tools/migrate.py --apply" in out and "would move" not in out and (root / OLD).exists(), out

    root = checkout("new")
    shutil.rmtree(root / "server")
    assert "migrate.py" not in start(root, "\n")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print("test_start: ok")
