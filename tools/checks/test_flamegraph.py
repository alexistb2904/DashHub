"""tools/flamegraph.py finds the server that runs from source, and nothing else that runs `python -m dashhub`."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flamegraph import running  # noqa: E402

LAUNCHER = "import subprocess, sys; subprocess.run([sys.executable, '-c', 'print(1, flush=True); input()', *sys.argv[1:]])"


def fake(*args, code="print(1, flush=True); input()"):
    process = subprocess.Popen([sys.executable, "-c", code, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    process.stdout.readline()
    return process


server = fake("-m", "dashhub", "--managed")
worker = fake("-m", "dashhub", "--vision-worker")
other = fake("-m", "dashhub_other")
launcher = fake("-m", "dashhub", code=LAUNCHER)
try:
    found = running()
    pids = {process.pid for process in found}
    assert server.pid in pids
    assert not {worker.pid, other.pid} & pids
    assert launcher.pid not in pids and launcher.pid in {process.ppid() for process in found}, "the child of a Windows launcher is the server"
finally:
    for process in (server, worker, other, launcher):
        process.communicate(b"\n")
print("ok")
