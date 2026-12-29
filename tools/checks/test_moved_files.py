"""The files kept in packaging/ for the addresses already published are the same as the ones in deploy/, and the install scripts name folders that exist."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

for name in ("compose.yaml", "compose.bridge.yaml"):
    assert (ROOT / "packaging/docker" / name).read_bytes() == (ROOT / "deploy/docker" / name).read_bytes(), f"packaging/docker/{name} differs from deploy/docker/{name}: copy it again"
assert (ROOT / "tools/local-install/install-linux.sh").is_file() and (os.name == "nt" or os.access(ROOT / "packaging/install-linux.sh", os.X_OK))
for script in sorted((ROOT / "tools/local-install").iterdir()):
    paths = re.findall(r"""\$repo[/"' ]+((?:apps|deploy|docs|tools|desktop|server|web)[\\/][\w.\\/-]+)""", script.read_text("utf-8"))
    assert paths, f"{script.name}: no path found, look at the pattern"
    for path in paths:
        # A build writes under target, resources and .venv: only the folder before them is in the repository
        kept = re.split(r"[\\/](?:target|resources|\.venv|out)(?:[\\/]|$)", path)[0].replace("\\", "/")
        assert (ROOT / kept).exists(), f"{script.name}: {kept} does not exist"
print("moved files: all assertions passed")
