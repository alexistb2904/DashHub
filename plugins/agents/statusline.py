import base64
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path


def language():
    try:
        chosen = json.loads((Path(__file__).resolve().parents[1] / "settings.json").read_text("utf-8")).get("language", "en")
    except (OSError, ValueError, AttributeError):
        chosen = "en"
    return chosen if chosen != "auto" else (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "")[:2]


def chained(raw):
    try:
        original = json.loads(base64.urlsafe_b64decode(sys.argv[2]))["command"]
    except (IndexError, ValueError, KeyError, TypeError):
        return False
    bash = shutil.which("bash") if sys.platform == "win32" else None
    run = [bash, "-c", original] if bash else original
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        done = subprocess.run(run, input=raw.encode("utf-8"), capture_output=True, shell=not bash, timeout=10, creationflags=flags)
    except (OSError, subprocess.SubprocessError):
        return False
    sys.stdout.write(done.stdout.decode("utf-8", "replace"))
    return True


raw = sys.stdin.read()
port = sys.argv[1] if len(sys.argv) > 1 else "47615"
body = raw
if os.environ.get("CLAUDE_CONFIG_DIR"):
    try:
        body = json.dumps({**json.loads(raw), "config_dir": os.environ["CLAUDE_CONFIG_DIR"][:1024]})
    except (ValueError, TypeError):
        pass
try:
    request = urllib.request.Request(f"http://127.0.0.1:{port}/p/agents/statusline", body.encode("utf-8"), {"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=1)
except Exception:
    pass

if not chained(raw):
    try:
        data = json.loads(raw)
        parts = [(data.get("model") or {}).get("display_name", "")]
        limits = data.get("rate_limits") or {}
        week = "7 j" if language() == "fr" else "7 d"
        for key, label in (("five_hour", "5 h"), ("seven_day", week)):
            if key in limits:
                parts.append(f"{label}: {round(limits[key]['used_percentage'])} %")
        print("  ".join(p for p in parts if p))
    except Exception:
        pass
