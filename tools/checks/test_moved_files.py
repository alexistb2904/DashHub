"""The files kept in packaging/ for the addresses already published are the same as the ones in deploy/."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

for name in ("compose.yaml", "compose.bridge.yaml"):
    assert (ROOT / "packaging/docker" / name).read_bytes() == (ROOT / "deploy/docker" / name).read_bytes(), f"packaging/docker/{name} differs from deploy/docker/{name}: copy it again"
assert (ROOT / "tools/local-install/install-linux.sh").is_file() and (os.name == "nt" or os.access(ROOT / "packaging/install-linux.sh", os.X_OK))
print("moved files: all assertions passed")
