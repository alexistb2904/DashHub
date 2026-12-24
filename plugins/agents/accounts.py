"""Account usage read with the agents' own sign-in tokens. Off by default: these endpoints are undocumented.
Tokens are never refreshed here (a refresh would sign the agent out), an expired token only skips the reading."""

import base64
import getpass
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from functools import lru_cache
from pathlib import Path


class Stale(Exception):
    pass


class Later(Exception):
    def __init__(self, seconds):
        super().__init__(seconds)
        self.seconds = seconds


def _epoch(value):
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


# Loading the system's certificates takes about 50 ms of CPU, so every quota request shares one context.
@lru_cache(maxsize=1)
def tls():
    return ssl.create_default_context()


def _call(url, headers, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, {**headers, **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(request, timeout=15, context=tls()) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise Stale() from error
        if error.code == 429:
            raise Later(max(900, int(error.headers.get("Retry-After") or 0))) from error
        raise OSError(f"HTTP {error.code}") from error


def _window(w):
    if not isinstance(w, dict) or not isinstance(w.get("utilization"), (int, float)):
        return None
    return {"pct": round(w["utilization"]), "resets_at": _epoch(w.get("resets_at"))}


KEYCHAIN = "Claude Code-credentials"
_keychain = {}


def keychain_service(folder, custom):
    if not custom:
        return KEYCHAIN
    return f"{KEYCHAIN}-{hashlib.sha256(str(Path(folder).expanduser().resolve()).encode()).hexdigest()[:8]}"


def keychain_read(service, run=subprocess.run):
    """Claude Code's sign-in from the macOS keychain, read with /usr/bin/security, which Claude Code itself allowed on the item.
    The value stays in memory until it expires and is never written anywhere."""
    kept = _keychain.get(service)
    if kept and kept[0] > time.time():
        return kept[1]
    try:
        done = run(["/usr/bin/security", "find-generic-password", "-s", service, "-a", getpass.getuser(), "-w"],
                   capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode:
        return None
    try:
        oauth = json.loads(done.stdout.decode("utf-8", "replace")).get("claudeAiOauth") or {}
    except (ValueError, AttributeError):
        return None
    expires = (oauth.get("expiresAt") or 0) / 1000
    if oauth.get("accessToken") and expires > time.time():
        for old in [k for k, v in _keychain.items() if v[0] <= time.time()]:
            del _keychain[old]
        _keychain[service] = (expires, oauth)
    return oauth


def claude_oauth(folder=None, keychain=False):
    custom = folder is not None or bool(os.environ.get("CLAUDE_CONFIG_DIR"))
    folder = Path(folder or os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    try:
        return json.loads((folder / ".credentials.json").read_text("utf-8")).get("claudeAiOauth") or {}
    except FileNotFoundError:
        if not (keychain and sys.platform == "darwin"):
            raise
    oauth = keychain_read(keychain_service(folder, custom))
    if oauth is None:
        raise Stale()
    return oauth


def claude(version="", folder=None, keychain=False):
    oauth = claude_oauth(folder, keychain)
    token = oauth.get("accessToken")
    if not token or (oauth.get("expiresAt") or 0) / 1000 < time.time():
        raise Stale()
    found = _call("https://api.anthropic.com/api/oauth/usage?cedar_ember=1&skip_spend=1", {
        "Authorization": f"Bearer {token}", "anthropic-beta": "oauth-2025-04-20",
        "User-Agent": f"claude-cli/{version or '2.1.0'} (external, cli)",
    })
    usage = {key: w for key in ("five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet") if (w := _window(found.get(key)))}
    for limit in found.get("limits") or []:
        scope = limit.get("scope") if isinstance(limit, dict) and limit.get("kind") == "weekly_scoped" else None
        model = ((scope or {}).get("model") or {}).get("display_name")
        pct = limit.get("percent_precise", limit.get("percent")) if scope else None
        if isinstance(model, str) and isinstance(pct, (int, float)):
            usage["seven_day_" + re.sub(r"\W+", "_", model.lower()).strip("_")] = {
                "pct": round(pct), "resets_at": _epoch(limit.get("resets_at")), "label": model[:40]}
    banked = found.get("cedar_ember") if isinstance(found.get("cedar_ember"), dict) else {}
    usage["resets"] = [{"id": str(g.get("id"))[:80], "title": str(g.get("label") or "")[:120], "expires": _epoch(g.get("ends_at")) or None,
                        "left": int(g.get("resets_left") or 1)}
                       for g in banked.get("grants") or [] if isinstance(g, dict) and g.get("usable_now") and not g.get("paused")]
    extra = found.get("extra_usage") or {}
    if extra.get("is_enabled") and isinstance(extra.get("utilization"), (int, float)):
        now = datetime.now()
        month = datetime(now.year + now.month // 12, now.month % 12 + 1, 1)
        usage["spend_limit"] = {"pct": round(extra["utilization"]), "resets_at": int(month.timestamp())}
    return usage


def _jwt_expiry(token):
    try:
        part = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("exp") or 0
    except (IndexError, ValueError):
        return 0


def codex(_version="", folder=None, keychain=False):
    folder = Path(folder or os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    tokens = json.loads((folder / "auth.json").read_text("utf-8")).get("tokens") or {}
    token = tokens.get("access_token")
    if not token or _jwt_expiry(token) < time.time():
        raise Stale()
    found = _call("https://chatgpt.com/backend-api/wham/usage", {
        "Authorization": f"Bearer {token}", "ChatGPT-Account-Id": str(tokens.get("account_id") or ""),
        "User-Agent": "codex_cli_rs",
    })
    limits = found.get("rate_limit") or {}
    result = {"plan_type": found.get("plan_type"), "credits": found.get("credits") or {}}
    for slot, key in (("primary", "primary_window"), ("secondary", "secondary_window")):
        w = limits.get(key)
        if isinstance(w, dict) and "used_percent" in w:
            result[slot] = {"used_percent": w["used_percent"], "window_minutes": round((w.get("limit_window_seconds") or 0) / 60),
                            "resets_at": w.get("reset_at") or int(time.time() + (w.get("reset_after_seconds") or 0))}
    return result


GEMINI = "https://cloudcode-pa.googleapis.com/v1internal:"
_gemini_project = {}


def gemini(_version="", folder=None, keychain=False):
    folder = Path(os.environ.get("GEMINI_CLI_HOME") or Path.home()) / ".gemini"
    creds = json.loads((folder / "oauth_creds.json").read_text("utf-8"))
    token = creds.get("access_token")
    if not token or (creds.get("expiry_date") or 0) / 1000 < time.time():
        raise Stale()
    headers = {"Authorization": f"Bearer {token}"}
    project = _gemini_project.get(token)
    if not project:
        found = _call(GEMINI + "loadCodeAssist", headers, {"metadata": {}}).get("cloudaicompanionProject")
        project = found.get("id") if isinstance(found, dict) else found
        if not project:
            raise OSError("no Code Assist project")
        _gemini_project.clear()
        _gemini_project[token] = project
    usage = {}
    for bucket in _call(GEMINI + "retrieveUserQuota", headers, {"project": project}).get("buckets") or []:
        if isinstance(bucket, dict) and isinstance(bucket.get("remainingFraction"), (int, float)) and bucket.get("modelId"):
            usage[str(bucket["modelId"])[:60]] = {"pct": round((1 - bucket["remainingFraction"]) * 100),
                                                  "resets_at": _epoch(bucket.get("resetTime"))}
    return usage
