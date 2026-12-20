import asyncio
import glob
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path
from datetime import datetime

from aiohttp import web

from dashhub import keyart, tiles
from dashhub.api import Plugin, action, field
from dashhub.paths import read_json, write_json
from collections import OrderedDict

from dashhub.xdg import clean_env
from . import accounts, approvals, chats, codex_app, conversation, edits, pace, ponytail, quotas, sources, tools
from .approval_hook import APPROVERS, TEST_COMMAND
from .approval_hook import normalize as relay_normalize
from . import install
from .install import AGENTS, change_hooks, hook_status, refresh

LOCAL = {"127.0.0.1", "::1"}
ORDER = ["approval", "waiting", "error", "working", "done", "idle", "ended"]
KEEP = 12 * 3600
DISMISS_KEEP = 7 * 86400
CODEX_SWEEP = 300
CODEX_APP_EVERY = 300
CODEX_RECENT_DAYS = 3
EMIT_GAP = 0.15
SESSION_ICONS = {"approval": "lock", "waiting": "chat", "error": "alert", "working": "pulse", "done": "check"}
NAMES = {"claude": "Claude", "codex": "Codex", "copilot": "Copilot", "gemini": "Gemini", "cursor": "Cursor",
         "muse": "Muse", "antigravity": "Antigravity", "opencode": "OpenCode", "amp": "Amp", "hermes": "Hermes",
         "grok": "Grok", "qwen": "Qwen", "workbuddy": "WorkBuddy", "zcode": "ZCode", "kiro": "Kiro", "kimi": "Kimi",
         "vibe": "Vibe", "cline": "Cline", "commandcode": "Command Code", "droid": "Droid", "auggie": "Auggie", "pi": "Pi"}
STOP_ERRORS = {"rate_limit": "agents.stop_rate_limit", "authentication_failed": "agents.stop_sign_in", "oauth_org_not_allowed": "agents.stop_sign_in",
               "account_on_hold": "agents.stop_account", "billing_error": "agents.stop_account", "max_output_tokens": "agents.stop_too_long",
               "server_error": "agents.stop_server", "model_not_found": "agents.stop_model"}
WAITING_NOTES = {"agent_needs_input", "elicitation_dialog", "elicitation_url_dialog", "question_asked"}
REMOTE_AGENTS = {"claude", "qwen", "workbuddy", "grok"}
APPROVAL_TIMEOUT = 45
REPLY_TIMEOUT = 300
CONFIRM_WINDOW = 10
AWAY_AFTER = 60
SCREEN_GRACE = 3
QUOTA_EVERY = 180
QUOTA_LONGEST = 900
USAGE_REFRESH_EVERY = 60
COST_EVERY = 900
READING = {"read", "glob", "grep", "ls", "notebookread", "read_file", "view", "list_directory", "search_file_content"}
SEARCHING = {"websearch", "webfetch", "google_web_search", "web_fetch"}
RESOLVED_KEEP = 20
PUBLIC_FIELDS = ("id", "kind", "tool", "app", "project", "expires", "since")
PRIVATE_SESSION = ("log", "subagents", "files", "cwd", "pr")
ASK_TIMEOUT = 600
SILENT = 600
USAGE_FRESH = 3600
QUOTA_WINDOWS = [["all", "agents.both_windows"], ["five_hour", "agents.5_hours"], ["seven_day", "agents.7_days"]]
QUOTA_LEVELS = [["20, 10", "agents.at_20_and_10_left"], ["10", "agents.at_10_left"], ["50, 20, 10", "agents.at_50_20_and_10_left"],
                ["", "agents.no_alert"]]
RESET_HOURS = [["48, 12", "agents.2_days_and_12_hours_before"], ["24", "agents.1_day_before"], ["", "agents.no_alert"]]
USAGE_SILENT = 600
HOMES_EVERY = 300
ACCOUNTS = {"claude": 60, "codex": 60, "gemini": 300}
MAX_DIFFS = 200
CODEX_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.I)
CLAUDE_EVENTS = {
    "SessionStart": "idle", "UserPromptSubmit": "working", "PreToolUse": "working", "PostToolUse": "working",
    "PostToolUseFailure": "working", "PermissionDenied": "working", "PermissionRequest": "approval",
    "PermissionReplied": "working", "Stop": "done", "StopFailure": "error",
    "Elicitation": "waiting", "ElicitationResult": "working", "PreCompact": "working", "PostCompact": "working",
    "PermissionResult": "working", "Interrupt": "idle",
}
TURN_EVENTS = {"UserPromptSubmit", "Stop", "StopFailure", "SubagentStop", "PermissionReplied"}
TOOL_DONE = {"PostToolUse", "PostToolUseFailure", "PermissionDenied"}
CODEX_ACTIVE = {"function_call", "custom_tool_call", "local_shell_call", "function_call_output", "custom_tool_call_output",
                "item_completed", "exec_command_end", "patch_apply_end", "mcp_tool_call_end", "web_search_end", "agent_message"}
WINDOWS = {300: "five_hour", 10080: "seven_day"}
WINDOW_TEXT = {"five_hour": "agents.5_hours", "seven_day": "agents.7_days", "seven_day_opus": "agents.7_days_opus", "seven_day_sonnet": "agents.7_days_sonnet"}
TEXTS = {"approval": "agents.asking_for_permission", "waiting": "agents.waiting_for_your_answer", "error": "agents.error", "working": "agents.working",
         "done": "agents.finished", "idle": "agents.idle", "ended": "agents.session_ended"}


def _private(req):
    # Diffs, sub-agent conversations and git state stay off view-only screens and off devices the owner never added.
    if req.get("see", req.get("role")) == "view":
        raise web.HTTPForbidden()


def _without_commands(session):
    out = {**session}
    if out.get("calls"):
        out["calls"] = [{**call, "text": ""} for call in out["calls"]]
    if out["status"] == "working" or (out["status"] == "approval" and not out.get("approvals")):
        out["detail"] = ""
    if out.get("log"):
        out["log"] = [{**{k: v for k, v in e.items() if k != "head"}, "text": e.get("head", e["text"])} for e in out["log"]]
    if out.get("subagents"):
        out["subagents"] = {sid: {**sub, **({"calls": [{**call, "text": ""} for call in sub["calls"]]} if sub.get("calls") else {}),
                                  **({"detail": ""} if sub["status"] == "working" else {})} for sid, sub in out["subagents"].items()}
    return out


DISTRO = re.compile(r"[A-Za-z0-9._ -]{1,60}")


def wsl_path(machine, path):
    if not isinstance(machine, str) or not machine.startswith("wsl:") or not isinstance(path, str):
        return path
    distro = machine[4:]
    if sys.platform != "win32" or not path.startswith("/") or not DISTRO.fullmatch(distro) or ".." in path.split("/"):
        return None
    return f"\\\\wsl.localhost\\{distro}" + path.replace("/", "\\")


REMOTE_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "PermissionRequest",
                 "Notification", "SubagentStart", "SubagentStop", "Stop", "StopFailure", "SessionEnd", "PreCompact", "PostCompact")


def remote_settings(address, key):
    url = f"http://{address}/p/agents/remote?agent=claude"
    hook = lambda wait: {"type": "http", "url": url, "headers": {"Authorization": f"Bearer {key}"}, "timeout": wait}
    return {"hooks": {event: [{"hooks": [hook(610 if event == "PermissionRequest" else 5)]}] for event in REMOTE_EVENTS}}


def project_of(cwd):
    return os.path.basename(str(cwd or "").rstrip("\\/")) or "Session"


def stamp_of(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return float("-inf")


def what(event):
    tool = str(event.get("tool_name") or "")
    return tools.line(tool, event.get("tool_input"), event.get("cwd")) or tool[:90]


def _activity_patch(payload):
    """Count only applied Codex patches; a proposed tool call is not a file change."""
    changes = payload.get("changes")
    if payload.get("success") is not True or not isinstance(changes, dict) or not changes:
        return None
    added = removed = files = 0
    remaining = 120_000
    for i, change in enumerate(changes.values()):
        if i >= 200:
            break
        if not isinstance(change, dict) or change.get("type") not in ("add", "delete", "update"):
            continue
        files += 1
        kind = change["type"]
        text = change.get("unified_diff" if kind == "update" else "content")
        if not isinstance(text, str) or len(text) > remaining:
            continue
        remaining -= len(text)
        if kind == "add":
            added += len(text.splitlines())
        elif kind == "delete":
            removed += len(text.splitlines())
        elif kind == "update":
            hunk = False
            for line in text.splitlines():
                if line.startswith("@@"):
                    hunk = True
                elif hunk:
                    added += line.startswith("+")
                    removed += line.startswith("-")
    return {"edits": files, "added": added, "removed": removed} if files else None


def _activity_hunks(result):
    patch = result.get("structuredPatch") if isinstance(result, dict) else None
    if not isinstance(patch, list) or not patch:
        return None
    added = removed = 0
    remaining = 120_000
    for hunk in patch[:200]:
        lines = hunk.get("lines") if isinstance(hunk, dict) else None
        if not isinstance(lines, list):
            continue
        for line in lines:
            if not isinstance(line, str):
                continue
            remaining -= len(line) + 1
            if remaining < 0:
                return {"edits": 1, "added": added, "removed": removed}
            added += line.startswith("+")
            removed += line.startswith("-")
    return {"edits": 1, "added": added, "removed": removed}


class Agents(Plugin):
    id = "agents"
    name = "agents.ai_agents"
    icon = "bot"
    description = "agents.live_sessions_permission_requests_and_usage"
    interval = 5
    always = True
    retired = ("alert_codex", "alert_codex_windows")
    emit_timer = None
    settings = [
        field("notify_approval", "agents.alert_me_when_a_session_needs", kind="bool", default=True, quick=True),
        field("notify_done", "agents.alert_me_when_a_session_finishes", kind="bool", default=True, quick=True),
        field("only_away", "agents.only_when_away", kind="bool", default=False, help="agents.only_when_away_hint"),
        field("alert_claude", "agents.quota_alerts", kind="select", custom=True, default="20, 10", choices=QUOTA_LEVELS,
              help="agents.quota_alerts_hint"),
        field("alert_claude_windows", "agents.quota_alerts_on", kind="select", default="all", choices=QUOTA_WINDOWS, when="alert_claude"),
        field("confirm_risky", "agents.confirm_risky_actions", kind="bool", default=True, help="agents.confirm_risky_hint", advanced=True),
        field("free_answer", "agents.offer_a_free_answer", kind="bool", default=True, help="agents.free_answer_hint", advanced=True),
        field("need_screen", "agents.only_with_a_screen", kind="bool", default=True, help="agents.only_with_a_screen_hint", advanced=True),
        field("reply_on_stop", "agents.reply_on_stop", kind="bool", default=False, help="agents.reply_on_stop_hint", advanced=True),
        field("cursor_approvals", "agents.cursor_approvals", kind="bool", default=False, help="agents.cursor_approvals_hint", advanced=True),
        field("antigravity_approvals", "agents.antigravity_approvals", kind="bool", default=False, help="agents.antigravity_approvals_hint",
              advanced=True),
        field("codex", "agents.read_codex_sessions", kind="bool", default=True, advanced=True),
        field("account_usage", "agents.read_account_usage_with_sign_in", kind="bool", default=True,
              help="agents.account_usage_hint", advanced=True),
        field("alert_resets", "agents.alert_resets", kind="select", custom=True, default="48, 12", choices=RESET_HOURS,
              help="agents.alert_resets_hint", advanced=True),
        field("claude_keychain", "agents.claude_keychain", kind="bool", default=False, help="agents.claude_keychain_hint", advanced=True,
              when="account_usage"),
        field("extra_accounts", "agents.extra_accounts", default="", help="agents.extra_accounts_hint", advanced=True, when="account_usage"),
    ]
    widgets = [
        dict(type="agents.sessions", may=[], needs=["reply_on_stop", "cursor_approvals", "antigravity_approvals"],
             label="agents.ai_agent_sessions", icon="bot", w=6, h=4, keywords=["claude", "claude code", "codex", "ia", "ai", "agent", "agents", "session", "cursor"], fields=[
            field("only", "agents.sessions_shown", kind="select", default="all",
                  choices=[["all", "agents.all_agents"], *[[agent, name] for agent, name in NAMES.items()]]),
            field("expand", "agents.open_details_on_tap", kind="bool", default=True),
        ]),
        dict(type="agents.usage", may=["agents.refresh_usage"], needs=["account_usage", "claude_keychain"],
             label="agents.ai_agent_usage", icon="battery", w=4, h=4, keywords=["claude", "codex", "ia", "ai", "agent", "quota", "usage", "limite", "coût", "cost"], fields=[
            field("cost", "agents.show_cost", kind="bool", default=False, help="agents.show_cost_hint"),
        ]),
    ]
    stream_deck_support = {"agents.sessions": "simple", "agents.usage": "keys"}

    async def start(self):
        self.sessions = {}
        self.pending = {}
        self.resolved = {}
        self.diffs = OrderedDict()
        self.files = {}
        self.codex_swept = 0
        self.session_infos = {}
        self.emit_timer = None
        self.codex_usage = (0, None)
        self.codex_resets = []
        self.codex_lock = asyncio.Lock()
        self.codex_read_at, self.codex_task = 0, None
        self.codex_parents = {}
        self.briefs = {}
        self.transcripts = {}
        self.scans, self.scanning = {}, set()
        self.sub_files = {}
        self.codex_titles = (0, {})
        self.codex_firsts = {}
        self.gemini_chats = {}
        self.store = self.data_dir / "agents.usage.json"
        self.claude_usage = read_json(self.store, {})
        self.dismissed_store = self.data_dir / "agents.dismissed.json"
        self.dismissed = read_json(self.dismissed_store, {})
        self.claude_version = ""
        self.gemini_usage = {}
        self.account_next, self.account_task = {}, None
        self.usage_backoff = set()
        self.usage_read_at = {}
        self.usage_refresh_task, self.usage_refresh_at = None, float("-inf")
        self.quota_seen, self.started, self.session_files, self.reset_seen = {}, time.time(), {}, set()
        self.hooked = set()
        self.armed = {}
        self.probe = None
        self.providers, self.quota_next, self.quota_fails = {}, {}, {}
        self.codexbar, self.codexbar_next, self.cost, self.cost_next = {}, 0, None, 0
        self.quota_task = None
        self.labels, self.extra_usage, self.homes = {}, {}, (0, [])
        self.remote_store = self.data_dir / "agents.remote.json"
        self.remote_pcs = read_json(self.remote_store, {})
        self._extra_homes()
        asyncio.get_running_loop().run_in_executor(None, self._refresh_hooks)

    async def configure(self):
        self._extra_homes()
        self.labels.clear()
        self.homes = (0, [])

    def _extra_homes(self):
        found = {"claude": [], "codex": []}
        for raw in re.split(r"[,;\n]", str(self.config.get("extra_accounts") or "")):
            folder = raw.strip()
            if not folder:
                continue
            path = Path(folder).expanduser()
            kind = "codex" if (path / "auth.json").exists() or "codex" in path.name.lower() else "claude"
            found[kind].append(str(path))
        install.EXTRA_HOMES.clear()
        install.EXTRA_HOMES.update(found)

    def _refresh_hooks(self):
        try:
            refresh(self.host.settings["port"])
        except Exception as error:
            print(f"agents: hooks: {error!r}", flush=True)

    async def stop(self):
        if self.emit_timer:
            self.emit_timer.cancel()
        tasks = [task for name in ("usage_refresh_task", "account_task", "quota_task", "codex_task")
                 if (task := getattr(self, name, None)) and not task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self.defer_pending_approvals()
        if getattr(self, "probe", None):
            self.probe.close()
            self.probe = None

    def defer_pending_approvals(self):
        approvals = getattr(self, "pending", None)
        if approvals is None:
            return
        for pending in approvals.values():
            if not pending["answer"].done():
                pending["answer"].set_result(None)
        approvals.clear()

    def _settle(self, key, thread=None, done=None, outcome="elsewhere", prompt=None, same=True, before=float("inf"), replies=False):
        for pending in self.pending.values():
            asked = pending["event"]
            if pending["key"] != key or pending["answer"].done() or pending["at"] > before:
                continue
            # A reply card is the end of a turn: only a new turn (a prompt, a tool) or the end of the session clears it.
            if bool(pending.get("reply")) != replies:
                continue
            if thread is not None and str(asked.get("agent_id") or "") != thread:
                continue
            # Async hooks can arrive late: a prompt only settles requests from other prompts, a stop only its own.
            if prompt and asked.get("prompt_id") and (asked["prompt_id"] == prompt) != same:
                continue
            if done and (asked.get("tool_name"), asked.get("tool_input")) != (done.get("tool_name"), done.get("tool_input")):
                continue
            pending["outcome"] = outcome
            pending["answer"].set_result(None)

    def status(self):
        if self.error:
            return "error", self.t("agents.error_error", error=self.error)
        if not self.hooked:
            return "warn", self.t("agents.no_signal_from_any_agent_yet")
        return "ok", self.t("agents.connected_names", names=", ".join(NAMES[a] for a in AGENTS if a in self.hooked))

    hook_agents = AGENTS
    hook_status = staticmethod(hook_status)
    change_hooks = staticmethod(change_hooks)
    wsl_status = staticmethod(install.wsl_status)
    wsl_change = staticmethod(install.wsl_change)

    def routes(self):
        return [("POST", "statusline", self.claude_statusline), ("POST", "decide", self.decide),
                ("GET", "diff", self.diff), ("GET", "subagent", self.subagent), ("GET", "conversation", self.conversation), ("POST", "dismiss", self.dismiss),
                ("GET", "git", self.git),
                ("GET", "codex-limits", self.codex_limits), ("POST", "codex-reset", self.codex_reset),
                *[("POST", agent, self.agent_hook) for agent in AGENTS], ("POST", "claude-reply", self.reply_hook),
                ("POST", "remote", self.remote_hook),
                *[("POST", f"{agent}-approval", self.approval_hook) for agent in APPROVERS]]


    def _set(self, session, status, detail="", quiet=False):
        if (session["status"], session["detail"]) == (status, detail):
            return
        previous = session["status"]
        if status != "waiting":
            session.pop("choices", None)
        session.update(status=status, detail=detail, since=time.time())
        head = self.t(TEXTS[status])
        self._log(session, {"text": head + (f": {detail}" if detail else ""), "status": status,
                            **({"head": head} if detail and status in ("working", "approval") else {})})
        if quiet or previous == status:
            return
        who, where = NAMES[session["agent"]], session["project"]
        target = {"agent": session["agent"], "id": session["id"]}
        if status == "approval" and self.config.get("notify_approval", True):
            self.notify(self.t("agents.who_is_waiting_for_permission", who=who), f"{where}: {detail}" if detail else where, who, sticky=True,
                        until="agents.attention", open=target, kind="attention", safe=where)
        elif status == "waiting" and self.config.get("notify_approval", True):
            self.notify(self.t("agents.who_is_waiting_for_your_answer", who=who), where, who, sticky=True, until="agents.attention", open=target,
                        kind="attention")
        elif status == "error":
            self.notify(self.t("agents.who_stopped_on_an_error", who=who), where, who, open=target, kind="error")
        elif status == "done" and previous == "working" and self.config.get("notify_done", True) and not self._replying(session):
            self.notify(self.t("agents.who_is_done", who=who), where, who, open=target, kind="done")

    def _replying(self, session):
        key = (session["agent"], session["id"])
        return any(p.get("reply") and p["key"] == key and not p["answer"].done() for p in getattr(self, "pending", {}).values())

    @staticmethod
    def _log(session, entry):
        session["log"] = (session.get("log", []) + [{"t": round(time.time()), **entry}])[-40:]

    def _edit(self, session, file, lines, by=None):
        added, removed, text, cut = edits.summary(lines)
        name = os.path.basename(file.replace("\\", "/").rstrip("/")) or file
        diff_id = uuid.uuid4().hex[:16]
        self.diffs[diff_id] = {"file": file, "diff": text, "truncated": cut}
        while len(self.diffs) > MAX_DIFFS:
            self.diffs.popitem(last=False)
        session.update(detail=f"{name} +{added} −{removed}", since=time.time())
        self._log(session, {"status": "edit", "text": name, "file": file[-300:], "add": added, "del": removed, "diff": diff_id,
                            **({"by": by} if by else {})})
        self._file(session, file, added, removed, diff_id)

    def _file(self, session, file, added, removed, diff_id, net=False):
        files = session.setdefault("files", {})
        key = file[-300:]
        old = files.pop(key, None) or {"add": 0, "del": 0, "n": 0}
        files[key] = {"name": os.path.basename(key.replace("\\", "/").rstrip("/")) or key, "diff": diff_id, "t": round(time.time()),
                      "add": added if net else old["add"] + added, "del": removed if net else old["del"] + removed,
                      "n": old["n"] + 1, **({"net": True} if net else {})}
        while len(files) > 200:
            self.diffs.pop(files.pop(next(iter(files)))["diff"], None)

    @staticmethod
    def _call(target, call_id, text, state):
        if not text:
            return
        calls = target.setdefault("calls", [])
        found = next((c for c in reversed(calls) if c["id"] == call_id and (call_id or c["state"] == "running")), None)
        if found:
            found["state"] = state
        elif state == "running":
            calls.append({"id": call_id, "text": text[:120], "state": state})
            del calls[:-5]

    @staticmethod
    def _activity(target):
        calls = target.get("calls") or []
        running = [c for c in calls if c["state"] == "running"]
        return (running or calls or [{"text": ""}])[-1]["text"][:90]

    def _sub(self, session, sub_id, kind, name="", prompt=""):
        subs = session.setdefault("subagents", {})
        sub = subs.get(sub_id)
        if sub is None:
            sub = subs[sub_id] = {"type": kind or "Agent", "name": name, "status": "working", "detail": "", "since": time.time()}
            self._log(session, {"status": "sub", "text": self.t("agents.subagent_started_name", name=name or sub["type"])})
            for old in sorted((k for k, v in subs.items() if v["status"] != "working"), key=lambda k: subs[k]["since"])[:max(0, len(subs) - 12)]:
                del subs[old]
        if prompt and not sub.get("prompt"):
            sub["prompt"] = " ".join(str(prompt).split())[:300]
        return sub

    def _sub_done(self, session, sub, message="", status="done"):
        if sub["status"] in ("done", "unknown"):
            return
        first = next((line.strip() for line in str(message or "").splitlines() if line.strip()), "")
        sub.update(status=status, since=time.time())
        if status == "done":
            sub["detail"] = first[:160]
            for call in sub.get("calls", []):
                if call["state"] == "running":
                    call["state"] = "done"
            self._log(session, {"status": "sub", "text": self.t("agents.subagent_done_name", name=sub["name"] or sub["type"])})

    def _stale_subs(self, s, now):
        """A subagent still marked working while it and its session are silent becomes unknown instead of hanging."""
        quiet = s["status"] in ("done", "ended", "idle", "error") or now - s.get("seen", s["since"]) > SILENT
        for sub in s.get("subagents", {}).values():
            if sub["status"] == "working" and now - sub["since"] > SILENT and quiet:
                self._sub_done(s, sub, status="unknown")

    def _scan(self, key):
        path = self.transcripts.get(key)
        if path and key[0] == "claude" and key not in self.scanning:
            self.scanning.add(key)
            asyncio.get_running_loop().create_task(self._scan_task(key, path))

    async def _scan_task(self, key, path):
        try:
            state = await asyncio.to_thread(conversation.scan, path, self.scans.get(path))
        except (OSError, ValueError):
            state = None
        finally:
            self.scanning.discard(key)
        s = self.sessions.get(key)
        if not state or not s:
            return
        self.scans[path] = state
        title = state.get("custom") or s.get("pname") or conversation.title_of(state)
        tokens = conversation.context(state.get("usage"), state.get("model"), s.get("window"))
        cost, relay = state.get("cost"), state.get("relay")
        changed = (title and title != s.get("title")) or (tokens and tokens != s.get("tokens")) or (
            cost and cost != s.get("cost")) or (relay and relay != s.get("relay")) or (
            state.get("totals") and state["totals"] != s.get("usage")) or (state.get("model") and state["model"] != s.get("model"))
        if state.get("model"):
            s["model"] = state["model"][:60]
        if state.get("totals"):
            s["usage"] = state["totals"]
        if title:
            s["title"] = title
        if tokens:
            s["tokens"] = tokens
        if cost:
            s["cost"] = cost
        if relay:
            s["relay"] = relay
        if changed:
            self._emit(soon=True)

    def _claude_sub(self, s, e, name):
        sub_id = e.get("agent_id")
        key = (s["agent"], s["id"])
        if not isinstance(sub_id, str) or not sub_id:
            args = e.get("tool_input")
            if name == "PreToolUse" and e.get("tool_name") in ("Agent", "Task") and isinstance(args, dict):
                self.briefs.setdefault(key, []).append((str(args.get("subagent_type") or ""), str(args.get("description") or "")[:120],
                                                        str(args.get("prompt") or "")[:300]))
                del self.briefs[key][:-8]
            return None
        kind = str(e.get("agent_type") or "")[:60]
        name_of, prompt = str(e.get("agent_name") or "")[:120], str(e.get("prompt") or "")
        if sub_id not in s.get("subagents", {}):
            briefs = self.briefs.get(key, [])
            brief = next((b for b in briefs if b[0] in (kind, "")), None)
            if brief:
                briefs.remove(brief)
                name_of, prompt = brief[1], brief[2]
        sub = self._sub(s, sub_id[:80], kind, name_of, prompt)
        sub["since"] = time.time()
        file = wsl_path(e.get("machine"), e.get("agent_transcript_path"))
        if not (isinstance(file, str) and file.endswith(".jsonl")) and key in self.transcripts:
            file = os.path.join(self.transcripts[key][:-6], "subagents", f"agent-{sub_id.removeprefix('agent-')}.jsonl")
        if isinstance(file, str) and file.endswith(".jsonl") and (sub.get("conv") or conversation.readable(file)):
            self.sub_files[(*key, sub_id[:80])] = file
            sub["conv"] = True
        if name == "SubagentStop":
            self._sub_done(s, sub, e.get("last_assistant_message"))
        elif e.get("tool_name") and name in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
            sub["status"] = "working"
            state = {"PreToolUse": "running", "PostToolUse": "done"}.get(name, "error")
            self._call(sub, str(e.get("tool_use_id") or ""), what(e), state)
            sub["detail"] = self._activity(sub)
        return sub

    async def dismiss(self, req):
        origin = req.headers.get("Origin")
        if origin and origin != f"http://{req.host}":
            raise web.HTTPForbidden()
        try:
            body = await req.json()
            key = (body["agent"], body["id"])
            if not all(isinstance(part, str) for part in key):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest()
        for pending in self.pending.values():
            if pending["key"] == key and not pending["answer"].done():
                pending["answer"].set_result(None)
        gone = self.sessions.pop(key, None)
        now = time.time()
        self.dismissed = {k: at for k, at in self.dismissed.items() if now - at < DISMISS_KEEP}
        self.dismissed[f"{key[0]}:{key[1]}"] = now
        write_json(self.dismissed_store, self.dismissed)
        for sub_key in [k for k in self.sub_files if k[:2] == key]:
            del self.sub_files[sub_key]
        for entry in (gone or {}).get("log", []):
            self.diffs.pop(entry.get("diff"), None)
        self._emit()
        return web.json_response({"ok": bool(gone)})


    async def _codex_read(self):
        self.codex_read_at = time.time()
        result = await codex_app.call("account/rateLimits/read")
        limits = result.get("rateLimits") or {}
        credits = limits.get("credits") or {}
        self._codex_limits({
            "plan_type": limits.get("planType"),
            "credits": {"has_credits": credits.get("hasCredits"), "unlimited": credits.get("unlimited"), "balance": credits.get("balance")},
            **{slot: {"used_percent": w["usedPercent"], "window_minutes": w.get("windowDurationMins"), "resets_at": w.get("resetsAt")}
               for slot in ("primary", "secondary") if isinstance(w := limits.get(slot), dict)},
        }, time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()))
        summary = result.get("rateLimitResetCredits") or {}
        self.codex_resets = [
            {"id": c["id"], "title": c.get("title"), "expires": c.get("expiresAt"), "granted": c.get("grantedAt")}
            for c in summary.get("credits") or [] if c.get("status") == "available" and isinstance(c.get("id"), str)
        ]
        self._emit(soon=True)

    async def codex_limits(self, req):
        async with self.codex_lock:
            try:
                await self._codex_read()
            except (OSError, RuntimeError, ValueError, asyncio.TimeoutError) as error:
                return web.json_response({"error": str(error)[:200]}, status=502)
        return web.json_response({"resets": self.codex_resets})

    async def codex_reset(self, req):
        origin = req.headers.get("Origin")
        if req.content_type != "application/json" or (origin and origin != f"http://{req.host}"):
            raise web.HTTPForbidden()
        try:
            credit = (await req.json())["credit"]
            if not isinstance(credit, str) or credit not in {c["id"] for c in self.codex_resets}:
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest()
        async with self.codex_lock:
            try:
                result = await codex_app.call("account/rateLimitResetCredit/consume",
                                              {"idempotencyKey": str(uuid.uuid4()), "creditId": credit})
                outcome = (result or {}).get("outcome") or "unknown"
                await self._codex_read()
            except (OSError, RuntimeError, ValueError, asyncio.TimeoutError) as error:
                return web.json_response({"error": str(error)[:200]}, status=502)
        return web.json_response({"outcome": outcome, "resets": self.codex_resets})

    async def subagent(self, req):
        _private(req)
        if req.get("commands") is False:
            raise web.HTTPForbidden()
        q = req.query
        key = (q.get("agent", ""), q.get("id", ""))
        path = self.sub_files.get((*key, q.get("sub", "")))
        if not path:
            raise web.HTTPNotFound()
        try:
            messages, cut = await asyncio.to_thread(conversation.read, path, self.sessions.get(key, {}).get("cwd", ""))
        except OSError:
            raise web.HTTPNotFound()
        return web.json_response({"messages": messages, "cut": cut})

    async def conversation(self, req):
        _private(req)
        if req.get("commands") is False:
            raise web.HTTPForbidden()
        key = (req.query.get("agent", ""), req.query.get("id", ""))
        session, path = self.sessions.get(key), self.transcripts.get(key)
        if not session or not (path or key[0] == "opencode"):
            raise web.HTTPNotFound()
        cwd = session.get("cwd", "")
        try:
            if key[0] == "opencode":
                found = await asyncio.to_thread(chats.opencode, key[1], cwd)
            elif key[0] == "copilot":
                found = await asyncio.to_thread(chats.copilot, path, cwd)
            elif key[0] == "gemini":
                found = await asyncio.to_thread(chats.gemini, path, cwd)
            else:
                messages, cut = await asyncio.to_thread(conversation.read, path, cwd, True)
                return web.json_response({"messages": messages, "cut": cut})
            if found is None:
                raise web.HTTPNotFound()
            messages, cut = conversation.shape(found)
        except (OSError, sqlite3.Error):
            raise web.HTTPNotFound()
        return web.json_response({"messages": messages, "cut": cut})

    async def diff(self, req):
        _private(req)
        found = self.diffs.get(req.query.get("id", ""))
        if not found:
            raise web.HTTPNotFound()
        return web.json_response(found)

    async def git(self, req):
        _private(req)
        key = (req.query.get("agent", ""), req.query.get("id", ""))
        s = self.sessions.get(key)
        if not s or not s.get("cwd") or not s.get("files") or s.get("remote") or s.get("machine"):
            raise web.HTTPNotFound()
        others = [o.get("cwd", "") for k, o in self.sessions.items() if k != key and o["status"] != "ended"]
        try:
            found = await asyncio.to_thread(git_check, s["cwd"], list(s["files"]), others)
        except (OSError, ValueError, subprocess.SubprocessError):
            found = None
        if not found:
            raise web.HTTPNotFound()
        return web.json_response(found)

    def _emit(self, soon=False):
        if soon and self.emit_timer:
            return
        if self.emit_timer:
            self.emit_timer.cancel()
            self.emit_timer = None
        if soon:
            try:
                self.emit_timer = asyncio.get_running_loop().call_later(EMIT_GAP, self._emit)
                return
            except RuntimeError:
                pass
        now = time.time()
        for key, s in list(self.sessions.items()):
            if now - s["since"] > KEEP and now - s.get("seen", 0) > KEEP:
                del self.sessions[key]
                self.scans.pop(self.transcripts.pop(key, ""), None)
                self.gemini_chats.pop(key, None)
            else:
                self._stale_subs(s, now)
                if s.get("compacting") and now - s["compacting"]["at"] > 900:
                    del s["compacting"]
        approvals = {}
        for pending in self.pending.values():
            if not pending["answer"].done():
                approvals.setdefault(pending["key"], []).append(pending["public"])
        sessions = []
        for key, session in self.sessions.items():
            requests = approvals.get(key)
            if not requests and not session.get("log"):
                continue
            if requests:
                asking = requests[0].get("kind") in ("question", "plan")
                session = {**session, "status": "waiting" if asking else "approval", "detail": requests[0]["tool"],
                           "approvals": [request["id"] for request in requests]}
            sessions.append(session)
        sessions.sort(key=lambda s: (ORDER.index(s["status"]), -s["since"]))
        state = {
            "sessions": [{**s, "since": round(s["since"]), "seen": round(s.get("seen", s["since"])), "talk": (s["agent"], s["id"]) in self.transcripts or (s["agent"] == "opencode" and bool(chats.opencode_db()))}
                         for s in sessions],
            "attention": sum(s["status"] in ("approval", "waiting") for s in sessions),
            "working": sum(s["status"] == "working" for s in sessions),
        }
        for name, usage in (("claude", self.claude_usage), ("codex", self.codex_usage[1]), ("gemini", self.gemini_usage)):
            windows = pace.windows(usage, now)
            if windows:
                self._quota_alerts(name, windows, now)
                state[name] = {**windows, **{k: usage[k] for k in ("plan", "credits", "stale") if usage.get(k)}}
                if name == "claude" and now - usage.get("at", 0) > USAGE_FRESH:
                    state[name]["stale"] = True
        resets = [c for c in self.codex_resets if not c["expires"] or c["expires"] > now]
        if resets:
            state.setdefault("codex", {})["resets"] = resets
        banked = [c for c in self.claude_usage.get("resets") or [] if not c["expires"] or c["expires"] > now]
        if banked:
            state.setdefault("claude", {})["resets"] = banked
        for name, found in (("claude", banked), ("codex", resets)):
            self._reset_alert(name, found, now)
        if self.config.get("account_usage", True):
            providers = self._providers(state, now)
            if providers:
                state["providers"] = providers
            if self.cost and self._wants_cost():
                state["cost"] = self.cost
        self.publish({r["id"]: r for requests in approvals.values() for r in requests}, part="approvals")
        self.resolved = {rid: r for rid, r in self.resolved.items() if now - r["at"] < RESOLVED_KEEP}
        self.publish(dict(self.resolved), part="resolved")
        self.publish(state)

    def stream_deck(self, w, wide, high):
        a, keys = self.host.state.get("agents") or {}, wide * high
        if w.get("type") == "agents.sessions":
            sessions = [x for x in a.get("sessions") or [] if w.get("only") in (None, "all") or x["agent"] == w["only"]]
            return {"faces": [{"t": "words", "text": x.get("title") or x.get("project") or "…", "top": NAMES.get(x["agent"], ""), "icon": SESSION_ICONS.get(x["status"]),
                               "fill": keyart.ALERT if x["status"] in ("approval", "waiting", "error") else None, "off": x["status"] in ("idle", "ended")}
                              for x in sessions[:keys]]} if sessions else keyart.away("bot")
        windows = lambda usage: [v for v in (usage or {}).values() if isinstance(v, dict) and isinstance(v.get("pct"), (int, float))]  # noqa: E731
        rows = [(f"{NAMES[agent]} {self.t(label)}", (a.get(agent) or {})[key]) for agent in ("claude", "codex")
                for key, label in (("five_hour", "agents.5_h"), ("seven_day", "agents.7_d")) if (a.get(agent) or {}).get(key)]
        rows += [(f"{NAMES['claude']} {v['label']}", v) for v in windows(a.get("claude")) if v.get("label")]
        tops = [("Gemini", a.get("gemini"))] + [(p.get("name") or pid, p.get("windows")) for pid, p in (a.get("providers") or {}).items()]
        rows += [(name, max(windows(usage), key=lambda v: v["pct"])) for name, usage in tops if windows(usage)]
        if not rows:
            return keyart.away("battery")
        if keys == 1:
            rows = [max(rows, key=lambda r: r[1]["pct"])]
        return {"faces": [{"t": "ring", "ratio": keyart.part(v["pct"] / 100), "text": str(round(v["pct"])), "foot": label,
                           "alert": v["pct"] >= 80 or (v.get("pace") or {}).get("state") == "over", "do": [{"do": "agents.refresh_usage"}]} for label, v in rows[:keys]]}

    def _providers(self, state, now):
        """Grok, Vibe, Z.ai, Ollama and CodexBar's providers, each with its live windows and their pace. A reading of
        DashHub's own (Claude, Codex, Gemini, or a provider read directly) wins over CodexBar's."""
        out = {}
        for pid, found in {**self.codexbar, **self.providers, **self.extra_usage}.items():
            if pid in state:
                continue
            windows = {}
            for key, w in found["windows"].items():
                if w.get("resets_at") and w["resets_at"] <= now:
                    continue
                found_pace = pace.pace(w["pct"], w.get("resets_at"), pace.span_of(key, w), now)
                windows[key] = {**w, "pace": found_pace} if found_pace else w
            money = any(found.get(k) is not None for k in ("prepaid_usd", "left_usd", "purchased_usd", "credits"))
            if windows or money:
                out[pid] = {**found, "windows": windows}
        return out

    def _wants_cost(self):
        return any(w.get("type") == "agents.usage" and w.get("cost") for w in tiles.every(getattr(self.host, "deck", None)))

    def redact(self, key, value):
        # View-only screens see that a request waits and until when, never the command, the paths, the plan or the answers.
        if key == "agents_approvals":
            return {rid: {**{k: r[k] for k in PUBLIC_FIELDS if k in r}, "detail": "", "cwd": "", "redacted": True,
                          "options": [{"id": o["id"], "label": o["label"]} for o in r.get("options", [])]}
                    for rid, r in value.items()}
        if key == "agents":
            return {**value, "sessions": [{**{k: v for k, v in session.items() if k not in PRIVATE_SESSION}, "private": True}
                                          for session in value.get("sessions", [])]}
        return value

    def hide_commands(self, key, value):
        if key == "agents_approvals" and isinstance(value, dict) and any(r.get("reply") for r in value.values()):
            # What Claude said is the conversation: a screen that may not see it gets the card without it.
            generic = self.t("agents.reply_prompt")
            return {rid: {**r, "detail": generic, "message": "", "questions": [{**q, "question": generic} for q in r.get("questions", [])]}
                    if r.get("reply") else r for rid, r in value.items()}
        if key != "agents" or not isinstance(value, dict):
            return value
        return {**value, "sessions": [_without_commands(session) for session in value.get("sessions", [])]}

    async def _away(self):
        """True when the PC has had no keyboard or mouse input for a minute or is locked. Unknown counts as away, so a
        PC whose idle time can't be read keeps sending requests to the Hub, as without the option."""
        try:
            if self.probe is None:
                from dashhub.activity_native import IdleProbe
                self.probe = IdleProbe()
            sample = await self.probe.read(threshold=AWAY_AFTER)
        except Exception:
            return True
        return bool(sample.locked) or sample.idle_seconds is None or sample.idle_seconds >= AWAY_AFTER

    async def _screen(self):
        clients = getattr(self.host, "clients", None)
        if clients is None:
            return True
        for _ in range(SCREEN_GRACE * 4):
            if clients:
                return True
            await asyncio.sleep(0.25)
        return bool(clients)

    async def _hand_back(self):
        if self.config.get("only_away", False) and not await self._away():
            return "present"
        if self.config.get("need_screen", True) and not await self._screen():
            return "no_screen"
        return None

    async def _wait(self, req, pending):
        """(decision, outcome) once the request is answered, expires or its hook goes away. Never a default yes."""
        answer = pending["answer"]
        while not answer.done():
            remaining = pending["expires"] - time.monotonic()
            closing = not req.transport or req.transport.is_closing()
            if remaining <= 0 or closing:
                return None, "disconnected" if closing else "expired"
            await asyncio.wait({answer}, timeout=min(remaining, 1))
        decision = answer.result()
        return decision, pending.get("outcome") or ("answered" if decision else "deferred")

    def _close(self, request_id, pending, outcome):
        self.resolved[request_id] = {"state": outcome, "at": time.time(), "app": pending["public"]["app"]}
        self.armed.pop(request_id, None)
        if self.pending.pop(request_id, None) is pending:
            key = pending["key"]
            s = self.sessions.get(key)
            # A hook killed by the agent means its dialog was denied or interrupted, and no later hook says so.
            if outcome == "disconnected" and not pending.get("reply") and s and s["status"] in ("approval", "waiting") and all(
                    p["key"] != key for p in self.pending.values()):
                self._set(s, "idle", quiet=True)
            self._emit()

    async def approval_hook(self, req):
        if req.remote not in LOCAL or req.headers.get("Origin"):
            raise web.HTTPForbidden()
        if req.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        try:
            event = await req.json()
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(event, dict) or event.get("hook_event_name") != "PermissionRequest":
            raise web.HTTPBadRequest()
        event.pop("remote", None)
        return await self._approval(req, req.match_info["name"].split("-")[0], event)

    async def _approval(self, req, agent, event):
        sid = event.get("session_id")
        if not isinstance(sid, str) or not sid or len(sid) > 200:
            raise web.HTTPBadRequest()
        if agent == "codex" and not self.config.get("codex", True):
            return web.json_response({})
        if agent == "cursor" and not self.config.get("cursor_approvals", False):
            return web.json_response({})
        if agent == "antigravity" and not self.config.get("antigravity_approvals", False):
            self.hooked.add(agent)
            self._event(agent, {**event, "hook_event_name": "PreToolUse"})
            return web.json_response({})
        self.hooked.add(agent)
        kind = approvals.kind_of(agent, event)
        info = ("", "") if kind else approvals.describe(agent, event)
        if not info or len(self.pending) >= 30:
            self._event(agent, event)
            return web.json_response({})
        why = await self._hand_back()
        if why:
            if why == "present":
                # At the PC: the agent asks in its own window, and the Hub only shows the session waiting.
                self._set(self._session(agent, sid), "approval", what(event), quiet=True)
                self._emit(soon=True)
            else:
                self._event(agent, event)
            return web.json_response({})
        tool, detail = info
        key = (agent, sid)
        session = self._session(agent, sid)
        self._origin(session, event)
        cwd = str(event.get("cwd") or "")[:2048]
        if cwd and session["project"] == "Session":
            session["project"] = project_of(cwd)
        extra = {}
        risky = not kind and self.config.get("confirm_risky", True) and approvals.risky(event)
        if kind == "question":
            extra["questions"] = approvals.questions(event)
            extra["other"] = bool(self.config.get("free_answer", True))
            tool, detail = self.t("agents.question"), extra["questions"][0]["question"]
            options, decisions = approvals.question_choices()
        elif kind == "plan":
            tool, extra["plan"] = self.t("agents.plan_ready"), event["tool_input"]["plan"][:20000]
            options, decisions = approvals.plan_choices(event)
        else:
            # A risky action never offers a lasting rule from the Hub: that is better made at the PC, where it can be read.
            options, decisions = approvals.choices(agent, event, rules=not risky)
        if risky:
            extra["risky"] = True
        self._set(session, "waiting" if kind else "approval", tool, quiet=True)
        request_id = uuid.uuid4().hex
        answer = asyncio.get_running_loop().create_future()
        pending = {
            "key": key, "answer": answer, "decisions": decisions, "transport": req.transport, "event": event, "agent": agent,
            "at": time.time(), "risky": risky,
            "expires": time.monotonic() + (ASK_TIMEOUT if kind else APPROVAL_TIMEOUT),
            "public": {"id": request_id, "kind": kind or "permission", "tool": tool, "detail": detail, "cwd": cwd,
                       "app": NAMES[agent], "project": session["project"], "options": options,
                       **({"machine": session["machine"]} if session.get("machine") else {}),
                       "since": round(time.time()), "expires": round(time.time() + (ASK_TIMEOUT if kind else APPROVAL_TIMEOUT)), **extra},
        }
        self.pending[request_id] = pending
        outcome = "disconnected"
        try:
            self._emit()
            if self.config.get("notify_approval", True):
                title = "agents.who_is_waiting_for_your_answer" if kind else "agents.who_is_waiting_for_permission"
                self.notify(self.t(title, who=NAMES[agent]), f"{session['project']} · {tool}",
                            NAMES[agent], sticky=True, approval_id=request_id, open={"agent": agent, "id": sid}, kind="attention")
            decision, outcome = await self._wait(req, pending)
            return web.json_response({"hookSpecificOutput": {
                "hookEventName": "PermissionRequest", "decision": decision,
            }} if decision else {})
        finally:
            self._close(request_id, pending, outcome)

    async def reply_hook(self, req):
        """Claude Code's waiting Stop hook: with "Reply to Claude Code" on, the end of a turn becomes a card with a text
        field. A typed reply goes back as {"decision": "block", "reason": text}, which Claude Code takes as its next
        instruction. Done, no screen, the time running out or the session going on in the terminal end the turn as usual.
        stop_hook_active (Claude already went on once after a Stop hook) is not a reason to stay quiet here: every
        continuation needs a person to type it, so this can never loop by itself."""
        if req.remote not in LOCAL or req.headers.get("Origin"):
            raise web.HTTPForbidden()
        if req.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        try:
            event = await req.json()
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(event, dict) or event.get("hook_event_name") != "Stop":
            raise web.HTTPBadRequest()
        sid = event.get("session_id")
        if not isinstance(sid, str) or not sid or len(sid) > 200:
            raise web.HTTPBadRequest()
        if (not self.config.get("reply_on_stop", False) or str(event.get("entrypoint") or "").startswith("sdk")
                or len(self.pending) >= 30 or await self._hand_back()):
            return web.json_response({})
        self.hooked.add("claude")
        key = ("claude", sid)
        session = self._session("claude", sid)
        cwd = str(event.get("cwd") or "")[:2048]
        if cwd and session["project"] == "Session":
            session["project"] = project_of(cwd)
        said = str(event.get("last_assistant_message") or "").strip()
        said = said[:3000] + "…" if len(said) > 3000 else said
        prompt = self.t("agents.reply_prompt")
        first = next((line.strip() for line in said.splitlines() if line.strip()), "")
        request_id = uuid.uuid4().hex
        tool = self.t("agents.who_finished_reply", who=NAMES["claude"])
        pending = {
            "key": key, "answer": asyncio.get_running_loop().create_future(), "decisions": {"done": None}, "reply": True,
            "transport": req.transport, "event": event, "agent": "claude", "at": time.time(),
            "expires": time.monotonic() + REPLY_TIMEOUT,
            "public": {"id": request_id, "kind": "question", "reply": True, "tool": tool,
                       "detail": (first[:197] + "…" if len(first) > 200 else first) or prompt, "cwd": cwd, "app": NAMES["claude"],
                       "project": session["project"], "message": said, "other": True,
                       "questions": [{"question": said or prompt, "header": "", "options": [], "multiSelect": False}],
                       "options": [{"id": "done", "label": self.t("agents.done_no_reply")}],
                       "since": round(time.time()), "expires": round(time.time() + REPLY_TIMEOUT)},
        }
        self.pending[request_id] = pending
        outcome = "disconnected"
        try:
            self._emit()
            if self.config.get("notify_done", True):
                self.notify(tool, session["project"], NAMES["claude"], sticky=True, approval_id=request_id,
                            open={"agent": "claude", "id": sid}, kind="done")
            decision, outcome = await self._wait(req, pending)
            return web.json_response({"decision": "block", "reason": decision} if decision else {})
        finally:
            self._close(request_id, pending, outcome)

    async def remote_hook(self, req):
        """A Claude Code (or compatible) session on another PC of the network, sent by its HTTP hooks. The network layer only
        lets through a request that carries the key of a PC added in the AI agents settings, and names that PC here."""
        pc = req.get("agent_pc")
        if not pc or req.content_type != "application/json":
            raise web.HTTPForbidden()
        agent = req.query.get("agent", "claude")
        if agent not in REMOTE_AGENTS:
            raise web.HTTPBadRequest()
        try:
            event = await req.json()
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(event, dict):
            raise web.HTTPBadRequest()
        for private in ("transcript_path", "agent_transcript_path", "config_dir", "tool_response"):
            event.pop(private, None)
        event.update(machine=pc, remote=True)
        if agent == "grok":
            event = relay_normalize(event)
        self.hooked.add(agent)
        if event.get("hook_event_name") == "PermissionRequest" and agent in APPROVERS:
            return await self._approval(req, agent, event)
        self._event(agent, event)
        return web.json_response({})

    def remote_key(self, given):
        digest = hashlib.sha256(given.encode()).hexdigest()
        for pc in self.remote_pcs.values():
            if hmac.compare_digest(digest, pc.get("hash", "")):
                return pc["name"]
        return None

    def remote_list(self):
        return [{"id": pid, "name": pc["name"], "added": pc.get("added", 0)} for pid, pc in self.remote_pcs.items()]

    def remote_add(self, name, address):
        name = " ".join(str(name).split())[:40]
        if not name or len(self.remote_pcs) >= 20:
            raise ValueError(self.t("agents.name_the_pc"))
        key = secrets.token_urlsafe(32)
        pid = uuid.uuid4().hex[:12]
        self.remote_pcs[pid] = {"name": name, "hash": hashlib.sha256(key.encode()).hexdigest(), "added": int(time.time())}
        write_json(self.remote_store, self.remote_pcs)
        return {"id": pid, "name": name, "settings": remote_settings(address, key)}

    def remote_remove(self, pid):
        if self.remote_pcs.pop(pid, None) is not None:
            write_json(self.remote_store, self.remote_pcs)

    def _arm(self, request_id, pending, who):
        """First tap on Allow for a risky action: the button asks for a second tap from the same screen."""
        self.armed[request_id] = (who, time.monotonic() + CONFIRM_WINDOW)
        pending.setdefault("labels", {o["id"]: o["label"] for o in pending["public"]["options"]})
        pending["public"]["options"] = [{**o, "label": self.t("agents.tap_again_to_allow")} if o["id"] == "allow" else o
                                        for o in pending["public"]["options"]]
        self._emit()
        try:
            asyncio.get_running_loop().call_later(CONFIRM_WINDOW, self._disarm, request_id, pending)
        except RuntimeError:
            pass

    def _disarm(self, request_id, pending):
        armed = self.armed.get(request_id)
        if armed and time.monotonic() < armed[1]:
            return
        self.armed.pop(request_id, None)
        labels = pending.get("labels") or {}
        pending["public"]["options"] = [{**o, "label": labels.get(o["id"], o["label"])} for o in pending["public"]["options"]]
        if request_id in self.pending:
            self._emit()

    async def decide(self, req):
        if req.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        origin = req.headers.get("Origin")
        if origin and origin != f"http://{req.host}":
            raise web.HTTPForbidden()
        try:
            body = await req.json()
            request_id, choice = body["id"], body["choice"]
            if not isinstance(request_id, str) or not isinstance(choice, str):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest(text=self.t("agents.invalid_answer"))
        pending = self.pending.get(request_id)
        if not pending or pending["answer"].done() or time.monotonic() >= pending["expires"] or (
            pending["transport"] is None or pending["transport"].is_closing()
        ):
            raise web.HTTPConflict(text=self.t("agents.this_request_is_no_longer_pending"))
        kind = pending["public"]["kind"]
        if pending.get("reply"):
            decision = self._reply_text(choice, body)
            pending["outcome"] = "answered"
        elif kind == "question" and choice == "answer":
            try:
                decision = approvals.answer(pending["agent"], pending["event"], pending["public"]["questions"], body.get("answers"))
            except ValueError:
                raise web.HTTPBadRequest(text=self.t("agents.invalid_answer"))
        elif choice in pending["decisions"]:
            decision = pending["decisions"][choice]
            if kind == "plan" and choice == "changes":
                message = body.get("message")
                if not isinstance(message, str) or not message.strip():
                    raise web.HTTPBadRequest(text=self.t("agents.say_what_to_change"))
                decision = {**decision, "message": message.strip()[:4000]}
            if pending.get("risky") and choice == "allow":
                armed = self.armed.get(request_id)
                if not armed or armed[0] != (req.remote or "") or time.monotonic() >= armed[1]:
                    self._arm(request_id, pending, req.remote or "")
                    return web.json_response({"ok": True, "confirm": True})
        else:
            raise web.HTTPBadRequest(text=self.t("agents.this_option_isnt_available"))
        pending["answer"].set_result(decision)
        session = self.sessions.get(pending["key"])
        if session and (session["status"] in ("approval", "waiting") or pending.get("reply") and decision) and choice not in ("defer", "done"):
            self._set(session, "working", quiet=True)
        self._emit()
        return web.json_response({"ok": True})

    def _reply_text(self, choice, body):
        if choice == "done":
            return None
        if choice == "reply":
            text = body.get("message")
        elif choice == "answer" and isinstance(body.get("answers"), dict) and len(body["answers"]) == 1:
            given = next(iter(body["answers"].values()))
            text = given.get("other") if isinstance(given, dict) else None
        else:
            raise web.HTTPBadRequest(text=self.t("agents.this_option_isnt_available"))
        if not isinstance(text, str) or not text.strip():
            raise web.HTTPBadRequest(text=self.t("agents.type_a_reply"))
        return text.strip()[:4000]

    def _session(self, agent, sid):
        return self.sessions.setdefault((agent, sid), {
            "id": sid, "agent": agent, "project": "Session", "status": "idle", "detail": "", "since": time.time(),
        })


    def _activity_marker(self, kind, session, event_id, at=None, **counts):
        observe = getattr(self.host, "activity_agent_marker", None)
        if not observe or not isinstance(event_id, str) or not event_id:
            return
        now = time.time()
        at = now if at is None else at
        if not math.isfinite(at) or at > now + 1:
            return
        try:
            observe(kind, session["agent"], session["id"], session["project"], event_id, min(at, now), **counts)
        except Exception:
            # Analytics must never disrupt a permission prompt or the Agents widgets.
            return

    async def agent_hook(self, req):
        if req.remote not in LOCAL or req.headers.get("Origin"):
            raise web.HTTPForbidden()
        try:
            event = await req.json()
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(event, dict):
            raise web.HTTPBadRequest()
        agent = req.match_info["name"]
        self.hooked.add(agent)
        self._event(agent, event)
        return web.json_response({"ok": True})

    def _event(self, agent, e):
        sid, name = e.get("session_id"), e.get("hook_event_name")
        if not isinstance(sid, str) or not sid or len(sid) > 2048 or not name:
            return
        if str(e.get("entrypoint") or "").startswith("sdk"):
            return
        key = (agent, sid)
        if name == "SessionEnd":
            self._settle(key, outcome="disconnected")
            self._settle(key, outcome="disconnected", replies=True)
            ended = self.sessions.get(key)
            self.briefs.pop(key, None)
            if ended and ended.get("log"):
                for sub in ended.get("subagents", {}).values():
                    self._sub_done(ended, sub, status="unknown")
                self._set(ended, "ended", quiet=True)
            else:
                self.sessions.pop(key, None)
            return self._emit(soon=True)
        if name in TURN_EVENTS or name in TOOL_DONE:
            self._settle(key, str(e.get("agent_id") or ""), e if name in TOOL_DONE else None, prompt=e.get("prompt_id"),
                         same=name != "UserPromptSubmit")
        if name in ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure") and not e.get("agent_id"):
            # The session went on in the terminal. A late async hook of the turn that just ended is not that, hence the second.
            self._settle(key, before=time.time() - 1, replies=True)
        s = self._session(agent, sid)
        s["seen"] = time.time()
        self._origin(s, e)
        if name in ("Stop", "StopFailure", "UserPromptSubmit") or (agent == "gemini" and name in ("PreToolUse", "PostToolUse")):
            s.pop("compacting", None)
        if isinstance(e.get("cwd"), str) and e["cwd"] and not e.get("agent_id"):
            s["cwd"] = e["cwd"][:2048]
            if s["project"] == "Session":
                s["project"] = project_of(e["cwd"])
        named = e.get("session_title") if not e.get("agent_id") else None
        if isinstance(named, str) and named.strip() and not s.get("pname"):
            s["title"] = " ".join(named.split())[:120]
        path = wsl_path(e.get("machine"), e.get("transcript_path"))
        if isinstance(path, str) and path.endswith((".jsonl", ".json")) and len(path) < 1024 and not s.get("remote"):
            self.transcripts[key] = path
        self._scan(key)
        if name in ("SessionUpdate", "SessionDiff"):
            return self._update(s, e)
        sub = self._claude_sub(s, e, name)
        if name in ("SubagentStart", "SubagentStop"):
            return self._emit(soon=True)
        if not sub:
            self._details(s, e, name)
        status = CLAUDE_EVENTS.get(name)
        detail = ""
        if name == "PermissionRequest":
            detail = what(e)
        elif name in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
            if name == "PostToolUse" and str(e.get("tool_name") or "").endswith("ccd_turn__wrap_up") and not sub:
                # The app shows this question after the turn stops, so Stop turns it into a wait.
                s["ask"] = approvals.end_of_turn(e.get("tool_input"))
            if sub:
                detail = f"{sub['name'] or sub['type']}: {sub['detail']}"[:90]
            else:
                state = {"PreToolUse": "running", "PostToolUse": "done"}.get(name, "error")
                self._call(s, str(e.get("tool_use_id") or ""), what(e), state)
                detail = self._activity(s)
        elif name == "Notification":
            kind = e.get("notification_type")
            if kind in ("permission_prompt", "ToolPermission", "approval_requested"):
                status = "approval"
                detail = s["detail"] if s["status"] == "approval" else str(e.get("message") or e.get("tool_name") or "")[:90]
            elif kind in WAITING_NOTES:
                status, detail = "waiting", str(e.get("message") or "")[:90] if kind == "question_asked" else ""
            elif kind == "idle_prompt" and s["status"] == "working":
                status = "waiting"
            elif kind in ("turn_completed", "agent_completed"):
                status = "done"
            elif kind == "turn_failed":
                status = "error"
        elif name == "PreCompact":
            s["compacting"] = {"trigger": str(e.get("trigger") or "auto")[:12], "at": time.time()}
            detail = self.t("agents.compacting")
        elif name == "PostCompact":
            s.pop("compacting", None)
        elif name == "UserPromptSubmit":
            s.pop("ask", None)
        elif name == "Stop" and s.get("ask"):
            asked = s.pop("ask")
            status, detail, s["choices"] = "waiting", asked["text"], asked["choices"]
        elif name == "StopFailure" and e.get("error") in STOP_ERRORS:
            detail = self.t(STOP_ERRORS[e["error"]])
        if name == "Stop" and not sub:
            tasks = e.get("background_tasks")
            running = sum(1 for task in tasks[:50] if isinstance(task, dict) and task.get("status") in ("running", "pending")) \
                if isinstance(tasks, list) else 0
            if running:
                s["background"] = running
            else:
                s.pop("background", None)
        changes = edits.from_tool(e.get("tool_input"), e.get("tool_response")) if name == "PostToolUse" else []
        if status and not changes:
            self._set(s, status, detail)
        for file, lines in changes:
            s["status"] = "working"
            self._edit(s, file, lines, by=sub and (sub["name"] or sub["type"]))
        if status or changes:
            self._emit(soon=status not in ("approval", "waiting"))
        if getattr(self.host, "activity_agent_marker", None):
            if name == "UserPromptSubmit" and not sub:
                self._activity_marker("task", s, e.get("prompt_id"))
            if name == "PostToolUse" and changes:
                counts = _activity_hunks(e.get("tool_response"))
                tool = str(e.get("tool_name") or "").lower()
                if counts is None and agent == "claude" and tools.ALIASES.get(tool) in ("Edit", "MultiEdit", "Write"):
                    counts = {"edits": len(changes)}
                if counts:
                    self._activity_marker("edit", s, e.get("tool_use_id"), **counts)

    def _origin(self, s, e):
        machine = e.get("machine")
        if isinstance(machine, str) and machine.strip():
            s["machine"] = machine.strip()[:60]
        if e.get("remote"):
            s["remote"] = True
        folder = e.get("config_dir")
        if isinstance(folder, str) and folder and s["agent"] in ("claude", "codex"):
            s["account"] = self._account_label(s["agent"], folder)

    def _account_label(self, agent, folder):
        if (agent, folder) not in self.labels:
            if len(self.labels) > 50:
                self.labels.clear()
            self.labels[(agent, folder)] = self._label_of(agent, folder)
        return self.labels[(agent, folder)]

    @staticmethod
    def _label_of(agent, folder):
        try:
            mine = Path(folder).expanduser().resolve()
            homes = install.claude_homes() if agent == "claude" else install.codex_homes()
        except OSError:
            return None
        if not homes or mine == homes[0].resolve():
            return None
        name = mine.name.lstrip(".")
        for prefix in ("claude-", "codex-"):
            name = name.removeprefix(prefix)
        return name[:30] or None

    @staticmethod
    def _details(s, e, name):
        now = round(time.time())
        tool = str(e.get("tool_name") or "")
        if name == "UserPromptSubmit" or (name == "PreToolUse" and "took" in s.get("turn", {"took": 0})):
            s["turn"] = {"at": now}
            if name == "UserPromptSubmit":
                s.pop("tests", None)
        if name in ("Stop", "StopFailure") and s.get("turn") and "took" not in s["turn"]:
            s["turn"]["took"] = max(0, now - s["turn"]["at"])
        if name in ("Stop", "StopFailure", "SessionStart"):
            s.pop("doing", None)
        if name == "PreToolUse" and tool:
            s["tool"] = tool[:60]
            command = (e.get("tool_input") or {}).get("command") if isinstance(e.get("tool_input"), dict) else None
            doing = ("reading" if tool.lower() in READING else "searching" if tool.lower() in SEARCHING
                     else "testing" if isinstance(command, str) and TEST_COMMAND.search(command) else None)
            if doing:
                s["doing"] = doing
            else:
                s.pop("doing", None)
        if name in ("PostToolUse", "PostToolUseFailure") and e.get("tests") in ("ok", "fail"):
            s["tests"] = {"ok": e["tests"] == "ok", "at": now}
            s.pop("doing", None)

    def _update(self, s, e):
        if isinstance(e.get("title"), str) and e["title"].strip():
            s["title"] = e["title"].strip()[:120]
        tokens = e.get("tokens") if isinstance(e.get("tokens"), dict) else None
        if tokens:
            cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
            s["tokens"] = conversation.context({"input_tokens": tokens.get("input"), "cache_read_input_tokens": cache.get("read"),
                                                "cache_creation_input_tokens": cache.get("write")}, str(e.get("model") or ""))
        if isinstance(e.get("cost"), (int, float)):
            s["cost"] = round(float(e["cost"]), 4)
        for change in (e.get("files") if isinstance(e.get("files"), list) else [])[:200]:
            if not isinstance(change, dict) or not isinstance(change.get("file"), str):
                continue
            text = next((change[k] for k in ("unifiedDiff", "diff", "patch") if isinstance(change.get(k), str)), "")
            lines = text.splitlines()
            lines = lines[next((i for i, x in enumerate(lines) if x.startswith("@@")), len(lines)):]
            added, removed, body, cut = edits.summary(lines)
            diff_id = uuid.uuid4().hex[:16]
            self.diffs[diff_id] = {"file": change["file"], "diff": body, "truncated": cut}
            self._file(s, change["file"], int(change.get("additions") or added), int(change.get("deletions") or removed), diff_id, net=True)
        while len(self.diffs) > MAX_DIFFS:
            self.diffs.popitem(last=False)
        self._emit(soon=True)

    async def claude_statusline(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        try:
            body = await req.json()
            limits = body.get("rate_limits") or {}
        except (ValueError, AttributeError):
            raise web.HTTPBadRequest()
        if isinstance(body.get("version"), str):
            self.claude_version = body["version"][:20]
        s = self.sessions.get(("claude", str(body.get("session_id") or "")))
        window = body.get("context_window") if isinstance(body.get("context_window"), dict) else {}
        cost = body.get("cost") if isinstance(body.get("cost"), dict) else {}
        if s and isinstance(window.get("context_window_size"), int):
            s["window"] = window["context_window_size"]
            state = self.scans.get(self.transcripts.get(("claude", s["id"])), {})
            s["tokens"] = conversation.context(state.get("usage"), state.get("model"), s["window"]) or s.get("tokens")
        if s and isinstance(cost.get("total_cost_usd"), (int, float)):
            s["cost"] = round(float(cost["total_cost_usd"]), 4)
        usage = {}
        for window, w in (limits.items() if isinstance(limits, dict) else ()):
            if isinstance(w, dict) and "used_percentage" in w and w.get("resets_at"):
                usage[window] = {"pct": round(float(w["used_percentage"])), "resets_at": int(w.get("resets_at") or 0)}
        named = body.get("session_name")
        if s and isinstance(named, str) and named.strip() and not s.get("pname"):
            s["title"] = " ".join(named.split())[:120]
        tree = body.get("worktree") if isinstance(body.get("worktree"), dict) else {}
        if s and isinstance(tree.get("branch"), str) and tree["branch"]:
            s["branch"] = tree["branch"][:80]
        pr = body.get("pr") if isinstance(body.get("pr"), dict) else {}
        if s and isinstance(pr.get("number"), int) and isinstance(pr.get("url"), str) and pr["url"].startswith("https://"):
            s["pr"] = {"number": pr["number"], "url": pr["url"][:300], **({"state": str(pr["review_state"])[:20]} if pr.get("review_state") else {})}
        label = self._account_label("claude", body["config_dir"]) if isinstance(body.get("config_dir"), str) else None
        if usage and label:
            pid = f"claude:{label}"
            self.extra_usage[pid] = {**self.extra_usage.get(pid, {"name": f"{NAMES['claude']} · {label}", "plan": None}),
                                     "windows": {**self.extra_usage.get(pid, {}).get("windows", {}), **usage}, "stale": False,
                                     "at": int(time.time())}
            self._emit(soon=True)
        elif usage:
            self.claude_usage = {**self.claude_usage, **usage, "stale": False, "at": int(time.time())}
            write_json(self.store, self.claude_usage)
            self._emit(soon=True)
        return web.json_response({"ok": True})


    def _codex_paths(self, home, now):
        root = os.path.join(home, "sessions")
        if self.codex_usage[1] is None or now - self.codex_swept >= CODEX_SWEEP:
            self.codex_swept = now
            return glob.glob(os.path.join(root, "*", "*", "*", "rollout-*.jsonl"))
        days = {time.strftime("%Y%m%d", time.localtime(now + n * 86400)) for n in range(-CODEX_RECENT_DAYS, 2)}
        found = {p for day in days for p in glob.glob(os.path.join(root, day[:4], day[4:6], day[6:], "rollout-*.jsonl"))}
        return sorted(found | {p for p in self.files if p.startswith(root)})

    def _codex_scan(self, home):
        now = time.time()
        paths, reads = self._codex_paths(home, now), []
        for path in paths:
            try:
                mtime, size = os.path.getmtime(path), os.path.getsize(path)
            except OSError:
                continue
            if now - mtime > 12 * 3600:
                continue
            first = path not in self.files
            offset = self.files.get(path, max(0, size - 400_000))
            if size < offset:
                offset = 0
            if size == offset:
                continue
            with open(path, "rb") as f:
                f.seek(offset)
                chunk = f.read()
            end = chunk.rfind(b"\n") + 1
            self.files[path] = offset + end
            lines = chunk[:end].split(b"\n")
            if first and offset:
                lines = lines[1:]
            reads.append((path, mtime, first, lines))
        return paths, reads

    def _codex(self, home, paths, reads):
        now = time.time()
        if self.codex_usage[1] is None and paths:
            for path in sorted(paths, key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0)[-6:]:
                self._codex_last_limits(path)
        for path, mtime, first, lines in reads:
            filename = os.path.basename(path).removesuffix(".jsonl")
            match = CODEX_ID.search(filename)
            key = ("codex", match.group().lower() if match else filename)
            parent = self._codex_parent(path)
            sub = None
            if parent:
                key = ("codex", parent["id"])
            else:
                self.transcripts[key] = path
            s = self.sessions.get(key) or {"id": key[1], "agent": "codex", "project": "Codex", "status": "idle", "detail": "", "since": mtime}
            if parent:
                sub = self._sub(s, filename[-36:], parent["type"], parent["name"])
                sub["conv"] = True
                self.sub_files[(*key, filename[-36:])] = path
            seen = 0
            for raw in lines:
                if not raw.strip():
                    continue
                try:
                    o = json.loads(raw)
                except ValueError:
                    continue
                payload = o.get("payload") if isinstance(o.get("payload"), dict) else {}
                kind = payload.get("type") or ""
                stamp, limited = max(stamp_of(o.get("timestamp")), 1), False
                if isinstance(payload.get("cwd"), str) and payload["cwd"] and not parent:
                    s["project"], s["cwd"] = project_of(payload["cwd"]), payload["cwd"][:2048]
                if o.get("type") == "turn_context" and not parent:
                    s.update({k: str(payload[k])[:60] for k in ("model", "effort") if isinstance(payload.get(k), str) and payload[k]})
                target = sub or s
                if not parent and o.get("type") == "response_item" and kind in ("custom_tool_call", "function_call", "local_shell_call"):
                    s["tool"] = str(payload.get("name") or "shell")[:60]
                if o.get("type") == "response_item" and kind in ("custom_tool_call", "function_call", "local_shell_call"):
                    patch = edits.patch_text(payload.get("input") or payload.get("arguments"))
                    for file, change in edits.from_patch(patch) if patch else []:
                        seen = max(seen, stamp)
                        self._edit(s, file, change, by=sub and (sub["name"] or sub["type"]))
                    text = tools.line(payload.get("name") or "shell", payload.get("arguments") or payload.get("input")
                                      or payload.get("action"), s.get("cwd", ""))
                    self._call(target, str(payload.get("call_id") or ""), text, "running")
                    if not parent and (str(payload.get("name") or "").startswith("request_user_input")
                                       or "tools.request_user_input" in str(payload.get("input") or "")):
                        s["asked"] = True
                        question = approvals.codex_question(payload.get("arguments") or payload.get("input"))
                        if question:
                            seen = max(seen, stamp)
                            s["question_call"] = str(payload.get("call_id") or "")
                            self._set(s, "waiting", question["text"], quiet=first)
                            s["choices"] = question["choices"]
                elif o.get("type") == "response_item" and kind in ("function_call_output", "custom_tool_call_output"):
                    failed = conversation.codex_output(payload.get("output"))[1]
                    self._call(target, str(payload.get("call_id") or ""), "-", "error" if failed else "done")
                    if not parent and s.get("question_call") and s["question_call"] == str(payload.get("call_id") or ""):
                        s.pop("question_call")
                        s.pop("asked", None)
                        if s["status"] == "waiting":
                            self._set(s, "working", quiet=True)
                elif o.get("type") == "response_item" and kind == "message" and payload.get("role") == "user":
                    text = "".join(str(c.get("text", "")) for c in payload.get("content") or [] if isinstance(c, dict))
                    if text.lstrip().startswith("<subagent_notification>"):
                        self._codex_notice(s, text)
                if (kind in CODEX_ACTIVE and not parent and s["status"] in ("approval", "waiting")
                        and stamp_of(o.get("timestamp")) > s["since"]):
                    self._set(s, "working", quiet=True)
                if o.get("type") != "event_msg":
                    continue
                if getattr(self.host, "activity_agent_marker", None):
                    if kind in ("task_started", "turn_started") and not parent:
                        self._activity_marker("task", s, payload.get("turn_id"), stamp_of(o.get("timestamp")))
                    elif kind == "patch_apply_end" and (counts := _activity_patch(payload)):
                        self._activity_marker("edit", s, payload.get("call_id"), stamp_of(o.get("timestamp")), **counts)
                if kind in ("collab_agent_spawn_end", "collab_close_end") and not parent:
                    seen = max(seen, stamp)
                    self._codex_collab(s, kind, payload)
                    continue
                if kind == "token_count" and payload.get("rate_limits"):
                    self._codex_limits(payload["rate_limits"], o.get("timestamp") or "")
                info = payload.get("info") if kind == "token_count" and isinstance(payload.get("info"), dict) else {}
                last = info.get("last_token_usage") if isinstance(info.get("last_token_usage"), dict) else {}
                if last.get("total_tokens") and info.get("model_context_window") and not parent:
                    size, used = int(info["model_context_window"]), int(last["total_tokens"])
                    s["tokens"] = {"used": used, "size": size, "pct": min(100, round(used * 100 / size))}
                total = info.get("total_token_usage") if isinstance(info.get("total_token_usage"), dict) else None
                if total and not parent:
                    s["usage"] = {short: int(total.get(name) or 0) for name, short in (
                        ("input_tokens", "in"), ("output_tokens", "out"), ("cached_input_tokens", "cache_read"),
                        ("reasoning_output_tokens", "reasoning"))}
                if not parent and kind in ("task_started", "task_complete", "turn_aborted") and (at := stamp_of(o.get("timestamp"))) > 0:
                    if kind == "task_started":
                        s["turn"] = {"at": round(at)}
                    elif s.get("turn") and "took" not in s["turn"]:
                        s["turn"]["took"] = max(0, round(at - s["turn"]["at"]))
                if sub and kind in ("task_started", "task_complete", "turn_aborted"):
                    seen = max(seen, stamp)
                    if kind == "task_started":
                        sub.update(status="working", since=time.time())
                    else:
                        self._sub_done(s, sub, payload.get("last_agent_message"))
                    continue
                status = {"task_started": "working", "task_complete": "done", "turn_aborted": "idle"}.get(kind)
                if status:
                    self._settle(key, before=stamp_of(o.get("timestamp")))
                    asked = s.pop("asked", False)
                    error = payload.get("error") if isinstance(payload.get("error"), dict) else {}
                    limited = kind == "task_complete" and error.get("codex_error_info") == "usage_limit_exceeded"
                    if limited:
                        status = "done"
                    elif kind == "task_complete" and payload.get("error"):
                        status = "error"
                    elif kind == "task_complete" and asked:
                        status = "waiting"
                if "approval" in kind:
                    status = "approval"
                elif kind in ("error", "stream_error"):
                    status = "error"
                if status:
                    seen = max(seen, stamp)
                    detail = str(payload.get("command") or "")[:90] if status == "approval" else ""
                    if status == "done" and limited:
                        detail = self.t("agents.usage_limit_reached")
                    self._set(s, status, detail, quiet=first or limited)
            if sub and sub["status"] == "working":
                sub["detail"] = self._activity(sub)
            elif not sub and s["status"] == "working" and s.get("calls"):
                s["detail"] = self._activity(s)
            s["seen"] = max(s.get("seen", 0), mtime)
            # A dismissed session comes back only for activity after the dismissal, not for a rollout Codex reopened or reread after a restart.
            if seen > self.dismissed.get(f"codex:{key[1]}", 0) or key in self.sessions:
                if s["project"] == "Codex":
                    s["project"] = self._codex_project(path)
                if first:
                    s["since"] = mtime
                if not parent and key[1] not in self.codex_firsts:
                    self.codex_firsts[key[1]] = self._codex_first(path)
                self.sessions[key] = s
        titles = self._codex_names(home)
        for (agent, sid), s in self.sessions.items():
            if agent == "codex" and (titles.get(sid) or self.codex_firsts.get(sid)):
                s["title"] = titles.get(sid) or self.codex_firsts[sid]
        for (agent, _), s in self.sessions.items():
            if agent == "codex" and s["status"] == "working" and now - s["since"] > 600:
                s["status"] = "idle"

    @staticmethod
    def _codex_project(path):
        try:
            with open(path, "rb") as f:
                head = f.read(8192).decode("utf-8", "replace")
            match = re.search(r'"cwd":"((?:[^"\\]|\\.)*)"', head)
            return project_of(json.loads(f'"{match.group(1)}"')) if match else "Codex"
        except (OSError, ValueError):
            return "Codex"

    def _codex_names(self, home):
        index = os.path.join(home, "session_index.jsonl")
        try:
            mtime = os.path.getmtime(index)
        except OSError:
            return {}
        if mtime != self.codex_titles[0]:
            names = {}
            with open(index, "rb") as f:
                for raw in f:
                    try:
                        o = json.loads(raw)
                        if o.get("thread_name"):
                            names[str(o["id"]).lower()] = str(o["thread_name"])[:120]
                    except (ValueError, AttributeError, KeyError):
                        continue
            self.codex_titles = (mtime, names)
        return self.codex_titles[1]

    def _codex_parent(self, path):
        if path not in self.codex_parents:
            found = None
            try:
                with open(path, "rb") as f:
                    head = f.readline(1 << 20).decode("utf-8", "replace")
                meta = json.loads(head).get("payload") or {}
                source = meta.get("source") if isinstance(meta.get("source"), dict) else {}
                sub = source.get("subagent") if isinstance(source.get("subagent"), dict) else {}
                spawn = sub.get("thread_spawn") if isinstance(sub.get("thread_spawn"), dict) else {}
                if isinstance(spawn.get("parent_thread_id"), str):
                    found = {"id": spawn["parent_thread_id"].lower(), "type": str(spawn.get("agent_role") or "")[:60],
                             "name": str(spawn.get("agent_nickname") or "")[:120]}
            except (OSError, ValueError, AttributeError):
                pass
            self.codex_parents[path] = found
        return self.codex_parents[path]

    def _codex_last_limits(self, path):
        try:
            with open(path, "rb") as f:
                f.seek(max(0, os.path.getsize(path) - 400_000))
                tail = f.read().split(b"\n")[1:]
        except OSError:
            return
        for raw in tail:
            if b'"token_count"' in raw and b"rate_limits" in raw:
                try:
                    o = json.loads(raw)
                except ValueError:
                    continue
                self._codex_limits(o["payload"]["rate_limits"], o.get("timestamp") or "")

    def _codex_limits(self, limits, stamp):
        if stamp <= str(self.codex_usage[0]) or limits.get("limit_id") not in (None, "codex"):
            return
        credits = limits.get("credits") if isinstance(limits.get("credits"), dict) else {}
        usage = {"plan": limits.get("plan_type"),
                 "credits": credits if credits.get("has_credits") or credits.get("unlimited") else None}
        for slot in ("primary", "secondary"):
            w = limits.get(slot) or {}
            window = WINDOWS.get(w.get("window_minutes"))
            if window and "used_percent" in w:
                usage[window] = {"pct": round(float(w["used_percent"])), "resets_at": int(w.get("resets_at") or 0)}
        if any(k in usage for k in WINDOWS.values()):
            self.codex_usage = (stamp, usage)

    async def _codex_refresh(self):
        async with self.codex_lock:
            try:
                await self._codex_read()
            except (OSError, RuntimeError, ValueError, asyncio.TimeoutError):
                pass

    def _codex_first(self, path):
        try:
            with open(path, "rb") as f:
                head = []
                while f.tell() < 4 << 20 and (line := f.readline(1 << 20)):
                    head.append(line)
                    if b'"role":"user"' in line and conversation.first_user([line]):
                        break
                return conversation.first_user(head)
        except OSError:
            return None

    def _codex_collab(self, s, kind, payload):
        if kind == "collab_agent_spawn_end" and isinstance(payload.get("new_thread_id"), str):
            self._sub(s, payload["new_thread_id"].lower()[-36:], str(payload.get("new_agent_role") or "")[:60],
                      str(payload.get("new_agent_nickname") or "")[:120], payload.get("prompt") or "")
            return
        target = next((payload.get(k) for k in ("receiver_thread_id", "thread_id", "agent_id", "new_thread_id")
                       if isinstance(payload.get(k), str)), "")
        sub = s.get("subagents", {}).get(target.lower()[-36:])
        message, status = self._codex_end(payload.get("status"))
        if sub and status == "done":
            self._sub_done(s, sub, message)

    @staticmethod
    def _codex_end(status):
        if isinstance(status, dict) and status:
            name, value = next(iter(status.items()))
        else:
            name, value = str(status or "completed"), ""
        if name in ("running", "pending_init"):
            return "", "working"
        return (value if isinstance(value, str) else ""), "done"

    def _codex_notice(self, s, text):
        body = text.split("<subagent_notification>", 1)[1].split("</subagent_notification>", 1)[0].strip()
        try:
            notice = json.loads(body)
        except ValueError:
            return
        if not isinstance(notice, dict):
            return
        target = next((notice[k] for k in ("agent_id", "thread_id", "receiver_thread_id") if isinstance(notice.get(k), str)), "")
        sub = s.get("subagents", {}).get(target.lower()[-36:])
        message, status = self._codex_end(notice.get("status"))
        if sub and status == "done":
            self._sub_done(s, sub, message)

    def _copilot(self, s):
        workspace = sources.copilot_workspace(s["id"])
        if not workspace:
            return
        s.update({k: v for k, v in workspace.items() if v and k in ("branch", "repo")})
        if workspace["title"] or s.get("renamed"):
            s["title"] = workspace["title"] if workspace["named"] else s.get("renamed") or workspace["title"]
        if workspace["cwd"]:
            s["cwd"], s["project"] = workspace["cwd"], project_of(workspace["cwd"])
        path = str(sources.copilot_folder(s["id"]) / "events.jsonl")
        try:
            size = os.path.getsize(path)
        except OSError:
            return
        self.transcripts[("copilot", s["id"])] = path
        offset = self.files.get(path, 0)
        if size <= offset:
            return
        with open(path, "rb") as f:
            f.seek(offset)
            chunk = f.read(size - offset)
        end = chunk.rfind(b"\n") + 1
        self.files[path] = offset + end
        for raw in chunk[:end].split(b"\n"):
            if b'"tool.execution_' not in raw and b'"session.usage_checkpoint"' not in raw:
                continue
            try:
                o = json.loads(raw)
                data = o["data"]
                call_id = "copilot:" + str(data.get("toolCallId") or "")
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if o.get("type") == "tool.execution_start" and data.get("toolName") == "rename_chat":
                s["renamed"] = conversation.first_words((data.get("arguments") or {}).get("title"), 120)
            elif o.get("type") == "tool.execution_start":
                self._call(s, call_id, tools.line(data.get("toolName"), data.get("arguments"), s.get("cwd", "")), "running")
            elif o.get("type") == "tool.execution_complete":
                self._call(s, call_id, "-", "done" if data.get("success", True) else "error")
                metrics = (data.get("toolTelemetry") or {}).get("metrics") or {}
                used, limit = metrics.get("context_current_tokens"), metrics.get("context_token_limit")
                if used and limit:
                    s["tokens"] = {"used": int(used), "size": int(limit), "pct": min(100, round(used * 100 / limit))}
            elif isinstance(data.get("totalPremiumRequests"), (int, float)):
                s["premium"] = data["totalPremiumRequests"]

    def _gemini(self, key, s):
        path = self.transcripts.get(key)
        if not path or not os.path.exists(path):
            path = sources.gemini_chat(s["id"], s.get("cwd", ""))
        if not path:
            return
        self.transcripts[key] = path
        try:
            mtime = os.path.getmtime(path)
            if self.gemini_chats.get(key) != (path, mtime):
                self.gemini_chats[key] = (path, mtime)
                s["title"] = sources.gemini_title(path) or s.get("title", "")
        except (OSError, ValueError):
            pass

    def _reset_alert(self, name, resets, now):
        hours = sorted({int(n) for n in re.findall(r"\d+", str(self.config.get("alert_resets", "48, 12"))) if int(n) > 0})
        for c in resets:
            if not c.get("expires"):
                continue
            left = (c["expires"] - now) / 3600
            low = next((n for n in hours if left <= n), None)
            if low is None or (name, c["id"], low) in self.reset_seen:
                continue
            self.reset_seen.update((name, c["id"], n) for n in hours if n >= low)
            self.notify(self.t("agents.reset_expires_in", who=NAMES[name], hours=max(1, math.ceil(left))), c.get("title") or "", NAMES[name])

    def _quota_alerts(self, name, windows, now):
        # The Claude keys hold the alerts of every agent, so a config saved before the merge keeps its choice.
        levels = sorted({int(n) for n in re.findall(r"\d+", str(self.config.get("alert_claude", "20, 10"))) if 0 < int(n) < 100})
        which = self.config.get("alert_claude_windows", "all")
        for key, w in windows.items():
            weekly = key.startswith("seven_day")
            if not (weekly or key == "five_hour") or not isinstance(w, dict) or which not in ("all", "five_hour" if not weekly else "seven_day"):
                continue
            left = 100 - w["pct"]
            low = next((n for n in levels if left <= n), None)
            mark = (name, key, w["resets_at"])
            if low is None or self.quota_seen.get(mark, 101) <= low:
                continue
            first = mark not in self.quota_seen
            self.quota_seen[mark] = low
            if first and now - self.started < 90:
                continue
            label = self.t("agents.7_days_model", model=w["label"]) if w.get("label") else self.t(WINDOW_TEXT[key] if key in WINDOW_TEXT else "agents.7_days")
            self.notify(self.t("agents.quota_left", who=NAMES[name], left=max(0, left)), label, NAMES[name])

    def _claude_names(self):
        """Names Claude Code gives its sessions in ~/.claude/sessions/<pid>.json. A derived name (project-xx) says nothing, so it is skipped."""
        folder = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "sessions"
        try:
            stamps = {f: f.stat().st_mtime for f in folder.glob("*.json")}
        except OSError:
            return
        for file, mtime in stamps.items():
            if self.session_files.get(file) == mtime:
                continue
            if self.session_infos.get(file, (None,))[0] != mtime:
                try:
                    info = json.loads(file.read_text("utf-8"))
                except (OSError, ValueError):
                    continue
                self.session_infos[file] = (mtime, info)
            info = self.session_infos[file][1]
            s = self.sessions.get(("claude", str(info.get("sessionId") or "")))
            if s:
                self.session_files[file] = mtime
            name = info.get("name")
            if s and isinstance(name, str) and name.strip() and info.get("nameSource") not in ("derived", "default"):
                s["pname"] = s["title"] = " ".join(name.split())[:120]
        for file in self.session_infos.keys() - stamps.keys():
            del self.session_infos[file]

    def _ponytail(self):
        changed = False
        for (agent, sid), s in self.sessions.items():
            found = ponytail.find(s["cwd"], sid) if agent == "claude" and s.get("cwd") and s["status"] != "ended" and not s.get("remote") \
                and not s.get("machine") else None
            if found and found != s.get("ponytail"):
                s["ponytail"] = found
                if found["cost"] and not s.get("cost"):
                    s["cost"] = found["cost"]
                changed = True
        return changed

    async def _accounts(self, force=False):
        """Account usage read with the agents' sign-in tokens. Claude is read anyway once its status line has been silent for a while (the VS Code extension never runs it)."""
        now = time.time()
        silent = now - self.claude_usage.get("at", 0) > USAGE_SILENT
        for name, every in ACCOUNTS.items():
            if not (self.config.get("account_usage", True) or name == "claude" and silent):
                continue
            if now < self.account_next.get(name, 0) and not self._can_refresh(name, now, force):
                continue
            self.account_next[name] = now + every
            self.usage_backoff.discard(name)
            self.usage_read_at[name] = now
            try:
                keychain = {"keychain": True} if name == "claude" and self.config.get("claude_keychain", False) else {}
                found = await asyncio.to_thread(getattr(accounts, name), self.claude_version, **keychain)
            except accounts.Later as wait:
                self.account_next[name] = now + wait.seconds
                self.usage_backoff.add(name)
                continue
            except accounts.Stale:
                self.usage_backoff.add(name)
                if name == "claude" and self.claude_usage:
                    self.claude_usage["stale"] = True
                continue
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                self.usage_backoff.add(name)
                continue
            if name == "claude" and found:
                self.claude_usage = {**self.claude_usage, **found, "stale": False, "at": int(time.time())}
                write_json(self.store, self.claude_usage)
            elif name == "codex":
                self._codex_limits(found, time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()))
            elif name == "gemini":
                self.gemini_usage = found
        if self.config.get("account_usage", True):
            await self._other_accounts(now, force)
        self._emit(soon=True)

    async def _other_accounts(self, now, force=False):
        if now - self.homes[0] > HOMES_EVERY or force:
            self.homes = (now, await asyncio.to_thread(lambda: [("claude", h) for h in install.claude_homes()[1:]] +
                                                       [("codex", h) for h in install.codex_homes()[1:]]))
        homes = self.homes[1]
        wanted = set()
        for agent, home in homes:
            label = self._account_label(agent, str(home))
            if not label:
                continue
            pid = f"{agent}:{label}"
            wanted.add(pid)
            if now < self.account_next.get(pid, 0) and not self._can_refresh(pid, now, force):
                continue
            self.account_next[pid] = now + ACCOUNTS[agent] * 2
            self.usage_read_at[pid] = now
            try:
                found = await asyncio.to_thread(getattr(accounts, agent), self.claude_version, str(home),
                                                bool(self.config.get("claude_keychain", False)))
            except accounts.Later as wait:
                self.account_next[pid] = now + wait.seconds
                continue
            except accounts.Stale:
                if pid in self.extra_usage:
                    self.extra_usage[pid]["stale"] = True
                continue
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                continue
            usage = account_windows(agent, found)
            if usage:
                self.extra_usage[pid] = {"name": f"{NAMES[agent]} · {label}", "plan": found.get("plan_type"), "windows": usage,
                                         "at": int(now)}
        for pid in set(self.extra_usage) - wanted:
            del self.extra_usage[pid]

    async def poll(self):
        accounts_on = self.config.get("account_usage", True)
        if self.config.get("codex", True):
            home = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
            self._codex(home, *await asyncio.to_thread(self._codex_scan, home))
            # The app-server signs in by itself: the only reading left when the direct one is off or failing.
            if (not accounts_on or "codex" in self.usage_backoff) and time.time() - self.codex_read_at > CODEX_APP_EVERY and codex_app.executable():
                self.codex_read_at = time.time()
                self.codex_task = asyncio.create_task(self._codex_refresh())
        await asyncio.to_thread(self._claude_names)
        await asyncio.to_thread(self._ponytail)
        for key, s in list(self.sessions.items()):
            if s["status"] == "ended":
                continue
            if key[0] == "copilot":
                await asyncio.to_thread(self._copilot, s)
            elif key[0] == "gemini":
                await asyncio.to_thread(self._gemini, key, s)
        self._quiet_sessions()
        if not (self.usage_refresh_task and not self.usage_refresh_task.done()):
            if not (self.account_task and not self.account_task.done()):
                self.account_task = asyncio.create_task(self._accounts())
            if accounts_on and not (self.quota_task and not self.quota_task.done()):
                self.quota_task = asyncio.create_task(self._quotas())
        self._emit(soon=True)

    def _quiet_sessions(self):
        """A session still marked working after 10 minutes without a hook or a transcript write stopped without telling us
        (a lost Stop hook, hooks sent to another Hub), so it becomes idle instead of working forever."""
        now = time.time()
        for key, s in list(self.sessions.items()):
            if key[0] == "codex" or s["status"] != "working":
                continue
            try:
                written = os.path.getmtime(self.transcripts[key])
            except (KeyError, OSError):
                written = 0
            if now - max(s.get("seen", 0), s["since"], written) > SILENT:
                self._set(s, "idle", quiet=True)

    @action("refresh_usage", "agents.refresh_usage", icon="refresh", hidden=True)
    async def refresh_usage(self):
        if self.usage_refresh_task and not self.usage_refresh_task.done():
            return await asyncio.shield(self.usage_refresh_task)
        now = time.monotonic()
        if now - self.usage_refresh_at < USAGE_REFRESH_EVERY:
            raise ValueError(self.t("agents.usage_refresh_cooldown"))
        self.usage_refresh_at = now
        self.usage_refresh_task = asyncio.create_task(self._refresh_usage())
        await asyncio.shield(self.usage_refresh_task)

    async def _refresh_usage(self):
        running = [task for task in (self.account_task, self.quota_task) if task and not task.done()]
        if running:
            await asyncio.gather(*running, return_exceptions=True)
        if self.config.get("account_usage", True):
            await asyncio.gather(self._accounts(force=True), self._quotas(force=True))
        if self.config.get("codex", True) and (not self.config.get("account_usage", True) or "codex" in self.usage_backoff) \
                and codex_app.executable():
            await self._codex_refresh()
        self._emit()

    def _can_refresh(self, name, now, force):
        return (force and name not in self.usage_backoff and not self.quota_fails.get(name)
                and now - self.usage_read_at.get(name, 0) >= USAGE_REFRESH_EVERY)

    def _later(self, name, now, failed):
        """Every 3 min while it works (or the reader's own pace); after a failure 3, 6, 12 then 15 min."""
        fails = self.quota_fails[name] = self.quota_fails.get(name, 0) + 1 if failed else 0
        every = quotas.EVERY.get(name, QUOTA_EVERY)
        self.quota_next[name] = now + (min(QUOTA_LONGEST, every * 2 ** (fails - 1)) if fails else every)

    async def _quotas(self, force=False):
        now = time.time()
        for name, read in quotas.READERS.items():
            if now < self.quota_next.get(name, 0) and not self._can_refresh(name, now, force):
                continue
            self.usage_backoff.discard(name)
            self.usage_read_at[name] = now
            try:
                found = await asyncio.to_thread(read, now)
            except accounts.Later as wait:
                self.quota_next[name] = now + wait.seconds
                self.usage_backoff.add(name)
                continue
            except accounts.Stale:
                self.usage_backoff.add(name)
                if name in self.providers:
                    self.providers[name]["stale"] = True
                self._later(name, now, False)
                continue
            except quotas.NotPlan:
                found = None
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                self._later(name, now, True)
                continue
            self._later(name, now, False)
            if found:
                self.providers[name] = {**found, "at": int(now)}
            else:
                self.providers.pop(name, None)
        path = await asyncio.to_thread(quotas.codexbar_path)
        if not path:
            self.codexbar, self.cost = {}, None
        if path and (now >= self.quota_next.get("codexbar", 0) or self._can_refresh("codexbar", now, force)):
            self.usage_read_at["codexbar"] = now
            try:
                text, _ = await asyncio.to_thread(quotas.codexbar_run, path, "usage", "--json")
                self.codexbar = quotas.codexbar_parse(text)
                self._later("codexbar", now, False)
            except (OSError, ValueError, subprocess.SubprocessError):
                self._later("codexbar", now, True)
        if path and self._wants_cost() and now >= self.quota_next.get("cost", 0):
            try:
                text, _ = await asyncio.to_thread(quotas.codexbar_run, path, "cost", "--days", "30", "--format", "json")
                self.cost = quotas.codexbar_cost(text)
                self._later("cost", now, False)
                self.quota_next["cost"] = now + COST_EVERY
            except (OSError, ValueError, subprocess.SubprocessError):
                self._later("cost", now, True)
        self._emit(soon=True)


def account_windows(agent, found):
    if not isinstance(found, dict):
        return {}
    if agent == "claude":
        return {k: w for k, w in found.items() if isinstance(w, dict) and isinstance(w.get("pct"), (int, float)) and k != "spend_limit"}
    out = {}
    for slot in ("primary", "secondary"):
        w = found.get(slot)
        if isinstance(w, dict) and isinstance(w.get("used_percent"), (int, float)):
            minutes = int(w.get("window_minutes") or 0)
            out[WINDOWS.get(minutes, f"{minutes}m")] = {"pct": round(w["used_percent"]), "resets_at": int(w.get("resets_at") or 0)}
    return out


def _git(cwd, *args):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    done = subprocess.run(["git", "-C", cwd, *args], capture_output=True, timeout=10, creationflags=flags, env=clean_env())
    if done.returncode:
        raise OSError(done.stderr.decode("utf-8", "replace")[:200])
    return done.stdout.decode("utf-8", "replace")


def git_check(cwd, files, others):
    """Read-only git view of the files a session changed: still modified, already committed or reverted, or changed
    outside the agent. Attribution only holds when no other session works in the same repository."""
    root = _git(cwd, "rev-parse", "--show-toplevel").strip()
    if not root:
        return None
    changed, rename = set(), False
    for part in _git(root, "status", "--porcelain=v2", "-z", "--untracked-files=normal").split("\0"):
        if rename:
            rename = False
        elif part[:2] in ("1 ", "u "):
            changed.add(part.split(" ", 8 if part[0] == "1" else 10)[-1])
        elif part[:2] == "2 ":
            changed.add(part.split(" ", 9)[-1])
            rename = True
        elif part[:2] == "? ":
            changed.add(part[2:])
    counts = {}
    try:
        numstat = _git(root, "diff", "--numstat", "HEAD")
    except OSError:
        numstat = ""
    for line in numstat.splitlines():
        added, removed, name = (line.split("\t", 2) + ["", ""])[:3]
        counts[name] = {"add": int(added) if added.isdigit() else 0, "del": int(removed) if removed.isdigit() else 0}
    # Git returns a canonical worktree root; callers may use /var symlinks on
    # macOS or DOS short paths on Windows. Resolve absolute paths consistently.
    norm = lambda path: os.path.normcase(os.path.normpath(path))
    canonical = lambda path: norm(os.path.realpath(path))
    base = canonical(root)
    result, mine = {}, set()
    for file in files:
        full = canonical(file if os.path.isabs(file) else os.path.join(cwd, file))
        if not full.startswith(base + os.sep):
            continue
        rel = os.path.relpath(full, base).replace(os.sep, "/")
        match = next((c for c in changed if norm(c) == norm(rel)), None)
        mine.add(match or rel)
        result[file] = {"state": "modified" if match else "clean", **counts.get(match or rel, {})}
    shared = any((other := canonical(o)) == base or other.startswith(base + os.sep) for o in others if o)
    return {"root": root, "files": result, "outside": None if shared else sorted(changed - mine)[:30], "shared": shared}
