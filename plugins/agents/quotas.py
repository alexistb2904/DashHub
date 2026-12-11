"""Read-only quotas of more agent accounts (Grok, Mistral Vibe, Z.ai, Ollama Cloud) and of CodexBar.

Each reader returns None when the account is not set up on this PC, else
{"name", "plan", "windows": {key: {"pct", "resets_at", "span"}}, ...}. Keys and tokens are read from the files and
variables the agents use themselves, sent only to their own service, never stored, logged or published, and never
refreshed: an expired sign-in waits until its agent renews it.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .accounts import Later, Stale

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


def _get(url, headers):
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "DashHub", **headers})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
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


# ---------------------------------------------------------------- Grok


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


# ---------------------------------------------------------------- Mistral Vibe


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


# ---------------------------------------------------------------- Z.ai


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


# ---------------------------------------------------------------- Ollama Cloud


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


READERS = {"grok": grok, "vibe": vibe, "zai": zai, "ollama": ollama}


# ---------------------------------------------------------------- CodexBar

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
