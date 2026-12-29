"""The files kept in packaging/ for the addresses already published are the same as the ones in deploy/, the install scripts name folders that exist, and a service set to the old server/ folder still starts."""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

for name in ("docker/compose.yaml", "docker/compose.bridge.yaml", "linux/70-dashhub.rules"):
    assert (ROOT / "packaging" / name).read_bytes() == (ROOT / "deploy" / name).read_bytes(), f"packaging/{name} differs from deploy/{name}: copy it again"
assert (ROOT / "tools/local-install/install-linux.sh").is_file() and (os.name == "nt" or os.access(ROOT / "packaging/install-linux.sh", os.X_OK))
for script in sorted((ROOT / "tools/local-install").iterdir()):
    paths = re.findall(r"""\$repo[/"' ]+((?:apps|deploy|docs|tools|desktop|server|web)[\\/][\w.\\/-]+)""", script.read_text("utf-8"))
    assert paths, f"{script.name}: no path found, look at the pattern"
    for path in paths:
        # A build writes under target, resources and .venv: only the folder before them is in the repository
        kept = re.split(r"[\\/](?:target|resources|\.venv|out)(?:[\\/]|$)", path)[0].replace("\\", "/")
        assert (ROOT / kept).exists(), f"{script.name}: {kept} does not exist"
relay = subprocess.run([sys.executable, "-m", "dashhub", "--server", "admin"], cwd=ROOT / "server", capture_output=True, text=True, encoding="utf-8")
assert "tools" in relay.stderr and "migrate.py" in relay.stderr, relay.stderr
if os.name == "posix":
    assert "Usage: python -m dashhub --server admin" in relay.stdout, relay
print("moved files: all assertions passed")
