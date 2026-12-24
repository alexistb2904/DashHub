"""Read-only quotas of more agent accounts (Grok, Mistral Vibe, Z.ai, Ollama Cloud, Copilot, Kimi, MiniMax, OpenCode Go,
Cline, Kiro, Antigravity) and of CodexBar.

Each reader returns None when the account is not set up on this PC, else
{"name", "plan", "windows": {key: {"pct", "resets_at", "span"}}, ...}. Keys and tokens are read from the files and
variables the agents use themselves, sent only to their own service, never stored, logged or published, and never
refreshed: an expired sign-in waits until its agent renews it.
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .accounts import Later, Stale, tls

GROK = "https://cli-chat-proxy.grok.com/v1/billing?format=credits"
VIBE = "https://api.mistral.ai/v1/billing/"
ZAI = "https://api.z.ai/api/monitor/usage/quota/limit"
OLLAMA = "https://ollama.com/api/balance"
TOKEN_MARGIN = 60
DAY = 86400


class NotPlan(Exception):
    """The key works but has no plan with a quota (a plain API key): the provider stays hidden."""


def _epoch(value):
    if isinstance(value, (int, float)) and value > 0:
        return int(value / 1000) if value > 1e11 else int(value)
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return int((stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp())


def _number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and abs(value) != float("inf") else None


def _pct(value):
    return round(min(100.0, max(0.0, value)), 1)


def _get(url, headers, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, headers={"Accept": "application/json", "User-Agent": "DashHub", **headers})
    try:
        with urllib.request.urlopen(request, timeout=15, context=tls()) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code in (429, 503):
            try:
                wait = int(error.headers.get("Retry-After") or 300)
            except ValueError:
                wait = 300
            raise Later(min(3600, max(60, wait))) from error
        if error.code in (401, 403):
            raise Stale() from error
        if error.code in (402, 404):
            raise NotPlan() from error
        raise OSError(f"HTTP {error.code}") from error


def _env_key(name):
    key = os.environ.get(name, "").strip()
    return key or None


def _kind(span):
    """Weekly or monthly when the period is about that long; any other period is just credits."""
    if span and 6 * DAY <= span <= 8 * DAY:
        return "week"
    if span and 27 * DAY <= span <= 32 * DAY:
        return "month"
    return "credits"


def _window(pct, resets_at, span):
    return {"pct": _pct(pct), "resets_at": resets_at or 0, **({"span": int(span)} if span else {})}


def grok_auth(text, now):
    """The bearer Grok CLI saved: the SuperGrok entry, else the legacy one, the one that expires last. Stale when all expired."""
    try:
        found = json.loads(text)
    except ValueError:
        return None
    best, expired = {}, False
    for name, entry in found.items() if isinstance(found, dict) else ():
        where = 1 if name.startswith("https://auth.x.ai::") else 2 if name == "https://accounts.x.ai/sign-in" else 0
        token = entry.get("key") if where and isinstance(entry, dict) else None
        # A management key or a cookie header is another kind of access: never sent.
        if not isinstance(token, str) or not token or token.startswith("xai-") or "cookie:" in token.lower() or ";" in token:
            continue
        expires = _epoch(entry.get("expires_at") or entry.get("expiresAt"))
        if not expires:
            continue
        if expires - now < TOKEN_MARGIN:
            expired = True
            continue
        mode = str(entry.get("auth_mode") or entry.get("authMode") or "")
        plan = "SuperGrok" if mode.lower() == "oidc" else mode.strip() or "Grok"
        if where not in best or expires > best[where][0]:
            best[where] = (expires, token, plan)
    chosen = best.get(1) or best.get(2)
    if chosen:
        return {"token": chosen[1], "plan": chosen[2]}
    if expired:
        raise Stale()
    return None


def _grok_plan(raw):
    if not isinstance(raw, str) or not raw.strip():
        return None
    compact = re.sub(r"[^a-z]", "", raw.lower())
    return {"supergrokheavy": "SuperGrok Heavy", "heavy": "SuperGrok Heavy", "supergrok": "SuperGrok"}.get(compact, raw.strip())


def grok_parse(body, now):
    config = body.get("config") if isinstance(body, dict) else None
    if not isinstance(config, dict):
        return None
    pct = _number(config.get("creditUsagePercent"))
    cap = _number((config.get("onDemandCap") or {}).get("val")) if isinstance(config.get("onDemandCap"), dict) else None
    used = _number((config.get("onDemandUsed") or {}).get("val")) if isinstance(config.get("onDemandUsed"), dict) else None
    if pct is None and cap and used is not None:
        pct = used / cap * 100
    current = config.get("currentPeriod") if isinstance(config.get("currentPeriod"), dict) else {}
    end = _epoch(current.get("end")) if current.get("end") else None
    # The start must come with the end that was used: mixing periods would invent a length.
    start = _epoch(current.get("start")) if end else _epoch(config.get("billingPeriodStart"))
    end = end or _epoch(config.get("billingPeriodEnd"))
    span = end - start if start and end and end > start and start <= now else None
    balance = config.get("prepaidBalance")
    prepaid = None
    if isinstance(balance, dict):
        cents = balance.get("val", 0 if not balance else None)
        try:
            prepaid = int(cents) / 100 if cents is not None and int(cents) >= 0 else None
        except (TypeError, ValueError):
            prepaid = None
    if pct is None and not end and prepaid is None:
        return None
    tier = next((config.get(k) or body.get(k) for k in ("subscriptionTier", "subscription_tier") if config.get(k) or body.get(k)), None)
    out = {"name": "Grok", "plan": _grok_plan(tier), "windows": {}}
    if pct is not None:
        out["windows"][_kind(span)] = _window(pct, end, span)
    if prepaid is not None:
        out["prepaid_usd"] = round(prepaid, 2)
    return out


def grok(now, get=_get):
    home = Path(os.environ.get("GROK_HOME") or Path.home() / ".grok")
    try:
        text = (home / "auth.json").read_text("utf-8")
    except FileNotFoundError:
        return None
    auth = grok_auth(text, now)
    if not auth:
        return None
    found = grok_parse(get(GROK, {"Authorization": f"Bearer {auth['token']}", "x-xai-token-auth": "xai-grok-cli"}), now)
    if found is None:
        raise OSError("unrecognized reply")
    return {**found, "plan": found["plan"] or auth["plan"]}


def vibe_key():
    """MISTRAL_API_KEY, else the one Vibe saved in $VIBE_HOME/.env (~/.vibe/.env)."""
    key = _env_key("MISTRAL_API_KEY")
    if key:
        return key
    home = Path(os.environ.get("VIBE_HOME") or Path.home() / ".vibe")
    try:
        lines = (home / ".env").read_text("utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    for line in lines:
        line = line.strip()
        if line.startswith("MISTRAL_API_KEY="):
            value = line.split("=", 1)[1].strip()
            if len(value) > 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            return value or None
    return None


def vibe_parse(subscription, budget):
    found = budget.get("vibe_budget") if isinstance(budget, dict) else None
    if not isinstance(found, dict):
        return None
    pct, resets = _number(found.get("usage_percentage")), _epoch(found.get("reset_at")) if found.get("reset_at") else None
    if pct is None and not resets:
        return None
    plan = subscription.get("plan_name") if isinstance(subscription, dict) else None
    out = {"name": "Mistral Vibe", "plan": plan.strip() if isinstance(plan, str) and plan.strip() else None, "windows": {}}
    if pct is not None:
        out["windows"]["month"] = _window(pct, resets, 30 * DAY)
    payg = found.get("payg_enabled")
    if payg is None and isinstance(subscription, dict):
        payg = subscription.get("vibe_payg_enabled")
    if payg is True:
        out["payg"] = True
    return out


def vibe(now, get=_get):
    key = vibe_key()
    if not key:
        return None
    headers = {"Authorization": f"Bearer {key}"}
    try:
        subscription = get(VIBE + "subscription", headers)
    except (NotPlan, Stale):
        subscription = {}
    try:
        budget = get(VIBE + "budget", headers)
    except (NotPlan, Stale):
        return None
    found = vibe_parse(subscription, budget)
    if found is None:
        raise OSError("unrecognized reply")
    return found


def zai_parse(body):
    data = body.get("data") if isinstance(body, dict) else None
    limits = data.get("limits") if isinstance(data, dict) else None
    if not isinstance(limits, list):
        return None
    windows = {}
    for unit, hours in ((3, 1), (6, 7 * 24)):
        entry = next((x for x in limits if isinstance(x, dict) and _number(x.get("unit")) == unit), None)
        pct = _number(entry.get("percentage")) if entry else None
        if pct is None:
            continue
        number = int(_number(entry.get("number")) or 0)
        span = number * hours * 3600
        key = ("five_hour" if number == 5 else f"{number}h") if unit == 3 else ("week" if number == 1 else f"{number}w")
        windows[key] = _window(pct, _epoch(entry.get("nextResetTime")), span)
    if not windows:
        return None
    level = data.get("level")
    return {"name": "Z.ai", "plan": level.strip() if isinstance(level, str) and level.strip() else None, "windows": windows}


def zai(now, get=_get):
    key = _env_key("ZAI_API_KEY")
    if not key:
        return None
    found = zai_parse(get(ZAI, {"Authorization": f"Bearer {key}"}))
    if found is None:
        raise OSError("unrecognized reply")
    return found


def ollama_parse(body, now):
    if not isinstance(body, dict):
        return None
    included = body.get("included") if isinstance(body.get("included"), dict) else {}
    usd = lambda value: v if (v := _number(value)) is not None and v >= 0 else None
    out = {"name": "Ollama Cloud", "plan": None, "windows": {}}
    allowance, balance = usd(included.get("allowance_usd")), usd(included.get("balance_usd"))
    if allowance and balance is not None:
        period = included.get("period") if isinstance(included.get("period"), dict) else {}
        start, until = _epoch(period.get("from")), _epoch(period.get("until"))
        span = until - start if start and until and until > start and start <= now else None
        out["windows"][_kind(span)] = _window((allowance - balance) / allowance * 100, until, span)
        out["left_usd"] = round(balance, 2)
    else:
        for name, key, span in (("session", "session", None), ("weekly", "week", 7 * DAY)):
            window = included.get(name) if isinstance(included.get(name), dict) else {}
            remaining = _number(window.get("remaining_percent"))
            if remaining is not None:
                out["windows"][key] = _window(100 - remaining, _epoch(window.get("resets_at")), span)
    purchased = usd((body.get("purchased") or {}).get("balance_usd")) if isinstance(body.get("purchased"), dict) else None
    if not out["windows"] and purchased is None:
        return None
    if purchased is not None and (purchased > 0 or not out["windows"]):
        out["purchased_usd"] = round(purchased, 2)
    return out


def ollama(now, get=_get):
    key = _env_key("OLLAMA_API_KEY")
    if not key:
        return None
    found = ollama_parse(get(OLLAMA, {"Authorization": f"Bearer {key}"}), now)
    if found is None:
        raise OSError("unrecognized reply")
    return found


def _json_file(path):
    try:
        found = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    return found if isinstance(found, dict) else None


def _first(*values):
    return next((v for v in values if v not in (None, "")), None)


GITHUB_TOKEN = re.compile(r"^(gho_|ghu_|github_pat_)[A-Za-z0-9_]{20,}$")
_gh_token = [0.0, None]


def copilot_folders():
    base = os.environ.get("XDG_CONFIG_HOME") or (os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else None)
    return [Path(base or Path.home() / ".config") / "github-copilot"]


def _gh(run=subprocess.run):
    if time.time() < _gh_token[0]:
        return _gh_token[1]
    path = shutil.which("gh")
    token = None
    if path:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            done = run([path, "auth", "token"], capture_output=True, timeout=10, creationflags=flags, stdin=subprocess.DEVNULL)
            text = done.stdout.decode("utf-8", "replace").strip() if not done.returncode else ""
            token = text if GITHUB_TOKEN.match(text) else None
        except (OSError, subprocess.SubprocessError):
            token = None
    _gh_token[:] = [time.time() + 3600, token]
    return token


def copilot_token(run=subprocess.run):
    for name in ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        key = _env_key(name)
        if key and GITHUB_TOKEN.match(key):
            return key
    for folder in copilot_folders():
        for name in ("apps.json", "hosts.json"):
            found = _json_file(folder / name) or {}
            for host, entry in found.items():
                token = entry.get("oauth_token") if host.startswith("github.com") and isinstance(entry, dict) else None
                if isinstance(token, str) and token:
                    return token
    return _gh(run)


def copilot_parse(body):
    if not isinstance(body, dict) or not isinstance(body.get("quota_snapshots"), dict):
        return None
    if body.get("access_type_sku") == "subscription_ended":
        return None
    reset = _epoch(body.get("quota_reset_date_utc") or body.get("quota_reset_date")) if (body.get("quota_reset_date_utc") or body.get("quota_reset_date")) else None
    windows = {}
    for name, key in (("premium_interactions", "month"), ("chat", "chat"), ("completions", "completions")):
        snap = body["quota_snapshots"].get(name)
        if not isinstance(snap, dict) or snap.get("unlimited") is True:
            continue
        left = _number(snap.get("percent_remaining"))
        if left is None:
            total, remaining = _number(snap.get("entitlement")), _number(snap.get("remaining"))
            left = remaining / total * 100 if total and remaining is not None else None
        if left is None:
            continue
        label = {"chat": "Chat", "completions": "Completions"}.get(name)
        windows[key] = {**_window(100 - left, reset, 30 * DAY), **({"label": label} if label else {})}
    if not windows:
        return None
    plan = body.get("copilot_plan")
    return {"name": "Copilot", "plan": plan.replace("_", " ") if isinstance(plan, str) and plan else None, "windows": windows}


def copilot(now, get=_get, run=subprocess.run):
    if not (Path.home() / ".copilot").is_dir() and not any(f.is_dir() for f in copilot_folders()):
        return None
    token = copilot_token(run)
    if not token:
        return None
    found = copilot_parse(get("https://api.github.com/copilot_internal/user", {
        "Authorization": f"token {token}", "Editor-Version": "vscode/1.96.2", "Editor-Plugin-Version": "copilot-chat/0.26.7",
        "X-Github-Api-Version": "2025-04-01"}))
    return found


UNITS = {"TIME_UNIT_SECOND": 1, "TIME_UNIT_MINUTE": 60, "TIME_UNIT_HOUR": 3600, "TIME_UNIT_DAY": DAY, "TIME_UNIT_WEEK": 7 * DAY}
_kimi_host = []


def kimi_token(now):
    key = _env_key("KIMI_CODE_API_KEY")
    if key:
        return key
    homes = [Path(os.environ.get("KIMI_CODE_HOME") or Path.home() / ".kimi-code"), Path.home() / ".kimi"]
    for home in homes:
        files = sorted((home / "credentials").glob("*.json")) if (home / "credentials").is_dir() else []
        files.sort(key=lambda f: f.name != "kimi-code.json")
        for file in files:
            found = _json_file(file) or {}
            token = _first(found.get("access_token"), found.get("accessToken"))
            if not isinstance(token, str):
                continue
            expires = _epoch(_first(found.get("expires_at"), found.get("expiresAt"))) if _first(found.get("expires_at"), found.get("expiresAt")) else None
            if expires and expires - now < TOKEN_MARGIN:
                raise Stale()
            return token
    return None


def _span(window):
    if not isinstance(window, dict):
        return None
    duration = _number(window.get("duration"))
    return int(duration * UNITS.get(str(window.get("timeUnit") or ""), 60)) if duration else None


def _used(detail):
    if not isinstance(detail, dict):
        return None
    limit, used, remaining = _number(detail.get("limit")), _number(detail.get("used")), _number(detail.get("remaining"))
    if used is None and limit and remaining is not None:
        used = limit - remaining
    return used / limit * 100 if limit and used is not None else None


def kimi_parse(body):
    if not isinstance(body, dict):
        return None
    windows = {}
    for entry in body.get("limits") if isinstance(body.get("limits"), list) else ():
        if not isinstance(entry, dict):
            continue
        span, pct = _span(entry.get("window")), _used(entry.get("detail"))
        if pct is None:
            continue
        key = "five_hour" if span == 5 * 3600 else _kind(span) if span and span >= 6 * DAY else f"{round((span or 0) / 3600)}h"
        windows[key] = _window(pct, _epoch(entry["detail"].get("resetTime")) if entry["detail"].get("resetTime") else None, span)
    pct = _used(body.get("usage"))
    if pct is not None and "week" not in windows:
        reset = body["usage"].get("resetTime")
        windows["week"] = _window(pct, _epoch(reset) if reset else None, 7 * DAY)
    return {"name": "Kimi", "plan": None, "windows": windows} if windows else None


def kimi(now, get=_get):
    token = kimi_token(now)
    if not token:
        return None
    hosts = _kimi_host or ["https://api.kimi.com", "https://api.kimi.ai"]
    for i, host in enumerate(hosts):
        try:
            found = kimi_parse(get(f"{host}/coding/v1/usages", {"Authorization": f"Bearer {token}"}))
        except (Stale, NotPlan):
            if i + 1 < len(hosts):
                continue
            raise
        _kimi_host[:] = [host]
        if found is None:
            raise OSError("unrecognized reply")
        return found
    return None


def _percent(value):
    if isinstance(value, str):
        value = value.strip().rstrip("%")
        try:
            value = float(value)
        except ValueError:
            return None
    return _number(value)


def minimax_parse(body):
    if not isinstance(body, dict):
        return None
    status = (body.get("base_resp") or {}).get("status_code") if isinstance(body.get("base_resp"), dict) else 0
    if status:
        raise NotPlan()
    entries = [e for e in body.get("model_remains") or [] if isinstance(e, dict)]
    entry = next((e for e in entries if e.get("model_name") == "general"), entries[0] if entries else None)
    if not entry:
        return None
    windows = {}
    for key, used, total, count, end, state, span in (
            ("five_hour", "current_interval_used_percent", "current_interval_total_count", "current_interval_used_count", "end_time",
             "current_interval_status", 5 * 3600),
            ("week", "current_weekly_used_percent", "current_weekly_total_count", "current_weekly_used_count", "weekly_end_time",
             "current_weekly_status", 7 * DAY)):
        if entry.get(state) == 3:
            continue
        pct = _percent(entry.get(used))
        if pct is None and _number(entry.get(total)):
            pct = (_number(entry.get(count)) or 0) / _number(entry[total]) * 100
        if pct is not None:
            windows[key] = _window(pct, _epoch(entry.get(end)) if entry.get(end) else None, span)
    return {"name": "MiniMax", "plan": None, "windows": windows} if windows else None


def minimax(now, get=_get):
    key = _env_key("MINIMAX_CODING_API_KEY") or _env_key("MINIMAX_API_KEY")
    if not key or key.startswith("sk-api"):
        return None
    hosts = [h for h in (os.environ.get("MINIMAX_API_HOST", "").rstrip("/"),) if h.startswith("https://")] or [
        "https://api.minimax.io", "https://api.minimaxi.com"]
    for i, host in enumerate(hosts):
        try:
            found = minimax_parse(get(f"{host}/backend/account/token_plan/remains_percent", {"Authorization": f"Bearer {key}"}))
        except (Stale, NotPlan):
            if i + 1 < len(hosts):
                continue
            raise
        if found is None:
            raise OSError("unrecognized reply")
        return found
    return None


def opencode_key():
    key = _env_key("OPENCODE_GO_API_KEY")
    if key:
        return key
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "opencode" / "auth.json"
    found = _json_file(data) or {}
    for name in ("opencode-go", "opencode_go"):
        entry = found.get(name)
        if isinstance(entry, dict) and isinstance(entry.get("key"), str) and entry["key"]:
            return entry["key"]
    return None


def opencode_parse(body):
    if not isinstance(body, dict):
        return None
    body = body.get("data") if isinstance(body.get("data"), dict) else body
    windows = {}
    for name, key, span in (("rolling", "five_hour", 5 * 3600), ("weekly", "week", 7 * DAY), ("monthly", "month", 30 * DAY)):
        meter = body.get(name)
        pct = _number(meter.get("percent")) if isinstance(meter, dict) else None
        if pct is not None:
            windows[key] = _window(pct, _epoch(meter.get("resetsAt")) if meter.get("resetsAt") else None, span)
    return {"name": "OpenCode Go", "plan": None, "windows": windows} if windows else None


def opencodego(now, get=_get):
    key = opencode_key()
    if not key:
        return None
    headers = {"Authorization": f"Bearer {key}"}
    try:
        body = get("https://opencode.ai/inference/go/v1/usage", headers)
    except NotPlan:
        body = get("https://opencode.ai/zen/go/v1/usage", headers)
    found = opencode_parse(body)
    if found is None:
        raise OSError("unrecognized reply")
    return found


def cline_token():
    key = _env_key("CLINE_API_KEY")
    if key:
        return key
    data = Path(os.environ.get("CLINE_DATA_DIR") or Path(os.environ.get("CLINE_DIR") or Path.home() / ".cline") / "data")
    path = os.environ.get("CLINE_PROVIDER_SETTINGS_PATH") or data / "settings" / "providers.json"
    found = _json_file(path) or {}
    entry = ((found.get("providers") or {}).get("cline") or {}) if isinstance(found.get("providers"), dict) else {}
    settings = entry.get("settings") if isinstance(entry.get("settings"), dict) else entry
    auth = settings.get("auth") if isinstance(settings.get("auth"), dict) else {}
    token = _first(auth.get("accessToken"), settings.get("apiKey"), auth.get("apiKey"))
    return token if isinstance(token, str) else None


def cline_parse(body):
    if not isinstance(body, dict):
        return None
    body = body.get("data") if isinstance(body.get("data"), dict) else body
    windows = {}
    for name, key, span in (("five_hour", "five_hour", 5 * 3600), ("weekly", "week", 7 * DAY), ("monthly", "month", 30 * DAY)):
        meter = body.get(name)
        pct = _number(meter.get("percentUsed")) if isinstance(meter, dict) else None
        if pct is not None:
            windows[key] = _window(pct, _epoch(meter.get("resetsAt")) if meter.get("resetsAt") else None, span)
    return {"name": "Cline", "plan": None, "windows": windows} if windows else None


def cline(now, get=_get):
    token = cline_token()
    if not token:
        return None
    return cline_parse(get("https://api.cline.bot/api/v1/users/me/plan/usage-limits", {"Authorization": f"Bearer {token}"}))


def kiro_databases():
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return [base / "kiro-cli" / "data.sqlite3"]


def _kiro_value(db, table, key):
    try:
        with sqlite3.connect(f"{Path(db).as_uri()}?mode=ro", uri=True, timeout=2) as connection:
            row = connection.execute(f"SELECT value FROM {table} WHERE key = ?", (key,)).fetchone()
    except sqlite3.Error:
        return None
    try:
        return json.loads(row[0]) if row else None
    except (ValueError, TypeError):
        return None


def kiro_auth(now):
    ide = _json_file(Path.home() / ".aws" / "sso" / "cache" / "kiro-auth-token.json")
    if ide and ide.get("accessToken"):
        auth = {"token": ide["accessToken"], "expires": _epoch(ide.get("expiresAt")) if ide.get("expiresAt") else None,
                "arn": ide.get("profileArn"), "region": ide.get("region")}
    else:
        auth = None
        for db in kiro_databases():
            if not db.is_file():
                continue
            token = _kiro_value(db, "auth_kv", "kirocli:odic:token") or {}
            profile = _kiro_value(db, "state", "api.codewhisperer.profile") or {}
            if isinstance(token, dict) and token.get("access_token"):
                expires = _first(token.get("expires_at"), token.get("expiresAt"))
                auth = {"token": token["access_token"], "expires": _epoch(expires) if expires else None,
                        "arn": profile.get("arn") if isinstance(profile, dict) else None, "region": token.get("region")}
                break
    if auth and auth["expires"] and auth["expires"] - now < TOKEN_MARGIN:
        raise Stale()
    return auth


def kiro_parse(body):
    if not isinstance(body, dict):
        return None
    rows = [r for r in body.get("usageBreakdownList") or [] if isinstance(r, dict)]
    row = next((r for r in rows if r.get("resourceType") == "CREDIT"), rows[0] if rows else None)
    if not row:
        return None
    used = _number(_first(row.get("currentUsageWithPrecision"), row.get("currentUsage")))
    limit = _number(_first(row.get("usageLimitWithPrecision"), row.get("usageLimit")))
    if used is None or not limit:
        return None
    overage = _number(_first(row.get("currentOveragesWithPrecision"), row.get("currentOverages"))) or 0
    reset = _first(row.get("nextDateReset"), body.get("nextDateReset"))
    plan = (body.get("subscriptionInfo") or {}).get("subscriptionTitle") if isinstance(body.get("subscriptionInfo"), dict) else None
    return {"name": "Kiro", "plan": plan if isinstance(plan, str) and plan else None,
            "windows": {"month": _window((used - overage) / limit * 100, _epoch(reset) if reset else None, 30 * DAY)}}


def kiro(now, get=_get):
    auth = kiro_auth(now)
    if not auth:
        return None
    region = auth.get("region") if isinstance(auth.get("region"), str) and re.fullmatch(r"[a-z]{2}-[a-z]+-\d", auth["region"]) else "us-east-1"
    host = "https://codewhisperer.us-east-1.amazonaws.com/" if region == "us-east-1" else f"https://q.{region}.amazonaws.com/"
    found = kiro_parse(get(host, {"Authorization": f"Bearer {auth['token']}", "Content-Type": "application/x-amz-json-1.0",
                                  "X-Amz-Target": "AmazonCodeWhispererService.GetUsageLimits"},
                           {**({"profileArn": auth["arn"]} if auth.get("arn") else {})}))
    if found is None:
        raise OSError("unrecognized reply")
    return found


LEFT_KEYS = ("remaining_fraction", "remainingFraction")
LEFT_PCT = ("remaining_percent", "remainingPercent", "percent_remaining", "percentRemaining")
USED_PCT = ("used_percent", "usedPercent", "percent_used", "percentUsed")
LABEL_KEYS = ("displayName", "display_name", "label", "name", "model", "group", "bucketId", "bucket_id")
RESET_KEYS = ("reset_time", "resetTime", "resets_at", "resetsAt", "reset_at")


def antigravity_parse(body, now):
    windows = {}

    def visit(node, depth):
        if depth > 6 or len(windows) >= 8:
            return
        if isinstance(node, list):
            for item in node:
                visit(item, depth + 1)
            return
        if not isinstance(node, dict):
            return
        node = {**node, **(node["remaining"] if isinstance(node.get("remaining"), dict) else {})}
        left = next((_number(node[k]) for k in LEFT_KEYS if _number(node.get(k)) is not None), None)
        pct = (100 - left * 100) if left is not None else None
        if pct is None:
            left = next((_number(node[k]) for k in LEFT_PCT if _number(node.get(k)) is not None), None)
            pct = 100 - left if left is not None else next((_number(node[k]) for k in USED_PCT if _number(node.get(k)) is not None), None)
        label = next((node[k] for k in LABEL_KEYS if isinstance(node.get(k), str) and node[k].strip()), None)
        if pct is not None and label:
            reset = next((node[k] for k in RESET_KEYS if node.get(k)), None)
            seconds = _number(node.get("reset_in_seconds"))
            resets_at = _epoch(reset) if reset else int(now + seconds) if seconds else None
            windows[_slug(label)] = {**_window(pct, resets_at, None), "label": label.strip()[:40]}
            return
        for value in node.values():
            visit(value, depth + 1)

    visit(body, 0)
    return {"name": "Antigravity", "plan": None, "windows": windows} if windows else None


def antigravity(now, get=None, run=None):
    path = shutil.which("agy")
    if not path:
        return None
    text, code = (run or codexbar_run)(path, "usage", "--json")
    if code:
        return None
    try:
        return antigravity_parse(json.loads(text), now)
    except ValueError:
        raise OSError("unrecognized reply")


READERS = {"grok": grok, "vibe": vibe, "zai": zai, "ollama": ollama, "copilot": copilot, "kimi": kimi, "minimax": minimax,
           "opencodego": opencodego, "cline": cline, "kiro": kiro, "antigravity": antigravity}
EVERY = {"antigravity": 900, "copilot": 600, "kiro": 600}


CODEXBAR_NAMES = {
    "claude": "Claude", "codex": "Codex", "antigravity": "Antigravity", "cursor": "Cursor", "copilot": "Copilot",
    "gemini": "Gemini", "windsurf": "Windsurf", "zai": "Z.ai", "openrouter": "OpenRouter", "alibaba": "Alibaba Coding Plan",
    "alibabatokenplan": "Alibaba Token Plan", "deepseek": "DeepSeek", "perplexity": "Perplexity", "warp": "Warp",
    "kimi": "Kimi", "longcat": "LongCat", "minimax": "MiniMax", "moonshot": "Moonshot", "amp": "Amp", "augment": "Augment",
    "factory": "Factory", "jetbrains": "JetBrains AI", "kilo": "Kilo", "kiro": "Kiro", "ollama": "Ollama Cloud",
    "opencode": "OpenCode", "opencodego": "OpenCode Go", "opencodex": "OpenCodex", "synthetic": "Synthetic",
    "vertexai": "Vertex AI", "abacus": "Abacus", "grok": "Grok", "vibe": "Mistral Vibe",
}
CODEXBAR_WAIT = 25


def codexbar_path():
    return shutil.which("codexbar")


def codexbar_run(path, *args):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    done = subprocess.run([path, *args], capture_output=True, timeout=CODEXBAR_WAIT, creationflags=flags, stdin=subprocess.DEVNULL)
    return done.stdout.decode("utf-8", "replace"), done.returncode


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:40] or "limit"


def codexbar_parse(text):
    """`codexbar usage --json`: {id: provider} with the windows CodexBar measured (placeholders left out)."""
    found = json.loads(text)
    if not isinstance(found, list):
        raise ValueError("expected a list")
    out = {}
    for item in found:
        raw = item.get("provider") if isinstance(item, dict) else None
        if not isinstance(raw, str) or not raw.strip() or raw.strip().lower() == "cli":
            continue
        pid = _slug(raw.strip().lower()).replace("_", "")
        usage = item.get("usage") if isinstance(item.get("usage"), dict) else {}
        labels = item.get("rateWindowLabels") if isinstance(item.get("rateWindowLabels"), dict) else {}
        windows = {}

        def add(window, slot, title=None):
            if not isinstance(window, dict) or window.get("isSyntheticPlaceholder") is True:
                return
            pct = _number(window.get("usedPercent"))
            if pct is None:
                return
            minutes = _number(window.get("windowMinutes"))
            span = int(minutes * 60) if minutes and 0 < minutes <= 525600 else None
            label = title or labels.get(slot)
            key = {300: "five_hour", 10080: "seven_day"}.get(int(minutes or 0)) if not label else None
            key = key or (_slug(label) if label else f"{int(minutes)}m" if minutes else slot)
            entry = _window(pct, _epoch(window.get("resetsAt")) if window.get("resetsAt") else None, span)
            windows[key] = {**entry, **({"label": str(label)[:40]} if label else {})}

        for slot in ("primary", "secondary", "tertiary"):
            add(usage.get(slot), slot)
        for extra in usage.get("extraRateWindows") if isinstance(usage.get("extraRateWindows"), list) else ():
            if isinstance(extra, dict):
                add(extra.get("window"), "extra", extra.get("title") or None)
        if not windows or pid in out:
            continue
        credits = _number((item.get("credits") or {}).get("remaining")) if isinstance(item.get("credits"), dict) else None
        observed = usage.get("planObservation") if isinstance(usage.get("planObservation"), dict) else {}
        plan = usage.get("loginMethod") or observed.get("rawPlan")
        out[pid] = {"name": CODEXBAR_NAMES.get(pid, raw.strip()[:1].upper() + raw.strip()[1:40]), "plan": plan if isinstance(plan, str) else None,
                    "windows": windows, "source": "codexbar", **({"credits": credits} if credits is not None else {})}
    return out


def codexbar_cost(text):
    """`codexbar cost --days 30 --format json`: the 30-day cost and tokens per provider, in the most common currency."""
    found = json.loads(text)
    if not isinstance(found, list):
        raise ValueError("expected a list")
    rows = []
    for item in found:
        raw = item.get("provider") if isinstance(item, dict) else None
        if not isinstance(raw, str) or not raw.strip() or raw.strip().lower() == "cli":
            continue
        totals = item.get("totals") if isinstance(item.get("totals"), dict) else {}
        cost = _number(item.get("last30DaysCostUSD"))
        cost = cost if cost is not None else _number(totals.get("totalCost"))
        tokens = _number(item.get("last30DaysTokens"))
        tokens = tokens if tokens is not None else _number(totals.get("totalTokens"))
        if not cost and not tokens:
            continue
        pid = _slug(raw.strip().lower()).replace("_", "")
        rows.append({"name": CODEXBAR_NAMES.get(pid, raw.strip()[:40]), "cost": round(max(0.0, cost or 0), 2),
                     "tokens": int(max(0, tokens or 0)), "currency": str(item.get("currencyCode") or "USD").strip().upper()[:3] or "USD"})
    if not rows:
        return None
    counts = {}
    for row in rows:
        counts[row["currency"]] = counts.get(row["currency"], 0) + 1
    currency = max(counts, key=lambda c: (counts[c], c == "USD"))
    mine = sorted((r for r in rows if r["currency"] == currency), key=lambda r: (-r["cost"], -r["tokens"]))
    return {"days": 30, "currency": currency, "total": round(sum(r["cost"] for r in mine), 2),
            "tokens": sum(r["tokens"] for r in mine), "providers": [{k: r[k] for k in ("name", "cost", "tokens")} for r in mine[:6]]}
