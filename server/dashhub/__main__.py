"""DashHub lives in apps/server. This starts it from there for the services still set to the folder used up to DashHub Server 0.1.16."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

print(f"This service starts in {ROOT / 'server'}, the folder used before. It still works. To update it: sudo python3 {ROOT / 'tools/migrate.py'} --apply", file=sys.stderr, flush=True)
os.chdir(ROOT / "apps/server")
os.execv(sys.executable, sys.orig_argv)
