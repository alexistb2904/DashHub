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
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path
from datetime import datetime

from aiohttp import web

from dashhub.ai import codex_app
from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.dashboard import tiles
from dashhub.api import Plugin, action, field
from dashhub.core.paths import read_json, write_json
from collections import Counter, OrderedDict

from dashhub.platform.xdg import clean_env
from . import accounts, approvals, chats, conversation, edits, pace, pictures, ponytail, progress, quotas, sources, tools, workflows
from .approval_hook import APPROVERS, QUESTIONERS, TEST_COMMAND
from .approval_hook import changes as relay_changes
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
UNBLOCK_KEEP = 300
LOOKS = {"Read", "Grep", "Glob", "LS", "TodoWrite", "TaskUpdate", "TaskList"}
LOOK = r"\s*(?:cat|ls|head|tail|wc|pwd|echo|grep|rg|git(?: -C \S+)? (?:status|log|show|diff))\b[^;&|<>`$\n]*"
LOOK_COMMANDS = re.compile(rf"{LOOK}(?:(?:;|&&|\|\||\||\n){LOOK})*;?\s*")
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
FAILURE = re.compile(r"error|not found|no such|denied|cannot|can't|failed|introuvable|missing", re.I)
MOVED_ON = 6
STAGES = {"read": 1, "search": 1, "write": 2, "test": 3}
PRIVATE_SESSION = ("choices", "log", "subagents", "workflows", "files", "cwd", "pr", "plan", "ideas", "pictures", "fails")
CONVERSATION = ("ideas", "pictures")
ASK_TIMEOUT = 600
CLAUDE_TIMEOUT = 3600
ASK_GRACE = 3
QUESTION_TIMEOUT = 590
SILENT = 600
AT_REST = 10
USAGE_FRESH = 3600
QUOTA_WINDOWS = [["all", "agents.both_windows"], ["five_hour", "agents.5_hours"], ["seven_day", "agents.7_days"]]
QUOTA_LEVELS = [["20, 10", "agents.at_20_and_10_left"], ["10", "agents.at_10_left"], ["50, 20, 10", "agents.at_50_20_and_10_left"],
                ["", "agents.no_alert"]]
RESET_HOURS = [["48, 12", "agents.2_days_and_12_hours_before"], ["24", "agents.1_day_before"], ["", "agents.no_alert"]]
USAGE_SILENT = 600
HOMES_EVERY = 300
ACCOUNTS = {"claude": 60, "codex": 60, "gemini": 300}
MAX_DIFFS = 200
MAX_WATCHES = 64
MAX_WATCHED_TEXT = 16_000_000
FORK_COPY = 5
# These send the call without waiting for DashHub, so the file may already be changed when it is first read.
UNWAITED = {"claude", "opencode", "amp", "pi", "hermes"}
CODEX_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.I)
CLAUDE_EVENTS = {
    "SessionStart": "idle", "UserPromptSubmit": "working", "PreToolUse": "working", "PostToolUse": "working",
    "PostToolUseFailure": "working", "PermissionDenied": "working", "PermissionRequest": "approval",
    "PermissionReplied": "working", "Stop": "done", "StopFailure": "error",
    "Elicitation": "waiting", "ElicitationResult": "working", "PreCompact": "working", "PostCompact": "working",
    "PermissionResult": "working", "Interrupt": "idle",
}
FLOW_ENDS = {"done": "agents.workflow_done_name", "error": "agents.workflow_failed_name", "stopped": "agents.workflow_stopped_name"}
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


def _silent(target):
    return {"fails": {**target["fails"], "text": "", "why": ""}} if target.get("fails") else {}


def _subs_without_commands(subs):
    return {sid: {**sub, **_silent(sub), **({"calls": [{**call, "text": ""} for call in sub["calls"]]} if sub.get("calls") else {}),
                  **({"detail": ""} if sub["status"] != "done" else {})} for sid, sub in subs.items()}


def _without_commands(session):
    out = {**{k: v for k, v in session.items() if k not in CONVERSATION}, **_silent(session)}
    if out.get("calls"):
        out["calls"] = [{**call, "text": ""} for call in out["calls"]]
    if out["status"] == "working" or (out["status"] == "approval" and not out.get("approvals")):
        out["detail"] = ""
    if out.get("log"):
        out["log"] = [{**{k: v for k, v in e.items() if k != "head"}, "text": e.get("head", e["text"])} for e in out["log"]]
    if out.get("subagents"):
        out["subagents"] = _subs_without_commands(out["subagents"])
    if out.get("workflows"):
        out["workflows"] = [{**flow, "agents": _subs_without_commands(flow["agents"])} for flow in out["workflows"]]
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


def only_looks(event):
    if event.get("tool_name") == "Bash" and isinstance(args := event.get("tool_input"), dict):
        return bool(LOOK_COMMANDS.fullmatch(str(args.get("command") or "")[:2000]))
    return event.get("tool_name") in LOOKS


def same_call(event):
    """What must not change between the call auto mode blocked and the one that runs. A command's label and time limit may."""
    tool, args = event.get("tool_name"), event.get("tool_input")
    if tool in ("Bash", "PowerShell") and isinstance(args, dict):
        args = {k: v for k, v in args.items() if k not in ("description", "timeout")}
    return tool, args, event.get("cwd")


def what(event, asks=False):
    tool = str(event.get("tool_name") or "")
    return tools.line(tool, event.get("tool_input"), event.get("cwd"), not asks) or tool[:90]


def told(error):
    lines = [line for raw in str(error or "")[-4000:].splitlines() if (line := " ".join(raw.split())) and not line.lower().startswith("exit code")]
    return next((line for line in reversed(lines) if FAILURE.search(line)), lines[0] if lines else "")[:160]


class Agents(Plugin):
    id = "agents"
    keywords = ["Claude", "Codex", "Copilot", "Cursor", "Gemini", "Antigravity", "OpenCode", "Grok", "Qwen", "Kiro", "Kimi", "Cline", "Amp", "Droid", "Mistral Vibe", "Auggie", "Hermes", "Muse", "ZCode", "WorkBuddy"]
    NAMES = NAMES
    name = "agents.ai_agents"
    icon = "bot"
    description = "agents.live_sessions_permission_requests_and_usage"
    interval = 5
    always = True
    retired = ("alert_codex", "alert_codex_windows")
    emit_timer = None
    settings = [
        field("report_steps", "agents.report_steps", kind="bool", default=False, help="agents.report_steps_hint", quick=True),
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
        field("unblock", "agents.unblock", kind="bool", default=True, help="agents.unblock_hint", advanced=True),
        field("hold_questions", "agents.hold_questions", kind="bool", default=True, help="agents.hold_questions_hint", advanced=True),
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
        dict(type="agents.sessions", may=[], needs=["reply_on_stop", "unblock", "hold_questions", "cursor_approvals", "antigravity_approvals"],
             label="agents.ai_agent_sessions", icon="bot", w=6, h=4, keywords=["claude", "claude code", "codex", "ia", "ai", "agent", "agents", "session", "cursor"], fields=[
            field("only", "agents.sessions_shown", kind="select", default="all",
                  choices=[["all", "agents.all_agents"], *[[agent, name] for agent, name in NAMES.items()]]),
            field("expand", "agents.open_details_on_tap", kind="bool", default=True),
            field("dashy", "agents.show_dashy", kind="bool", default=False, help="agents.show_dashy_hint"),
        ]),
        dict(type="agents.progress", may=[], needs=["report_steps"],
             label="agents.agent_progress", icon="list", w=6, h=6, keywords=["claude", "claude code", "codex", "ai", "agent", "progress", "steps", "tasks", "plan", "dashy", "team", "race", "étapes", "tâches", "équipe", "course"], fields=[
            field("look", "agents.look", kind="select", default="team", choices=[["team", "agents.look_team"], ["race", "agents.look_race"]]),
            field("only", "agents.sessions_shown", kind="select", default="all",
                  choices=[["all", "agents.all_agents"], *[[agent, name] for agent, name in NAMES.items()]]),
        ]),
        dict(type="agents.usage", may=["agents.refresh_usage"], needs=["account_usage", "claude_keychain"],
             label="agents.ai_agent_usage", icon="battery", w=4, h=4, keywords=["claude", "codex", "ia", "ai", "agent", "quota", "usage", "limite", "coût", "cost"], fields=[
            field("cost", "agents.show_cost", kind="bool", default=False, help="agents.show_cost_hint"),
        ]),
    ]
    stream_deck_support = {"agents.sessions": "simple", "agents.progress": "simple", "agents.usage": "keys"}

    async def start(self):
        self.sessions = {}
        self.pending = {}
        self.resolved = {}
        self.diffs = OrderedDict()
        self.files = {}
        self.watched, self.counted, self.codex_calls = OrderedDict(), OrderedDict(), OrderedDict()
        self.shell_diffs, self.codex_sizes, self.codex_forks = set(), {}, {}
        self.counted_calls, self.copilot_skips = OrderedDict(), set()
        self.codex_swept = self.codex_sought = 0
        self.session_infos, self.claude_open = {}, set()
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
        self.plans, self.ideas = {}, {}
        self.typical_store = self.data_dir / "agents.typical.json"
        self.typical = read_json(self.typical_store, {})
        self.ideas_store = self.data_dir / "agents.ideas.json"
        self.ideas_gone = read_json(self.ideas_store, {})
        self.flow_caches, self.flow_agents, self.launches, self.resumed = {}, {}, {}, {}
        self.launched = set()
        self.codex_titles = (0, {})
        self.codex_firsts = {}
        self.gemini_chats, self.gone = {}, {}
        self.store = self.data_dir / "agents.usage.json"
        self.claude_usage, self.usage_saved = read_json(self.store, {}), 0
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
        self.blocked, self.grants, self.asked = {}, {}, {}
        self._sync_grants()
        self.probe = None
        self.providers, self.quota_next, self.quota_fails = {}, {}, {}
        self.codexbar, self.codexbar_next, self.cost, self.cost_next = {}, 0, None, 0
        self.codexbar_exe, self.codexbar_look = None, 0
        self.quota_task = None
        self.labels, self.extra_usage, self.homes = {}, {}, (0, [])
        self.remote_store = self.data_dir / "agents.remote.json"
        self.remote_pcs = read_json(self.remote_store, {})
        self._extra_homes()
        install.BRIEF = bool(self.config.get("report_steps"))
        asyncio.get_running_loop().run_in_executor(None, self._refresh_hooks)

    async def configure(self):
        self._extra_homes()
        self.labels.clear()
        self.homes = (0, [])
        if install.BRIEF != bool(self.config.get("report_steps")):
            install.BRIEF = not install.BRIEF
            asyncio.get_running_loop().run_in_executor(None, self._refresh_hooks)
        if not self.config.get("unblock", True):
            self.blocked.clear()
            self.grants.clear()
            self._sync_grants()
            for pending in self.pending.values():
                if pending.get("blocked") and not pending["answer"].done():
                    pending["answer"].set_result(None)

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
        if getattr(self, "grants", None):
            self.grants.clear()
            if gone := self._sync_grants():
                await gone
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

    def _settle(self, key, thread=None, done=None, outcome="elsewhere", prompt=None, same=True, before=float("inf"), replies=False, request=None):
        for pending in self.pending.values():
            asked = pending["event"]
            if pending["key"] != key or pending["answer"].done() or pending["at"] > before:
                continue
            # A reply card is the end of a turn: only a new turn (a prompt, a tool) or the end of the session clears it.
            if bool(pending.get("reply")) != replies:
                continue
            # Other calls of the same turn go on beside a held question: only its own agent letting go ends it.
            if pending.get("held") and before != float("inf"):
                continue
            if thread is not None and str(asked.get("agent_id") or "") != thread:
                continue
            # Async hooks can arrive late: a prompt only settles requests from other prompts, a stop only its own.
            if prompt and asked.get("prompt_id") and (asked["prompt_id"] == prompt) != same:
                continue
            if request and asked.get("request_id") and asked["request_id"] != request:
                continue
            if done and not self._same_request(asked, done):
                continue
            pending["outcome"] = outcome
            pending["answer"].set_result(None)

    @staticmethod
    def _same_request(asked, done):
        """The finished call may say more than the request: an answered question comes back with its answers."""
        before, after = asked.get("tool_input"), done.get("tool_input")
        if asked.get("tool_name") != done.get("tool_name"):
            return False
        if not before or not isinstance(before, dict) or not isinstance(after, dict):
            return before == after
        return all(key in after and after[key] == value for key, value in before.items())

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
                ("GET", "diff", self.diff), ("GET", "subagent", self.subagent), ("GET", "conversation", self.conversation), ("GET", "picture", self.picture), ("POST", "dismiss", self.dismiss), ("POST", "idea", self.idea),
                ("GET", "git", self.git),
                ("GET", "codex-limits", self.codex_limits), ("POST", "codex-reset", self.codex_reset),
                *[("POST", agent, self.agent_hook) for agent in AGENTS], ("POST", "claude-reply", self.reply_hook),
                ("POST", "claude-answer", self.answer_hook),
                ("POST", "claude-unblock", self.unblock_hook), ("POST", "claude-brief", self.brief_hook),
                *[("POST", f"{agent}-question", self.question_hook) for agent in ("claude", *sorted(QUESTIONERS))],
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
            self._notify_done(session)

    def _notify_done(self, session):
        self.notify(self._done_title(session), session["project"], NAMES[session["agent"]], open={"agent": session["agent"], "id": session["id"]},
                    kind="done")

    def _no_card(self, key):
        """The blocked call gets no card, so the end of the turn is worth its notification after all, if it already came quietly."""
        session = self.sessions.get(key)
        if self.blocked.pop(key, None) and session and session["status"] == "done" and self.config.get("notify_done", True) \
                and not (key in self.launched and self._flow(session)):
            self._notify_done(session)

    def _done_title(self, session):
        name = conversation.first_words(session.get("title"))
        return self.t("agents.name_is_done", name=name) if name else self.t("agents.who_is_done", who=NAMES[session["agent"]])

    def _replying(self, session):
        key = (session["agent"], session["id"])
        return any(p.get("reply") and p["key"] == key and not p["answer"].done() for p in getattr(self, "pending", {}).values())

    @staticmethod
    def _log(session, entry):
        session["log"] = (session.get("log", []) + [{"t": round(time.time()), **entry}])[-40:]

    def _edit(self, session, edit, by=None):
        file = edit.file
        added, removed, text, cut = edits.summary(edit.lines)
        if edit.added is not None:
            added, removed = edit.added, edit.removed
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
    def _call(target, call_id, text, state, act="", error=""):
        if not text:
            return
        calls = target.setdefault("calls", [])
        found = next((c for c in reversed(calls) if c["id"] == call_id and (call_id or c["state"] == "running")), None)
        if found:
            found["state"] = state
            if state != "running":
                Agents._tried(target, found["text"], state == "error", error)
        elif state == "running":
            calls.append({"id": call_id, "text": text[:120], "state": state})
            del calls[:-5]
            target["act"] = act
            target["stage"] = max(target.get("stage", 0), STAGES.get(act, 0))

    @staticmethod
    def _tried(target, text, failed, error=""):
        """Failures in a row, or of the same call again. The screens say an agent is stuck from the third one on."""
        fails = target.get("fails")
        if failed:
            again = fails and (fails["text"] == text or not fails["ok"])
            target["fails"] = {"n": fails["n"] + 1 if again else 1, "since": fails["since"] if again else round(time.time()), "text": text, "why": told(error), "ok": 0}
        elif fails and (fails["text"] == text or fails["ok"] + 1 >= MOVED_ON):
            del target["fails"]
        elif fails:
            fails["ok"] += 1

    @staticmethod
    def _activity(target):
        calls = target.get("calls") or []
        running = [c for c in calls if c["state"] == "running"]
        return (running or calls or [{"text": ""}])[-1]["text"][:90]

    def _sub(self, session, sub_id, kind, name="", prompt=""):
        subs = session.setdefault("subagents", {})
        sub = subs.get(sub_id)
        if sub is None:
            sub = subs[sub_id] = {"type": kind or "Agent", "name": name, "status": "working", "detail": "", "since": time.time(),
                                     "began": time.time()}
            took = self.typical.get(f"{session['agent']}:{sub['type']}", [])
            if len(took) < 2:
                took = [n for kind, times in self.typical.items() if kind.startswith(f"{session['agent']}:") for n in times]
            if len(took) > 1:
                sub["typical"] = round(statistics.median(took))
            if kind != "workflow-subagent":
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
            sub["detail"] = sub.pop("report", "") or first[:160]
            took = round(sub["since"] - sub.get("began", sub["since"]))
            # A session read again after a restart starts and ends its agents at once.
            if took >= 5:
                sub["took"] = took
                kind = f"{session['agent']}:{sub['type']}"
                self.typical[kind] = [*self.typical.get(kind, []), took][-20:]
                write_json(self.typical_store, self.typical)
            for call in sub.get("calls", []):
                if call["state"] == "running":
                    call["state"] = "done"
            self._log(session, {"status": "sub", "text": self.t("agents.subagent_done_name", name=sub["name"] or sub["type"])})

    def _ideas(self, session, found):
        known = self.ideas.setdefault((session["agent"], session["id"]), {})
        for idea in found:
            known[idea["id"]] = idea
        shown = [{k: idea[k] for k in ("id", "text")} for idea in known.values()
                 if f"{session['agent']}:{session['id']}:{idea['id']}" not in self.ideas_gone][-progress.MAX_IDEAS:]
        if shown != session.get("ideas", []):
            session["ideas"] = shown
            return True

    def _plan(self, target, place, e, name):
        if name == "UserPromptSubmit":
            self.plans[place] = progress.prompted(self.plans.get(place))
        elif name == "PostToolUse":
            tool = str(e.get("tool_name") or "")
            self.plans[place] = progress.call(self.plans.get(place), tools.ALIASES.get(tool.lower(), tool), tools._args(e.get("tool_input")), time.time())
        else:
            return
        self._show_plan(target, self.plans[place])

    @staticmethod
    def _show_plan(target, plan):
        found = progress.view(plan)
        if found == target.get("plan"):
            return False
        if found:
            target["plan"] = found
        else:
            target.pop("plan", None)
        return True

    async def idea(self, req):
        _private(req)
        if req.get("commands") is False:
            raise web.HTTPForbidden()
        if req.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        origin = req.headers.get("Origin")
        if origin and origin != f"http://{req.host}":
            raise web.HTTPForbidden()
        try:
            body = await req.json()
            key, choice = (str(body["agent"]), str(body["id"])), body["do"]
            idea = self.ideas[key][str(body["idea"])]
            session = self.sessions[key]
        except (ValueError, KeyError, TypeError):
            raise web.HTTPBadRequest(text=self.t("agents.suggestion_gone"))
        if choice == "read":
            return web.json_response({"prompt": idea["prompt"]})
        if choice == "copy":
            clipboard = self.host.plugins.get("clipboard")
            if not clipboard or not self.host.enabled(clipboard):
                raise web.HTTPConflict(text=self.t("agents.copy_needs_clipboard"))
            await clipboard.copy_exact(idea["prompt"])
            return web.json_response({"ok": True})
        if choice == "send":
            waiting = next((p for p in self.pending.values() if p["key"] == key and p["public"].get("reply") and not p["answer"].done()), None)
            if not waiting:
                raise web.HTTPConflict(text=self.t("agents.this_request_is_no_longer_pending"))
            waiting["outcome"] = "answered"
            waiting["answer"].set_result(idea["prompt"])
            self._set(session, "working", quiet=True)
        elif choice != "discard":
            raise web.HTTPBadRequest()
        now = time.time()
        self.ideas_gone = {k: at for k, at in self.ideas_gone.items() if now - at < DISMISS_KEEP}
        self.ideas_gone[f"{key[0]}:{key[1]}:{idea['id']}"] = now
        write_json(self.ideas_store, self.ideas_gone)
        self._ideas(session, [])
        self._emit()
        return web.json_response({"ok": True})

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
            flows = await asyncio.to_thread(workflows.read, path, self.flow_caches.setdefault(path, {}), self.launches.get(key),
                                            self.resumed.get(key, 0))
        except Exception as error:
            # Claude Code does not document these files: a new shape must not stop the title, tokens and cost below.
            print(f"agents: workflows: {error!r}", flush=True)
            flows = None
        try:
            state = await asyncio.to_thread(conversation.scan, path, self.scans.get(path), False, not self.sessions.get(key, {}).get("machine"))
        except (OSError, ValueError):
            state = None
        finally:
            self.scanning.discard(key)
        s = self.sessions.get(key)
        if s and flows and (flows[0] or s.get("workflows")):
            self._flows(s, *flows)
        if not state or not s:
            return
        self.scans[path] = state
        told = self._show_plan(s, state.get("plan")) | bool(self._ideas(s, state.get("ideas", [])))
        if state.get("pictures", []) != s.get("pictures", []):
            s["pictures"], told = state["pictures"], True
        title = state.get("custom") or s.get("pname") or conversation.title_of(state)
        tokens = conversation.context(state.get("usage"), state.get("model"), s.get("window"))
        cost, relay = state.get("cost"), state.get("relay")
        changed = told or (title and title != s.get("title")) or (tokens and tokens != s.get("tokens")) or (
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
        reading = (*key, "subagents")
        if reading not in self.scanning:
            self.scanning.add(reading)
            try:
                if await self._scan_subs(key, s):
                    self._emit(soon=True)
            finally:
                self.scanning.discard(reading)

    async def _scan_subs(self, key, s):
        told = False
        for sub_id, sub in list(s.get("subagents", {}).items()):
            path = self.sub_files.get((*key, sub_id))
            if not path:
                continue
            try:
                state = await asyncio.to_thread(conversation.scan, path, self.scans.get(path), True, not s.get("machine"))
            except (OSError, ValueError):
                continue
            if self.sub_files.get((*key, sub_id)) != path:
                continue
            self.scans[path] = state
            told |= self._show_plan(sub, state.get("plan"))
        return told

    @staticmethod
    def _lose(flow):
        if flow["status"] == "working":
            flow["status"] = "unknown"
            for agent in flow["agents"].values():
                if agent["status"] == "working":
                    agent["status"] = "unknown"

    def _flows(self, s, found, paths, ids):
        before = {flow["id"]: flow for flow in s.get("workflows", [])}
        for flow in found:
            old = before.get(flow["id"])
            for aid, agent in flow["agents"].items():
                live = s.get("subagents", {}).pop(aid, None) or (old or {}).get("agents", {}).get(aid)
                agent.setdefault("began", agent["since"])
                if live and flow["status"] == "working" and live.get("calls"):
                    agent.update({k: live[k] for k in ("calls", "act", "stage", "fails") if k in live})
                    if agent["status"] == "working":
                        agent["detail"] = self._activity(agent)
            if s["status"] == "ended":
                self._lose(flow)
            name, new = flow["name"] or self.t("agents.workflow"), flow["since"] >= self.started
            if not old and (flow["status"] == "working" or new):
                self._log(s, {"status": "sub", "text": self.t("agents.workflow_started_name", name=name)})
            if flow["status"] in FLOW_ENDS and (old["status"] not in FLOW_ENDS if old else new):
                self._log(s, {"status": "sub", "text": self.t(FLOW_ENDS[flow["status"]], name=name)})
        for aid in ids & s.get("subagents", {}).keys():
            del s["subagents"][aid]
        key = (s["agent"], s["id"])
        self.flow_agents[key] = ids
        self.sub_files.update({(*key, aid): path for aid, path in paths.items()})
        if found != s.get("workflows"):
            s["workflows"] = found
            self._emit(soon=True)

    @staticmethod
    def _flow(s):
        return next((flow for flow in s.get("workflows", []) if flow["status"] == "working"), None)

    def _claude_sub(self, s, e, name):
        sub_id = e.get("agent_id")
        key = (s["agent"], s["id"])
        if not isinstance(sub_id, str) or not sub_id:
            args = e.get("tool_input")
            if name == "PreToolUse" and e.get("tool_name") in ("Agent", "Task") and isinstance(args, dict):
                self.briefs.setdefault(key, []).append((str(args.get("subagent_type") or ""), str(args.get("description") or "")[:120],
                                                        str(args.get("prompt") or "")[:300]))
                del self.briefs[key][:-8]
            elif name == "PreToolUse" and e.get("tool_name") == "Workflow" and isinstance(args, dict):
                self.launches[key] = (time.time(), str(args.get("scriptPath") or args.get("script") or "")[:16384])
                self.launched.add(key)
            elif name == "UserPromptSubmit":
                self.launched.discard(key)
            return None
        agent = next((flow["agents"][sub_id] for flow in s.get("workflows", []) if sub_id in flow["agents"]), None)
        if agent:
            # The journal says when it starts and ends, the hooks only what it is running.
            if agent["status"] == "working":
                self._sub_call(agent, e, name)
            return agent
        kind = str(e.get("agent_type") or "")[:60]
        if sub_id in self.flow_agents.get(key, ()):
            return {"type": kind, "name": "", "status": "done", "detail": ""}
        name_of, prompt = str(e.get("agent_name") or "")[:120], str(e.get("prompt") or "")
        if sub_id not in s.get("subagents", {}):
            briefs = self.briefs.get(key, [])
            brief = next((b for b in briefs if b[0] in (kind, "") and kind != "workflow-subagent"), None)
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
        elif self._sub_call(sub, e, name):
            if sub["status"] != "working":
                sub.update(status="working", began=time.time())
                sub.pop("took", None)
        return sub

    def _sub_call(self, sub, e, name):
        if not e.get("tool_name") or name not in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
            return False
        state = {"PreToolUse": "running", "PostToolUse": "done"}.get(name, "error")
        self._call(sub, str(e.get("tool_use_id") or ""), what(e), state, tools.act(e["tool_name"], e.get("tool_input")), e.get("error"))
        sub["detail"] = self._activity(sub)
        if e["tool_name"] == "SubagentHandback" and isinstance(e.get("tool_input"), dict):
            # Its last words are then only that it handed its report back.
            sub["report"] = next((line.strip("# ") for line in str(e["tool_input"].get("message") or "").splitlines() if line.strip("# ")), "")[:160]
        return True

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
            self.scans.pop(self.sub_files.pop(sub_key), None)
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
            text = await asyncio.to_thread(conversation.answer, path, self.sessions.get(key, {}).get("cwd", ""), False,
                                           not self.sessions.get(key, {}).get("machine"))
        except OSError:
            raise web.HTTPNotFound()
        return web.json_response(text=text)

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
                return web.json_response(text=await asyncio.to_thread(conversation.answer, path, cwd, True, not session.get("machine")))
            if found is None:
                raise web.HTTPNotFound()
            messages, cut = conversation.shape(found)
        except (OSError, sqlite3.Error):
            raise web.HTTPNotFound()
        return web.json_response({"messages": messages, "cut": cut})

    async def picture(self, req):
        _private(req)
        if req.get("commands") is False:
            raise web.HTTPForbidden()
        q = req.query
        key = (q.get("agent", ""), q.get("id", ""))
        session = self.sessions.get(key)
        path = self.sub_files.get((*key, q["sub"])) if q.get("sub") else self.transcripts.get(key)
        if not session or not path or key[0] in ("opencode", "copilot", "gemini"):
            raise web.HTTPNotFound()
        try:
            found = await asyncio.to_thread(pictures.load, path, q.get("ref", ""), session.get("cwd", ""), not session.get("machine"),
                                            q.get("small") == "1")
        except OSError:
            found = None
        if not found:
            raise web.HTTPNotFound()
        return web.Response(body=found[0], content_type=found[1],
                            headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})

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
                self.gone[key] = 0
            else:
                self._stale_subs(s, now)
                if s.get("compacting") and now - s["compacting"]["at"] > 900:
                    del s["compacting"]
        # A dismissed session may still be at work and come back, so what was read about it waits as long as a silent session.
        self.gone = {key: self.gone.get(key, now)
                     for key in {*self.transcripts, *self.briefs, *self.launches, *self.resumed, *self.ideas, *(k[:2] for k in self.plans)} - self.sessions.keys()}
        for key in [key for key, at in self.gone.items() if now - at > KEEP]:
            path = self.transcripts.pop(key, "")
            self.scans.pop(path, None)
            self.flow_caches.pop(path, None)
            self.launched.discard(key)
            self.codex_firsts.pop(key[1], None)
            for kept in (self.launches, self.resumed, self.flow_agents, self.gemini_chats, self.briefs, self.ideas, self.gone):
                kept.pop(key, None)
            for sub in [k for k in self.sub_files if k[:2] == key]:
                self.scans.pop(self.sub_files.pop(sub), None)
            for place in [k for k in self.plans if k[:2] == key]:
                del self.plans[place]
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
            elif session["status"] in ("done", "idle") and (flow := self._flow(session)):
                session = {**session, "status": "working", "detail": self.t(
                    "agents.workflow_progress", name=flow["name"] or self.t("agents.workflow"), done=flow["done"], n=flow["n"])}
            sessions.append(session)
        sessions.sort(key=lambda s: (ORDER.index(s["status"]), -s["since"]))
        state = {
            "sessions": [{**s, "since": round(s["since"]), "seen": round(s.get("seen", s["since"])), "talk": (s["agent"], s["id"]) in self.transcripts or (s["agent"] == "opencode" and bool(chats.opencode_db()))}
                         for s in sessions],
            "attention": sum(s["status"] in ("approval", "waiting") for s in sessions),
            "working": sum(s["status"] == "working" for s in sessions),
        }
        # The pace moves with the clock. By the minute, an idle state stays equal and is not sent again at every poll.
        minute = now // 60 * 60
        for name, usage in (("claude", self.claude_usage), ("codex", self.codex_usage[1]), ("gemini", self.gemini_usage)):
            windows = pace.windows(usage, now, minute)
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
        if w.get("type") == "agents.progress":
            sessions = [x for x in a.get("sessions") or [] if x.get("plan") and w.get("only") in (None, "all") or x.get("plan") and x["agent"] == w["only"]]
            return {"faces": [{"t": "ring", "ratio": x["plan"]["done"] / x["plan"]["n"], "text": f"{x['plan']['done']}/{x['plan']['n']}",
                               "foot": x.get("title") or x.get("project") or ""} for x in sessions[:keys]]} if sessions else keyart.away("list")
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
                found_pace = pace.pace(w["pct"], w.get("resets_at"), pace.span_of(key, w), now // 60 * 60)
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
            return {**value, "sessions": [{**{k: v for k, v in session.items() if k not in PRIVATE_SESSION}, "private": True,
                                           **({"detail": ""} if "choices" in session else {})}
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
                from dashhub.platform.activity_native import IdleProbe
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
            if self._answered_at_pc(pending):
                return None, "elsewhere"
            await asyncio.wait({answer}, timeout=min(remaining, 1))
        decision = answer.result()
        return decision, pending.get("outcome") or ("answered" if decision else "deferred")

    def _answered_at_pc(self, pending):
        """Claude Code leaves the hook running when its own window gets the answer, and the next hook only comes once the tool has run."""
        if pending["key"][0] != "claude" or pending.get("held") or pending.get("reply"):
            return False
        state, _ = self._claude_live(pending["key"][1])
        if state == "waiting":
            pending["asked"] = True
        if state not in ("busy", "idle") or not pending.get("asked"):
            return False
        s = self.sessions.get(pending["key"])
        if s and s["status"] in ("approval", "waiting"):
            self._set(s, "working" if state == "busy" else "idle", quiet=True)
        return True

    def _close(self, request_id, pending, outcome):
        self.resolved[request_id] = {"state": outcome, "at": time.time(), "app": pending["public"]["app"]}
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
                self._set(self._session(agent, sid), "approval", what(event, asks=True), quiet=True)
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
        self._set(session, "waiting" if kind else "approval", tool, quiet=True)
        # Claude also asks in its own window meanwhile, so a long wait here holds nobody up.
        # The hooks in WSL and on other PCs are not updated from here and still give up after 10 minutes.
        wait = CLAUDE_TIMEOUT if agent == "claude" and not event.get("machine") else ASK_TIMEOUT if kind or agent == "claude" else APPROVAL_TIMEOUT
        request_id = uuid.uuid4().hex
        answer = asyncio.get_running_loop().create_future()
        pending = {
            "key": key, "answer": answer, "decisions": decisions, "transport": req.transport, "event": event, "agent": agent,
            "at": time.time(), "expires": time.monotonic() + wait,
            "public": {"id": request_id, "kind": kind or "permission", "tool": tool, "detail": detail, "cwd": cwd,
                       "app": NAMES[agent], "project": session["project"], "options": options,
                       **({"machine": session["machine"]} if session.get("machine") else {}),
                       "since": round(time.time()), "expires": round(time.time() + wait), **extra},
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
        blocked = self.blocked.get(("claude", sid))
        described = approvals.describe("claude", blocked) if blocked and not blocked.get("cut") else None
        session = self.sessions.get(("claude", sid), {})
        if (not described and (not self.config.get("reply_on_stop", False) or session.get("ask") or "choices" in session) or str(event.get("entrypoint") or "").startswith("sdk")
                or len(self.pending) >= 30 or await self._hand_back()):
            self._no_card(("claude", sid))
            return web.json_response({})
        self.hooked.add("claude")
        key = ("claude", sid)
        session = self._session("claude", sid)
        if described:
            return await self._blocked_card(req, key, session, blocked, *described)
        self.blocked.pop(key, None)
        cwd = str(event.get("cwd") or "")[:2048]
        if cwd and session["project"] == "Session":
            session["project"] = project_of(cwd)
        said = str(event.get("last_assistant_message") or "").strip()
        said = said[:3000] + "…" if len(said) > 3000 else said
        prompt = self.t("agents.reply_prompt")
        first = next((line.strip() for line in said.splitlines() if line.strip()), "")
        request_id = uuid.uuid4().hex
        tool = self._done_title(session)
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

    async def answer_hook(self, req):
        """Claude Code's background Stop hook: the question the app shows after the turn becomes a card with its choices.
        The turn is already over, so the card holds nothing up, and the answer wakes Claude."""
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
        key = ("claude", sid)
        # The async Stop hook runs beside this one and can come in after it.
        until = time.monotonic() + ASK_GRACE
        while key not in self.asked and self.sessions.get(key, {}).get("status") == "working" and time.monotonic() < until:
            await asyncio.sleep(0.1)
        asked, session = self.asked.pop(key, None), self.sessions.get(key)
        if not asked or not session or len(self.pending) >= 30:
            return web.json_response({})
        questions = [{"question": asked["text"], "header": "", "options": asked["options"], "multiSelect": False}]
        decision = await self._question_card(req, "claude", event, session, questions, CLAUDE_TIMEOUT, reply=True, notify=False)
        if not decision or decision["behavior"] != "allow":
            return web.json_response({})
        text = decision["updatedInput"]["answers"][asked["text"]]
        line = next((o["description"] for o in asked["options"] if approvals._quoted(o["label"]) == text), "")
        return web.json_response({"answer": (
            f"The user answered your question \"{asked['text']}\" from DashHub: {text}{f' ({line})' if line else ''}\n"
            "Take it as their next message and go on with it now.")})

    async def _question_card(self, req, agent, event, session, questions, wait, reply=False, notify=True, finish=None):
        """Shows questions with their choices and waits. The decision, or None when they are left to the agent."""
        options, decisions = approvals.question_choices()
        if reply:
            options, decisions = [o for o in options if o["id"] == "defer"], {"defer": None}
        request_id, detail = uuid.uuid4().hex, questions[0]["question"]
        pending = {
            "key": (agent, session["id"]), "answer": asyncio.get_running_loop().create_future(), "decisions": decisions,
            "transport": req.transport, "event": {**event, "tool_input": {}}, "agent": agent, "at": time.time(),
            "expires": time.monotonic() + wait, "held": not reply, "finish": finish, **({"reply": True} if reply else {}),
            "public": {"id": request_id, "kind": "question", "tool": self.t("agents.question"), "detail": detail,
                       "cwd": str(event.get("cwd") or "")[:2048], "app": NAMES[agent], "project": session["project"], "questions": questions,
                       "other": bool(self.config.get("free_answer", True)) and not finish or any(not q["options"] for q in questions), "options": options,
                       **({"machine": session["machine"]} if session.get("machine") else {}),
                       "since": round(time.time()), "expires": round(time.time() + wait)},
        }
        self.pending[request_id] = pending
        outcome = "disconnected"
        try:
            self._emit()
            if notify and self.config.get("notify_approval", True):
                self.notify(self.t("agents.who_is_waiting_for_your_answer", who=NAMES[agent]), f"{session['project']} · {self.t('agents.question')}",
                            NAMES[agent], sticky=True, approval_id=request_id, open={"agent": agent, "id": session["id"]}, kind="attention")
            decision, outcome = await self._wait(req, pending)
            return decision
        finally:
            self._close(request_id, pending, outcome)

    async def question_hook(self, req):
        """The hook before a tool, for a question an agent is about to ask, and the forms of MCP servers in Claude Code. The agent
        shows nothing until this ends, so at the PC it is short. An answer replaces the question."""
        if req.remote not in LOCAL or req.headers.get("Origin"):
            raise web.HTTPForbidden()
        if req.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        try:
            event = await req.json()
        except ValueError:
            raise web.HTTPBadRequest()
        agent = req.match_info["name"].split("-")[0]
        sid = event.get("session_id") if isinstance(event, dict) else None
        if not isinstance(sid, str) or not sid or len(sid) > 200:
            raise web.HTTPBadRequest()
        event.pop("remote", None)
        elicited = event.get("hook_event_name") == "Elicitation"
        if agent != "codex":
            self.hooked.add(agent)
            if not elicited:
                self._event(agent, event)
        elif not self.config.get("codex", True):
            return web.json_response({})
        if str(event.get("entrypoint") or "").startswith("sdk"):
            return web.json_response({})
        fields = []
        if elicited:
            schema = event.get("requested_schema")
            fields = approvals.form(schema, str(event.get("message") or "").strip()[:600]) if isinstance(schema, dict) and event.get("mode") != "url" else []
            questions = [field["question"] for field in fields]
        else:
            questions = approvals.asked(event.get("tool_input"))
        if not questions:
            if elicited:
                self._event(agent, event)
            return web.json_response({})
        session = self._session(agent, sid)
        self._origin(session, event)
        if event.get("cwd") and session["project"] == "Session":
            session["project"] = project_of(str(event["cwd"])[:2048])
        decision = None
        why = await self._hand_back() if self.config.get("hold_questions", True) else "off"
        shown = not why and len(self.pending) < 30
        self._set(session, "waiting", questions[0]["question"][:200], quiet=shown or why in ("off", "present"))
        # Left to the agent, the question stays in sight with its choices.
        session["choices"] = [o["label"][:60] for o in questions[0]["options"]][:4]
        if shown:
            wait = QUESTION_TIMEOUT if await self._away() else APPROVAL_TIMEOUT
            if isinstance(event.get("wait"), (int, float)) and event["wait"] > 0:
                wait = min(wait, event["wait"])
            finish = (lambda answers: approvals.form_content(fields, answers)) if elicited else None
            decision = await self._question_card(req, agent, event, session, questions, wait, finish=finish)
        if not decision:
            self._emit(soon=True)
            return web.json_response({})
        if elicited:
            accepted = decision["behavior"] == "allow"
            return web.json_response({"hookSpecificOutput": {"hookEventName": "Elicitation", "action": "accept" if accepted else "decline",
                                                             **({"content": decision["content"]} if accepted else {})}})
        return web.json_response({"answer": approvals.answered(decision)})

    async def _blocked_card(self, req, key, session, event, tool, detail):
        """Auto mode blocked the last call of the turn. Claude Code asks about it itself, but only once the turn is over and
        without a hook that could answer. The end of the turn is held here instead: Allow sends Claude back to repeat the
        call, and unblock_hook lets that one through."""
        reason = str(event.get("reason") or "").strip()[:500]
        name = self.t("agents.blocked_by_auto_mode", tool=tool)
        # At the PC, Claude Code's own question waits for this card to end.
        wait = REPLY_TIMEOUT if await self._away() else APPROVAL_TIMEOUT
        options = [{"id": "allow", "label": self.t("agents.allow")}, {"id": "deny", "label": self.t("agents.deny")},
                   {"id": "defer", "label": self.t("agents.answer_in_the_agent")}]
        request_id = uuid.uuid4().hex
        pending = {
            "key": key, "answer": asyncio.get_running_loop().create_future(), "reply": True, "blocked": True,
            "decisions": {"allow": "allow", "deny": "deny", "defer": None}, "transport": req.transport, "event": event,
            "agent": "claude", "at": time.time(), "expires": time.monotonic() + wait,
            "public": {"id": request_id, "kind": "permission", "tool": name, "detail": f"{reason}\n\n{detail}" if reason else detail,
                       "cwd": str(event.get("cwd") or "")[:2048], "app": NAMES["claude"], "project": session["project"],
                       "options": options, "since": round(time.time()), "expires": round(time.time() + wait)},
        }
        self.pending[request_id] = pending
        outcome = "disconnected"
        try:
            self._emit()
            if self.config.get("notify_approval", True):
                self.notify(self.t("agents.who_is_waiting_for_permission", who=NAMES["claude"]), f"{session['project']} · {name}",
                            NAMES["claude"], sticky=True, approval_id=request_id, open={"agent": "claude", "id": key[1]}, kind="attention")
            decision, outcome = await self._wait(req, pending)
            if decision == "allow":
                self.grants[key] = (same_call(event), time.monotonic() + UNBLOCK_KEEP)
                if armed := self._sync_grants():
                    await armed
                asyncio.get_running_loop().call_later(UNBLOCK_KEEP + 1, self._sync_grants)
                return web.json_response({"decision": "block", "reason": (
                    f"The user saw the {tool} call that auto mode blocked and allowed it in DashHub. It covers that exact call, once: "
                    "same input, same folder. Repeat it unchanged now. Nothing else that was blocked is allowed.")})
            if decision == "deny":
                return web.json_response({"decision": "block", "reason": (
                    f"The user saw the {tool} call that auto mode blocked and refused it in DashHub. Don't run it or do the same thing "
                    "another way. End the turn with one short sentence on what is left undone.")})
            return web.json_response({})
        finally:
            self.blocked.pop(key, None)
            self._close(request_id, pending, outcome)

    def _sync_grants(self):
        """Adds the hook that lets an allowed call through, or removes it when no Allow is left to use."""
        now = time.monotonic()
        self.grants = {key: grant for key, grant in self.grants.items() if grant[1] > now}
        # Not only when it changes: something else may have rewritten the settings of Claude Code since.
        if self.grants or install.UNBLOCK:
            install.UNBLOCK = bool(self.grants)
            return asyncio.get_running_loop().run_in_executor(None, install.sync_unblock, self.host.settings["port"])

    async def brief_hook(self, req):
        if req.remote not in LOCAL or req.headers.get("Origin"):
            raise web.HTTPForbidden()
        return web.json_response({"on": bool(self.config.get("report_steps")) and self.host.enabled(self)})

    async def unblock_hook(self, req):
        if req.remote not in LOCAL or req.headers.get("Origin"):
            raise web.HTTPForbidden()
        if req.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType()
        try:
            event = await req.json()
        except ValueError:
            raise web.HTTPBadRequest()
        if not isinstance(event, dict) or event.get("hook_event_name") != "PreToolUse":
            raise web.HTTPBadRequest()
        key = ("claude", str(event.get("session_id")))
        call, until = self.grants.get(key, (None, 0))
        if event.get("agent_id") or event.get("cut") or call != same_call(event) or time.monotonic() >= until:
            return web.json_response({})
        del self.grants[key]
        self._sync_grants()
        return web.json_response({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": "Allowed by the user in DashHub",
        }})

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
        for private in ("transcript_path", "agent_transcript_path", "config_dir", "measured", "began"):
            event.pop(private, None)
        event.update(machine=pc, remote=True)
        if agent == "grok":
            event = relay_normalize(event)
        else:
            event["tool_response"] = relay_changes(event.get("tool_input"), event.get("tool_response"))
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
        if pending["public"].get("reply"):
            decision = self._reply_text(choice, body)
            pending["outcome"] = "answered"
        elif kind == "question" and choice == "answer":
            try:
                decision = approvals.answer(pending["agent"], pending["event"], pending["public"]["questions"], body.get("answers"))
                if pending.get("finish"):
                    decision["content"] = pending["finish"](body["answers"])
            except ValueError:
                raise web.HTTPBadRequest(text=self.t("agents.invalid_answer"))
        elif choice in pending["decisions"]:
            decision = pending["decisions"][choice]
            if kind == "plan" and choice == "changes":
                message = body.get("message")
                if not isinstance(message, str) or not message.strip():
                    raise web.HTTPBadRequest(text=self.t("agents.say_what_to_change"))
                decision = {**decision, "message": message.strip()[:4000]}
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
            observe(kind, session["agent"], session["id"], "" if session["project"] in ("Session", "Codex") else session["project"],
                    event_id, min(at, now), cwd="" if session.get("remote") or session.get("machine") else session.get("cwd", ""), **counts)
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
        for own in ("measured", "began", "written_over"):
            event.pop(own, None)
        if event.get("tool_name") and event.get("hook_event_name") in ("PreToolUse", *TOOL_DONE):
            await self._watch(agent, event)
        self._event(agent, event)
        return web.json_response({"ok": True})

    async def _watch(self, agent, e):
        """Reads the files a call names before and after it, when the agent does not report its own changes."""
        if not getattr(self.host, "activity_agent_marker", None):
            self.watched.clear()
            return
        if e.get("remote") or e.get("machine"):
            return
        tool, args = str(e["tool_name"]), e.get("tool_input")
        key = (agent, str(e.get("session_id"))[:200], str(e.get("tool_use_id") or edits.digest(tool, args)))
        if e["hook_event_name"] == "PreToolUse":
            own = agent == "claude" and tool != "PowerShell" and not tool.startswith("mcp__")
            paths = [] if own else edits.targets(tool, args, e.get("cwd"))
            began = time.time()
            self.watched[key] = (began, await asyncio.to_thread(edits.snapshot, paths) if paths else {})
            while len(self.watched) > MAX_WATCHES or sum(len(t or "") for _, f in self.watched.values() for t in f.values()) > MAX_WATCHED_TEXT:
                self.watched.popitem(last=False)
            return
        began, before = self.watched.pop(key, (None, {}))
        e["began"] = began
        # A command that failed halfway may have written files. An edit tool that failed wrote nothing.
        if before and (e["hook_event_name"] == "PostToolUse" or edits.is_shell(tool, args)) and not edits.reported(e.get("tool_response")):
            e["measured"] = await asyncio.to_thread(edits.since, before)
        elif agent == "amp" and "create" in tool.lower():
            # Amp calls no hook before a tool, so only the age of the file tells a new one from one written over.
            e["written_over"] = await asyncio.to_thread(edits.written_over, edits.targets(tool, args, e.get("cwd")))

    def _changes(self, agent, e):
        tool, args = str(e.get("tool_name") or ""), e.get("tool_input")
        shell, done = edits.is_shell(tool, args), e.get("hook_event_name") == "PostToolUse"
        if not (done or e.get("measured") or shell and e.get("hook_event_name") == "PostToolUseFailure"):
            return [], False, False
        said = edits.reported(e.get("tool_response"))
        command = edits.command_of(args) if shell else ""
        # Claude can give up on the changes of one folder and still report those of the others.
        place = (agent, str(e.get("cwd")))
        if shell and said is not None:
            self.shell_diffs.add(place)
        elif shell and e.get("tool_response"):
            self.shell_diffs.discard(place)
        found = said if said is not None else e.get("measured") or []
        silent = done and tool == "Bash" and place in self.shell_diffs
        writes = shell and said is None and (edits.writes_more(command) if found else not silent and edits.may_write(command))
        if shell and edits.moves(command):
            writes, found = edits.may_write(command), []
        elif not shell and said is None and not found and ("measured" not in e or agent in UNWAITED):
            found = edits.from_tool(args, tool)
            if e.get("cut") or e.get("written_over"):
                found = [c._replace(added=None, removed=None) for c in found]
        return [c for c in found if c.added is None or c.added or c.removed or not shell and c.lines], writes, shell

    def _count_edit(self, s, event_id, changes, writes=False, began=None, at=None, sub="", in_turn=False):
        """Tells Activity how many lines a call added and removed. A command that ran while another agent edited the same file
        reports those lines too, so what was already counted since it began is taken off. in_turn is for an agent that runs its
        own calls one after the other: its previous edit can be heard of late but never happened during this one."""
        now, caller = time.time(), (s["agent"], s["id"], sub)
        if (*caller, event_id) in self.counted_calls:
            return
        self._remember((*caller, event_id), now)
        counts, files = Counter(), []
        for c in changes:
            if edits.skipped(c.file):
                continue
            if c.file:
                files.append(c.file)
            if c.added is None:
                counts["unmeasured"] += 1
                continue
            added, removed, key = c.added, c.removed, c.file.replace("\\", "/").casefold()
            seen = self.counted.pop(key, [])
            if began is not None:
                during = [row for row in seen if row[0] >= began and not (in_turn and row[3] == caller)]
                added = max(0, added - sum(row[1] for row in during))
                removed = max(0, removed - sum(row[2] for row in during))
            self.counted[key] = [*seen[-20:], (at or now, added, removed, caller)]
            if added or removed:
                counts.update(edits=1, added=added, removed=removed)
        while len(self.counted) > 500:
            self.counted.popitem(last=False)
        if counts["edits"]:
            self._activity_marker("edit", s, event_id, at, files=files, **{k: counts[k] for k in ("edits", "added", "removed")})
        if counts["unmeasured"] or writes:
            self._activity_marker("unmeasured", s, event_id, at, files=files, edits=counts["unmeasured"] or 1)

    def _remember(self, key, value):
        self.counted_calls[key] = value
        while len(self.counted_calls) > 1000:
            self.counted_calls.popitem(last=False)

    def _event(self, agent, e):
        sid, name = e.get("session_id"), e.get("hook_event_name")
        if not isinstance(sid, str) or not sid or len(sid) > 2048 or not name:
            return
        if str(e.get("entrypoint") or "").startswith("sdk"):
            # A scripted run stays out of the session list. Its edits still count.
            changes, writes, shell = self._changes(agent, e)
            if (changes or writes) and getattr(self.host, "activity_agent_marker", None) and not self._elsewhere(e):
                cwd = str(e.get("cwd") or "")[:2048]
                self._count_call({"agent": agent, "id": sid, "project": project_of(cwd) if cwd else "Session", "cwd": cwd,
                                  "remote": e.get("remote"), "machine": e.get("machine")}, e, changes, writes, shell)
            return
        key = (agent, sid)
        if name == "SessionEnd":
            self.blocked.pop(key, None)
            self.asked.pop(key, None)
            if self.grants.pop(key, None):
                self._sync_grants()
            self._settle(key, outcome="disconnected")
            self._settle(key, outcome="disconnected", replies=True)
            ended = self.sessions.get(key)
            self.briefs.pop(key, None)
            if ended and agent == "copilot":
                self._copilot_edits(ended, self._copilot(ended))
            if ended and ended.get("log"):
                for sub in ended.get("subagents", {}).values():
                    self._sub_done(ended, sub, status="unknown")
                for flow in ended.get("workflows", []):
                    self._lose(flow)
                self._set(ended, "ended", quiet=True)
            else:
                self.sessions.pop(key, None)
            return self._emit(soon=True)
        if name in TURN_EVENTS or name in TOOL_DONE:
            self._settle(key, str(e.get("agent_id") or ""), e if name in TOOL_DONE else None, prompt=e.get("prompt_id"),
                         same=name != "UserPromptSubmit", request=e.get("request_id"))
        if name in ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure") and not e.get("agent_id"):
            # The session went on in the terminal. A late async hook of the turn that just ended is not that, hence the second.
            self._settle(key, before=time.time() - 1, replies=True)
        if agent == "claude" and not e.get("agent_id"):
            if name == "PermissionDenied" and self.config.get("unblock", True) and not e.get("remote") and not e.get("machine") \
                    and e.get("permission_mode") != "plan":
                # In plan mode Claude Code ignores the "allow" of a hook, so the button would do nothing.
                self.blocked[key] = e
            elif name == "UserPromptSubmit" or name == "PreToolUse" and not only_looks(e) \
                    and e.get("tool_use_id") != self.blocked.get(key, {}).get("tool_use_id"):
                # Claude found something else to do. Only looking at files doesn't count: it often does before it says it is blocked.
                self.blocked.pop(key, None)
            grant = self.grants.get(key)
            # Anything else Claude does first could change what the allowed call runs. The Stop of the held turn can come in late.
            if grant and (name == "UserPromptSubmit" or name == "PreToolUse" and not only_looks(e) and same_call(e) != grant[0]
                          or name == "Stop" and time.monotonic() > grant[1] - UNBLOCK_KEEP + 2):
                del self.grants[key]
                self._sync_grants()
        if name in ("PreCompact", "PostCompact") and e.get("trigger") != "manual" \
                and self.sessions.get(key, {}).get("status") not in ("working", "approval"):
            # Claude Code compacts a conversation left alone for an hour. No turn is running, so no Stop would follow.
            return
        s = self._session(agent, sid)
        s["seen"] = time.time()
        if name == "SessionStart" and e.get("source") == "resume":
            self.resumed[key] = s["seen"]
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
        if agent != "claude" or key not in self.transcripts:
            self._plan(sub or s, (*key, str(e.get("agent_id") or "")), e, name)
        if name in ("SubagentStart", "SubagentStop"):
            return self._emit(soon=True)
        if not sub:
            self._details(s, e, name)
        status = CLAUDE_EVENTS.get(name)
        detail = ""
        if name == "PermissionRequest":
            detail = what(e, asks=True)
        elif name in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
            if name == "PostToolUse" and str(e.get("tool_name") or "").endswith("ccd_turn__wrap_up") and not sub:
                # The app shows this question after the turn stops, so Stop turns it into a wait.
                s["ask"] = approvals.end_of_turn(e.get("tool_input"))
            if sub:
                detail = f"{sub['name'] or sub['type']}: {sub['detail']}"[:90]
            else:
                state = {"PreToolUse": "running", "PostToolUse": "done"}.get(name, "error")
                self._call(s, str(e.get("tool_use_id") or ""), what(e), state, tools.act(e["tool_name"], e.get("tool_input")), e.get("error"))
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
            self.asked.pop(key, None)
        elif name == "Stop" and s.get("ask"):
            asked = self.asked[key] = s.pop("ask")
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
        changes, writes, shell = self._changes(agent, e)
        shown = [c for c in changes if c.file and (c.lines or c.added or c.removed)][:10 if shell else 200]
        if status and not shown:
            # The turn that starts a workflow ends at once and Claude takes over when it is done: only that end is worth a notification.
            self._set(s, status, detail, quiet=status == "done" and (key in self.blocked or key in self.launched and bool(self._flow(s))))
        for change in shown:
            s["status"] = "working"
            self._edit(s, change, by=sub and (sub["name"] or sub["type"]))
        if status or shown:
            self._emit(soon=status not in ("approval", "waiting"))
        if getattr(self.host, "activity_agent_marker", None):
            if name == "UserPromptSubmit" and not sub:
                self._activity_marker("task", s, e.get("prompt_id") or f"prompt:{time.time():.0f}")
            # Copilot writes the exact numbers of its own edits in its log, read by _copilot.
            logged = agent == "copilot" and not shell and (sources.copilot_folder(sid) / "events.jsonl").exists()
            if (changes or writes) and not logged and not self._elsewhere(e):
                self._count_call(s, e, changes, writes, shell)

    def _count_call(self, s, e, changes, writes, shell):
        self._count_edit(s, self._call_id(e), changes, writes, e.get("began") if shell or e.get("measured") else None,
                         sub=str(e.get("agent_id") or ""), in_turn=shell and not e.get("measured"))

    @staticmethod
    def _elsewhere(e):
        # An MCP tool with a path and a text may write anywhere, so only a file seen to change counts.
        return str(e.get("tool_name")).startswith("mcp__") and not e.get("measured")

    def _call_id(self, e):
        if e.get("tool_use_id"):
            return str(e["tool_use_id"])
        # Without an id from the agent, the same call twice within a few seconds is one call sent by two hooks.
        now, digest = time.time(), edits.digest(e.get("tool_name"), e.get("tool_input"))
        first = self.counted_calls.get(digest, 0)
        if not 0 <= now - first < 4:
            first = now
            self._remember(digest, now)
        return f"{digest}:{first}"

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
            for old in ("fails", "stage", "act"):
                s.pop(old, None)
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

    def _claude_limits(self, found):
        before, now = self.claude_usage, int(time.time())
        self.claude_usage = {**before, **found, "stale": False, "at": now}
        # The status line repeats the same reading several times a minute, and the file does not need its time to the second.
        if self.claude_usage != {**before, "at": now} or now - self.usage_saved >= 60:
            self.usage_saved = now
            write_json(self.store, self.claude_usage)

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
            self._claude_limits(usage)
            self._emit(soon=True)
        return web.json_response({"ok": True, "language": i18n.current()})


    def _codex_paths(self, home, now):
        root = os.path.join(home, "sessions")
        if now - self.codex_swept >= CODEX_SWEEP:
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
                if path not in self.files:
                    self.codex_sizes[path] = size
                continue
            first = path not in self.files
            tail = max(0, size - 400_000)
            offset = self.files.get(path, min(tail, self.codex_sizes.pop(path, tail)))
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
        observed = bool(getattr(self.host, "activity_agent_marker", None))
        if self.codex_usage[1] is None and self.codex_sought != self.codex_swept:
            self.codex_sought = self.codex_swept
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
                # A fork starts with a copy of the whole earlier session, stamped with the time of the fork.
                counting = observed and stamp >= self.codex_forks.get(path, 0)
                if isinstance(payload.get("cwd"), str) and payload["cwd"] and not parent:
                    s["project"], s["cwd"] = project_of(payload["cwd"]), payload["cwd"][:2048]
                if o.get("type") == "turn_context" and not parent:
                    s.update({k: str(payload[k])[:60] for k in ("model", "effort") if isinstance(payload.get(k), str) and payload[k]})
                target = sub or s
                if not parent and o.get("type") == "response_item" and kind in ("custom_tool_call", "function_call", "local_shell_call"):
                    s["tool"] = str(payload.get("name") or "shell")[:60]
                if o.get("type") == "response_item" and kind in ("custom_tool_call", "function_call", "local_shell_call"):
                    patch = edits.patch_text(payload.get("input") or payload.get("arguments"))
                    proposed = edits.from_patch(patch) if patch else []
                    for change in proposed:
                        seen = max(seen, stamp)
                        self._edit(s, change, by=sub and (sub["name"] or sub["type"]))
                    call = str(payload.get("call_id") or "")
                    if counting and call and (proposed or edits.may_write(tools.shell_text(payload))):
                        self.codex_calls[(path, call)] = proposed
                        while len(self.codex_calls) > 200:
                            self.codex_calls.popitem(last=False)
                    text = tools.line(payload.get("name") or "shell", payload.get("arguments") or payload.get("input")
                                      or payload.get("action"), s.get("cwd", ""))
                    self._call(target, str(payload.get("call_id") or ""), text, "running",
                               tools.act(payload.get("name") or "shell", payload.get("arguments") or payload.get("input") or payload.get("action")))
                    planned = tools._args(payload.get("arguments")) if payload.get("name") == "update_plan" else tools.code_plan(str(payload.get("input") or ""))
                    if planned:
                        place = (*key, filename[-36:] if parent else "")
                        self.plans[place] = progress.call(self.plans.get(place), "update_plan", planned, stamp)
                        self._show_plan(target, self.plans[place])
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
                    call = str(payload.get("call_id") or "")
                    if (proposed := self.codex_calls.pop((path, call), None)) is not None and counting and not failed:
                        self._count_edit(s, call, proposed, not proposed, at=stamp_of(o.get("timestamp")))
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
                if kind in ("task_started", "turn_started"):
                    for old in ("fails", "stage", "act"):
                        target.pop(old, None)
                if kind in ("task_started", "turn_started") and (place := (*key, filename[-36:] if parent else "")) in self.plans:
                    self.plans[place] = progress.prompted(self.plans[place])
                    self._show_plan(target, self.plans[place])
                if counting:
                    item = payload.get("item") if kind == "item_completed" and isinstance(payload.get("item"), dict) else {}
                    if kind in ("task_started", "turn_started") and not parent:
                        self._activity_marker("task", s, payload.get("turn_id"), stamp_of(o.get("timestamp")))
                    elif kind == "patch_apply_end" or item.get("type") == "FileChange":
                        # Codex confirms the patch between the call and its output, so the proposed text is no longer needed.
                        for known in [k for k, patched in self.codex_calls.items() if k[0] == path and patched]:
                            del self.codex_calls[known]
                        if payload.get("success") is True or item.get("status") == "completed":
                            self._count_edit(s, payload.get("call_id") or item.get("id"), edits.from_codex((item or payload).get("changes")),
                                             at=stamp_of(o.get("timestamp")))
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
                        if sub["status"] != "working":
                            sub["began"] = time.time()
                            sub.pop("took", None)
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
                row = json.loads(head)
                meta = row.get("payload") or {}
                if meta.get("forked_from_id"):
                    self.codex_forks[path] = stamp_of(row.get("timestamp")) + FORK_COPY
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
        done = []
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
                if edits.names_skipped(data.get("arguments")):
                    self.copilot_skips.add(call_id)
                self._call(s, call_id, tools.line(data.get("toolName"), data.get("arguments"), s.get("cwd", "")), "running",
                           tools.act(data.get("toolName"), data.get("arguments")))
            elif o.get("type") == "tool.execution_complete":
                self._call(s, call_id, "-", "done" if data.get("success", True) else "error")
                metrics = (data.get("toolTelemetry") or {}).get("metrics") or {}
                plus, minus = metrics.get("linesAdded"), metrics.get("linesRemoved")
                if call_id in self.copilot_skips:
                    self.copilot_skips.discard(call_id)
                elif data.get("success", True) and type(plus) is int and type(minus) is int and (plus or minus):
                    done.append((call_id, stamp_of(o.get("timestamp")), plus, minus))
                used, limit = metrics.get("context_current_tokens"), metrics.get("context_token_limit")
                if used and limit:
                    s["tokens"] = {"used": int(used), "size": int(limit), "pct": min(100, round(used * 100 / limit))}
            elif isinstance(data.get("totalPremiumRequests"), (int, float)):
                s["premium"] = data["totalPremiumRequests"]
        return done

    def _copilot_edits(self, s, done):
        for call_id, at, added, removed in done or ():
            self._activity_marker("edit", s, call_id, at, edits=1, added=added, removed=removed)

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
        folders = [Path(home) / "sessions" for home in (os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude", *install.EXTRA_HOMES.get("claude", ()))]
        try:
            stamps = {f: f.stat().st_mtime for folder in folders for f in folder.glob("*.json")}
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

    def _claude_live(self, sid):
        """What Claude Code says of a session it has open: (busy, waiting or idle, since when)."""
        found = None, 0
        for file, (_, known) in list(self.session_infos.items()):
            if known.get("sessionId") != sid:
                continue
            try:
                info = json.loads(file.read_text("utf-8"))
                state, at = info.get("status"), float(info.get("statusUpdatedAt") or 0) / 1000
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            if info.get("sessionId") == sid and at >= found[1]:
                found = state, at
        return found

    def _claude_closed(self):
        """A window closed or a process killed may send no SessionEnd, but its session leaves the list of Claude Code."""
        listed = {str(info.get("sessionId") or "") for _, info in self.session_infos.values()}
        for sid in self.claude_open - listed:
            if self.sessions.get(("claude", sid), {}).get("status", "ended") != "ended":
                self._event("claude", {"hook_event_name": "SessionEnd", "session_id": sid})
        self.claude_open = listed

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
                self._claude_limits(found)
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
            if (not accounts_on or "codex" in self.usage_backoff) and time.time() - self.codex_read_at > CODEX_APP_EVERY and os.path.isdir(home):
                self.codex_read_at = time.time()
                if await asyncio.to_thread(codex_app.executable):
                    self.codex_task = asyncio.create_task(self._codex_refresh())
        await asyncio.to_thread(self._claude_names)
        self._claude_closed()
        await asyncio.to_thread(self._ponytail)
        for key, s in list(self.sessions.items()):
            if s["status"] == "ended":
                continue
            if key[0] == "copilot":
                self._copilot_edits(s, await asyncio.to_thread(self._copilot, s))
            elif key[0] == "gemini":
                await asyncio.to_thread(self._gemini, key, s)
            elif self._flow(s):
                self._scan(key)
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
        asking = {pending["key"] for pending in self.pending.values()}
        for key, s in list(self.sessions.items()):
            if key[0] == "claude" and s["status"] in ("working", "approval") and key not in asking \
                    and all(sub["status"] != "working" for sub in s.get("subagents", {}).values()):
                state, at = self._claude_live(key[1])
                if state == "idle" and now - max(at, s.get("seen", 0), s["since"]) > AT_REST:
                    # An interrupted turn calls no Stop hook.
                    self._set(s, "idle", quiet=True)
                elif state == "busy" and s["status"] == "approval" and at > s["since"]:
                    self._set(s, "working", quiet=True)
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
        if force or now >= self.codexbar_look:
            self.codexbar_exe, self.codexbar_look = await asyncio.to_thread(quotas.codexbar_path), now + QUOTA_EVERY
        path = self.codexbar_exe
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
