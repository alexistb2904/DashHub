"""Record what the server spends its processor time on, as a flame graph to open in a browser.

    python tools/flamegraph.py               # the server that runs from source, for 30 seconds
    python tools/flamegraph.py 60            # for 60 seconds
    python tools/flamegraph.py --start 15    # starts the server first, to see its startup, then stops it

Needs py-spy (python -m pip install py-spy). The files go in tools/flamegraphs/, which Git ignores.
"""
import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tools" / "flamegraphs"


# The other things `python -m dashhub` runs, see its __main__.py.
NOT_SERVERS = {"--vision-worker", "--bluetooth-worker", "--script", "admin"}


def running():
    found = []
    for process in psutil.process_iter(["cmdline", "name", "ppid"]):
        command = process.info["cmdline"] or []
        if ("-m", "dashhub") in zip(command, command[1:]) and not NOT_SERVERS & set(command) and not process.info["name"].startswith("py-spy"):
            found.append(process)
    # On Windows, the python.exe of a virtual environment starts the real Python with the same arguments.
    parents = {process.info["ppid"] for process in found}
    return [process for process in found if process.pid not in parents]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("seconds", nargs="?", type=int, default=30)
    parser.add_argument("--start", action="store_true", help="start the server and record from its first line")
    args = parser.parse_args()

    spy = shutil.which("py-spy", path=os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")]))
    if not spy:
        sys.exit("Error: py-spy is missing. Install it with: python -m pip install py-spy")
    found = running()
    if args.start and found:
        sys.exit("Error: the server is already running. Stop it first, or record it without --start.")
    if not args.start and len(found) != 1:
        sys.exit(f"Error: {len(found)} servers run from source, one is needed. Start it with ./start.sh, or use --start.")

    OUT.mkdir(exist_ok=True)
    file = OUT / time.strftime("%Y-%m-%d-%H%M%S.svg")
    record = [spy, "record", "--threads", "--subprocesses", "--output", str(file)]
    if args.start:
        process = subprocess.Popen([*record, "--", sys.executable, "-m", "dashhub"], cwd=ROOT / "apps" / "server")
        try:
            process.wait(args.seconds)
        except subprocess.TimeoutExpired:
            # py-spy kills the server it started. Stopped from here, the server closes properly and py-spy then writes its file.
            for server in running():
                if process.pid not in [parent.pid for parent in server.parents()]:
                    continue
                server.terminate() if os.name == "nt" else server.send_signal(signal.SIGINT)
            process.wait()
    else:
        process = subprocess.run([*record, "--duration", str(args.seconds), "--pid", str(found[0].pid)])
    if not file.exists():
        sys.exit(process.returncode or "Error: py-spy wrote no file.")
    print(f"Open {file} in a browser. Click a block to zoom in, Ctrl+F to search.")


if __name__ == "__main__":
    main()
