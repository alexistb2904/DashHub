"""Run every existing server and built-in extension test in isolated processes, or only the scripts named."""
import contextlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SECONDS = 180
BROWSER_SECONDS = 900
tests = [ROOT / name for name in sys.argv[1:]] or sorted((ROOT / "server").glob("test_*.py")) + sorted((ROOT / "plugins").glob("*/test_*.py"))


def run(test):
    limit = BROWSER_SECONDS if test.parent.name == "web" else SECONDS
    with tempfile.TemporaryDirectory(prefix="dashhub-ci-") as data:
        env = {**os.environ, "DASHHUB_DATA": data, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONFAULTHANDLER": "1"}
        # The tests of the capture choose their own session: a developer's Wayland desktop must not decide for them.
        for name in ("WAYLAND_DISPLAY", "XDG_SESSION_TYPE"):
            env.pop(name, None)
        proc = subprocess.Popen([sys.executable, str(test)], cwd=test.parent, env=env)
        try:
            return proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            # SIGABRT makes faulthandler print where every thread is stuck before the process ends.
            if os.name != "nt":
                proc.send_signal(signal.SIGABRT)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=10)
            proc.kill()
            proc.wait()
            return None


failed = []
for test in tests:
    label = str(test.relative_to(ROOT))
    print(f"::group::{label}", flush=True)
    code = run(test)
    # A busy runner can stall a script for minutes or miss a short delay: it gets one more try. A real bug fails twice.
    if code != 0:
        print(f"::warning::{label} {'hung' if code is None else f'failed ({code})'}, trying it once more", flush=True)
        code = run(test)
    if code is None:
        failed.append((label, "timeout"))
    elif code:
        failed.append((label, str(code)))
    print("::endgroup::", flush=True)

print(f"Ran {len(tests)} scripts on {sys.platform}; {len(failed)} failed.")
for label, status in failed:
    print(f"::error::{label}: {status}")
raise SystemExit(bool(failed))
