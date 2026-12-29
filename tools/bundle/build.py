"""Builds the bundled server and drops it into the desktop app.

python tools/bundle/build.py             compile apps/ui/ (pnpm build), puis le serveur (PyInstaller)
python tools/bundle/build.py --skip-web  reuses apps/ui/dist as it is

Output: apps/desktop/src-tauri/resources/server/dashhub-server(.exe), ready for cargo tauri build.
Requires: python -m pip install -r apps/server/requirements.txt pyinstaller, pnpm for apps/ui/ and cargo for the license list.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "tools" / "bundle" / "out"
TARGET = ROOT / "apps" / "desktop" / "src-tauri" / "resources" / "server"


def run(cmd, cwd, **env):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True, env={**os.environ, **env})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-web", action="store_true", help="do not rebuild apps/ui/")
    args = parser.parse_args()

    if not args.skip_web:
        pnpm = shutil.which("pnpm")
        if not pnpm:
            sys.exit("pnpm not found: install it, or build apps/ui/ yourself and pass --skip-web.")
        if not (ROOT / "apps" / "ui" / "node_modules").exists():
            run([pnpm, "install", "--frozen-lockfile"], ROOT / "apps" / "ui")
        run([pnpm, "build"], ROOT / "apps" / "ui")

    # Without the column of each instruction, which only draws the ^^^^ of a traceback, the server keeps 0.9 MB less in memory.
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", BUILD / "dist", "--workpath", BUILD / "work",
         ROOT / "tools" / "bundle" / "dashhub-server.spec"], ROOT, PYTHONNODEBUGRANGES="1")

    shutil.rmtree(TARGET, ignore_errors=True)
    shutil.copytree(BUILD / "dist" / "dashhub-server", TARGET, symlinks=True)
    run([sys.executable, ROOT / "tools" / "bundle" / "licenses.py", TARGET / "licenses"], ROOT)
    exe = TARGET / ("dashhub-server.exe" if sys.platform == "win32" else "dashhub-server")
    assert exe.exists(), f"{exe} is missing after the build"
    size = sum(f.stat().st_size for f in TARGET.rglob("*") if f.is_file())
    print(f"Server ready: {exe} ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
