"""Runs the server and the web app from the source, for start.ps1 and start.sh."""
import contextlib
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB_PORT = 5173


def sources():
    found = {}
    for folder in (ROOT / "apps" / "server" / "dashhub", ROOT / "plugins"):
        for file in folder.rglob("*"):
            if file.suffix in (".py", ".json") and not file.name.startswith("test_"):
                with contextlib.suppress(OSError):
                    found[file] = file.stat().st_mtime_ns
    return found


def taken(port):
    try:
        socket.create_connection(("localhost", port), 0.5).close()
        return True
    except OSError:
        return False


def start():
    return subprocess.Popen([sys.executable, "-m", "dashhub"], cwd=ROOT / "apps" / "server")


def stop(process):
    # On Windows, Ctrl+C can only be sent to the whole console, this script included.
    process.terminate() if os.name == "nt" else process.send_signal(signal.SIGINT)
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main():
    if taken(WEB_PORT):
        sys.exit(f"Error: port {WEB_PORT} is already in use. Close the other start script or Vite, then try again.")
    web = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--port", str(WEB_PORT), "--strictPort"], cwd=ROOT / "apps" / "ui")
    server, seen, changed, stopped = start(), sources(), False, False
    try:
        while web.poll() is None:
            time.sleep(1)
            now = sources()
            if now != seen:
                seen, changed = now, True
            elif changed:
                changed = stopped = False
                print("==> The server's code changed, restarting it", flush=True)
                stop(server)
                server = start()
            elif server.poll() is not None and not stopped:
                stopped = True
                print("==> The server stopped. It starts again when its code changes.", flush=True)
        sys.exit("Error: the web app stopped.")
    except KeyboardInterrupt:
        # The console already sent Ctrl+C to both.
        with contextlib.suppress(subprocess.TimeoutExpired, KeyboardInterrupt):
            server.wait(10)
    finally:
        for process in (server, web):
            if process.poll() is None:
                stop(process)


if __name__ == "__main__":
    main()
