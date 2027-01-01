"""Run every existing server and built-in extension test in isolated processes, or only the scripts named."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
SECONDS = 180
BROWSER_SECONDS = 900
SERVER = ROOT / "apps" / "server"
UI = ROOT / "apps" / "ui"
tests = [ROOT / name for name in sys.argv[1:]] or sorted((SERVER / "tests").glob("*/test_*.py")) + sorted((ROOT / "plugins").glob("*/test_*.py"))
assert tests, "No test found"
# A browser suite keeps several cores busy: more than two at once miss their delays on a CI runner.
WORKERS = min(2 if any(UI in t.parents for t in tests) else 4, os.cpu_count() or 1)


def run(test):
    limit = BROWSER_SECONDS if UI in test.parents else SECONDS
    start = time.time()
    with tempfile.TemporaryDirectory(prefix="dashhub-ci-", ignore_cleanup_errors=True) as folder, tempfile.TemporaryFile() as output:
        data, temp = Path(folder, "data"), Path(folder, "tmp")
        data.mkdir()
        temp.mkdir()
        # Not TMPDIR: the one of macOS is already long, and a socket path has a limit of 104 characters.
        env = {**os.environ, "DASHHUB_DATA": str(data), "TEMP": str(temp), "TMP": str(temp), "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONFAULTHANDLER": "1"}
        # The tests of the capture choose their own session: a developer's Wayland desktop must not decide for them.
        for name in ("WAYLAND_DISPLAY", "XDG_SESSION_TYPE"):
            env.pop(name, None)
        proc = subprocess.Popen([sys.executable, str(test)], cwd=test.parent, env=env, stdout=output, stderr=subprocess.STDOUT)
        try:
            code = proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            code = None
            # SIGABRT makes faulthandler print where every thread is stuck before the process ends.
            if os.name != "nt":
                proc.send_signal(signal.SIGABRT)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=10)
            proc.kill()
            proc.wait()
        output.seek(0)
        text = output.read().decode("utf-8", "replace")
    return test, code, text, time.time() - start


def show(test, code, text, seconds):
    print(f"::group::{test.relative_to(ROOT)} ({seconds:.0f} s)\n{text.rstrip()}\n::endgroup::", flush=True)
    return code


sys.stdout.reconfigure(encoding="utf-8", errors="replace")
again, failed = [], []
with ThreadPoolExecutor(WORKERS) as pool:
    for result in pool.map(run, tests):
        if show(*result) != 0:
            again.append(result[0])
# A busy runner can stall a script for minutes or miss a short delay: it gets one more try, alone. A real bug fails twice.
for test in again:
    label = str(test.relative_to(ROOT))
    print(f"::warning::{label} failed, trying it once more", flush=True)
    code = show(*run(test))
    if code != 0:
        failed.append((label, "timeout" if code is None else str(code)))

print(f"Ran {len(tests)} scripts on {sys.platform}; {len(failed)} failed.")
for label, status in failed:
    print(f"::error::{label}: {status}")
raise SystemExit(bool(failed))
