"""Builds the bundled server and drops it into the desktop app.

python packaging/build.py             compile web/ (pnpm build), puis le serveur (PyInstaller)
python packaging/build.py --skip-web  reuses web/dist as it is

Output: desktop/src-tauri/resources/server/dashhub-server(.exe), ready for cargo tauri build.
Requires: python -m pip install -r server/requirements.txt pyinstaller, pnpm for web/ and cargo for the license list.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "packaging" / "build"
TARGET = ROOT / "desktop" / "src-tauri" / "resources" / "server"


def run(cmd, cwd, **env):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True, env={**os.environ, **env})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-web", action="store_true", help="do not rebuild web/")
    args = parser.parse_args()

    if not args.skip_web:
        pnpm = shutil.which("pnpm")
        if not pnpm:
            sys.exit("pnpm not found: install it, or build web/ yourself and pass --skip-web.")
        if not (ROOT / "web" / "node_modules").exists():
            run([pnpm, "install", "--frozen-lockfile"], ROOT / "web")
        run([pnpm, "build"], ROOT / "web")

    # Without the column of each instruction, which only draws the ^^^^ of a traceback, the server keeps 0.9 MB less in memory.
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", BUILD / "dist", "--workpath", BUILD / "work",
         ROOT / "packaging" / "dashhub-server.spec"], ROOT, PYTHONNODEBUGRANGES="1")

    shutil.rmtree(TARGET, ignore_errors=True)
    shutil.copytree(BUILD / "dist" / "dashhub-server", TARGET, symlinks=True)
    run([sys.executable, ROOT / "packaging" / "licenses.py", TARGET / "licenses"], ROOT)
    exe = TARGET / ("dashhub-server.exe" if sys.platform == "win32" else "dashhub-server")
    assert exe.exists(), f"{exe} is missing after the build"
    size = sum(f.stat().st_size for f in TARGET.rglob("*") if f.is_file())
    print(f"Server ready: {exe} ({size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
