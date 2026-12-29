import asyncio
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE), str(HERE.parent)]
home = tempfile.mkdtemp()
os.environ.update(HOME=home, USERPROFILE=home, DASHHUB_DATA=tempfile.mkdtemp())
for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "GROK_HOME", "VIBE_HOME", "KIMI_CODE_HOME", "GROK_HOOK_EVENT", "XDG_DATA_HOME",
             "XDG_CONFIG_HOME", "MINIMAX_API_KEY", "MINIMAX_CODING_API_KEY", "CLINE_API_KEY", "KIMI_CODE_API_KEY", "OPENCODE_GO_API_KEY"):
    os.environ.pop(name, None)

import approval_hook as relay  # noqa: E402
from agents import accounts, approvals, install, quotas  # noqa: E402
from agents import plugin as agents  # noqa: E402
from dashhub.routes import base  # noqa: E402

PORT = 47615
H = Path(home)

(H / ".qwen").mkdir()
mine = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "my-check"}]}]}, "theme": "dark"}
(H / ".qwen" / "settings.json").write_text(json.dumps(mine), "utf-8")
for agent in ("qwen", "workbuddy", "commandcode", "droid", "auggie", "zcode"):
    assert not install.change_hooks([agent], PORT), agent
    assert install.inspect(agent, PORT)["state"] == "installed", agent
qwen = json.loads((H / ".qwen" / "settings.json").read_text("utf-8"))
assert qwen["theme"] == "dark" and qwen["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == "my-check"
assert any("qwen 47615 PermissionRequest" in h["command"] for g in qwen["hooks"]["PermissionRequest"] for h in g["hooks"])
auggie = json.loads((H / ".augment" / "settings.json").read_text("utf-8"))["hooks"]
assert all(h["timeout"] >= 1000 for g in auggie["Stop"] for h in g["hooks"])
zcode = json.loads((H / ".zcode" / "cli" / "config.json").read_text("utf-8"))["hooks"]
assert zcode["enabled"] is True and "PermissionRequest" in zcode["events"]
assert all("matcher" not in g for g in json.loads((H / ".commandcode" / "settings.json").read_text("utf-8"))["hooks"]["Stop"])
for agent in ("qwen", "workbuddy", "commandcode", "droid", "auggie", "zcode"):
    assert not install.change_hooks([agent], PORT, remove=True), agent
    assert install.inspect(agent, PORT)["state"] == "absent", agent
assert json.loads((H / ".qwen" / "settings.json").read_text("utf-8")) == mine

for agent in ("grok", "kiro", "pi"):
    assert not install.change_hooks([agent], PORT), agent
    assert install.inspect(agent, PORT)["state"] == "installed", agent
kiro = json.loads(install.config_path("kiro").read_text("utf-8"))
assert kiro["version"] == "v1" and {h["trigger"] for h in kiro["hooks"]} == set(install.KIRO_EVENTS)
assert "{RELAY}" not in install.config_path("pi").read_text("utf-8")
grok = json.loads(install.config_path("grok").read_text("utf-8"))["hooks"]
assert "PermissionRequest" not in grok and "grok 47615 PreToolUse" in grok["PreToolUse"][0]["hooks"][0]["command"]

folder = install.cline_folders()[0]
folder.mkdir(parents=True)
suffix = ".ps1" if sys.platform == "win32" else ""
(folder / f"TaskStart{suffix}").write_text("echo mine", "utf-8")
assert "cline" in install.change_hooks(["cline"], PORT)
assert install.hook_status(PORT)["cline"]["state"] == "error"
(folder / f"TaskStart{suffix}").unlink()
assert not install.change_hooks(["cline"], PORT) and install.inspect("cline", PORT)["state"] == "installed"
if sys.platform != "win32":
    assert os.access(folder / "PreToolUse", os.X_OK)
assert not install.change_hooks(["cline", "grok", "kiro", "pi"], PORT, remove=True)
assert not any(folder.iterdir()) and install.inspect("cline", PORT)["state"] == "absent"

(H / ".kimi-code").mkdir()
config = '[model]\nname = "kimi"\n'
install.config_path("kimi").write_text(config, "utf-8")
for agent in ("kimi", "vibe"):
    assert install.inspect(agent, PORT)["state"] == "absent"
    assert not install.change_hooks([agent], PORT) and not install.change_hooks([agent], PORT)
    assert install.inspect(agent, PORT)["state"] == "installed"
    text = install.config_path(agent).read_text("utf-8")
    assert text.count(install.BEGIN) == 1
    if sys.version_info >= (3, 11):
        import tomllib
        hooks = tomllib.loads(text)["hooks"]
        assert all(set(h) == ({"event", "command", "timeout"} if agent == "kimi" else {"name", "type", "command", "timeout"}) for h in hooks)
    assert install.inspect(agent, 1)["state"] == "outdated"
    assert not install.change_hooks([agent], PORT, remove=True)
assert install.config_path("kimi").read_text("utf-8") == config

work = H / ".claude-work"
(work / "projects").mkdir(parents=True)
(H / ".claude-mem").mkdir()
assert [p.name for p in install.claude_homes()] == [".claude", ".claude-work"]
assert not install.change_hooks(["claude"], PORT)
assert "approval_hook.py" in (work / "settings.json").read_text("utf-8")
assert not install.change_hooks(["claude"], PORT, remove=True)

event = relay.normalize({"hookEventName": "PreToolUse", "sessionId": "g1", "toolName": "run", "toolInput": {"command": "ls"},
                         "workspaceRoot": "/w"})
assert (event["hook_event_name"], event["session_id"], event["tool_input"], event["cwd"]) == ("PreToolUse", "g1", {"command": "ls"}, "/w")
cline, name = relay.cline_event({"taskId": "t9", "workspaceRoots": ["/p"], "postToolUse": {"tool": "write_to_file", "parameters": {"path": "a"},
                                                                                           "success": False}}, "PostToolUse")
cline = relay.normalize(cline, name)
assert (name, cline["session_id"], cline["tool_name"], cline["cwd"]) == ("PostToolUseFailure", "t9", "write_to_file", "/p")
assert relay.cline_event({}, "TaskComplete")[1] == "Stop" and relay.reply("cline", "PreToolUse", None) == {"cancel": False}
allow = {"hookSpecificOutput": {"decision": {"behavior": "allow"}}}
deny = {"hookSpecificOutput": {"decision": {"behavior": "deny", "message": "no"}}}
assert relay.reply("antigravity", "PermissionRequest", allow) == {"decision": "allow"}
assert relay.reply("antigravity", "PermissionRequest", deny) == {"decision": "deny", "reason": "no"}
assert relay.reply("antigravity", "PermissionRequest", None) == {"decision": "ask"}
assert relay.reply("kiro", "PermissionRequest", allow) == allow and relay.reply("vibe", "Stop", None) is None
os.environ["GROK_HOOK_EVENT"] = "PreToolUse"
assert relay.borrowed("claude") == "grok" and relay.borrowed("codex") == "codex"
install.config_path("grok").parent.mkdir(parents=True, exist_ok=True)
install.config_path("grok").write_text("{}", "utf-8")
assert relay.borrowed("cursor") is None
os.environ.pop("GROK_HOOK_EVENT")
assert relay.borrowed("claude") == "claude"

sent = []


class Link(io.BytesIO):
    settimeout = setsockopt = lambda *_: None
    recv = io.BytesIO.read

    def sendall(self, data):
        head, _, body = data.partition(b"\r\n\r\n")
        sent.append({"path": head.split()[1].decode(), "body": json.loads(body)})


relay.socket = SimpleNamespace(IPPROTO_TCP=6, TCP_NODELAY=1, create_connection=lambda *_: Link(
    b'HTTP/1.0 200 OK\r\n\r\n{"hookSpecificOutput": {"decision": {"behavior": "allow"}}}'))
out, stdin = io.StringIO(), sys.stdin
sys.stdin = SimpleNamespace(buffer=io.BytesIO(json.dumps({"conversationId": "a1", "toolCall": {"name": "run_command", "args": {}}}).encode()))
sys.stdout, real = out, sys.stdout
try:
    relay.main("antigravity", "1", "PreToolUse", "--machine=wsl:Ubuntu")
finally:
    sys.stdout, sys.stdin = real, stdin
assert sent[-1]["path"] == "/p/agents/antigravity-approval" and sent[-1]["body"]["hook_event_name"] == "PermissionRequest"


class Open(Link):
    parts = [b"HTTP/1.1 200 OK\r\nContent-Le", b"ngth: 61\r\n\r\n", b'{"hookSpecificOutput": {"decision"', b': {"behavior": "allow"}}}   ']
    recv = lambda self, _: self.parts.pop(0)


kept, relay.socket.create_connection = relay.socket.create_connection, lambda *_: Open()
stdin, sys.stdin = sys.stdin, SimpleNamespace(buffer=io.BytesIO(b'{"toolCall": {"name": "run_command", "args": {}}}'))
sys.stdout, real, heard = io.StringIO(), sys.stdout, None
try:
    relay.main("antigravity", "1", "PreToolUse")
    heard = sys.stdout.getvalue()
finally:
    sys.stdout, sys.stdin, relay.socket.create_connection = real, stdin, kept
assert json.loads(heard) == {"decision": "allow"} and not Open.parts, "an answer is whole at its length, before the link closes"
sent.pop()
assert sent[-1]["body"]["machine"] == "wsl:Ubuntu" and json.loads(out.getvalue()) == {"decision": "allow"}

now = time.time()
assert quotas.copilot_parse({"copilot_plan": "individual_pro", "quota_reset_date": "2027-01-01",
                             "quota_snapshots": {"premium_interactions": {"percent_remaining": 25, "unlimited": False},
                                                 "chat": {"unlimited": True}}})["windows"]["month"]["pct"] == 75
kimi = quotas.kimi_parse({"usage": {"limit": 100, "used": 40, "resetTime": "2027-01-01T00:00:00Z"},
                          "limits": [{"window": {"duration": 300, "timeUnit": "TIME_UNIT_MINUTE"}, "detail": {"limit": 10, "remaining": 9}}]})
assert kimi["windows"]["five_hour"]["pct"] == 10 and kimi["windows"]["week"]["pct"] == 40
mini = quotas.minimax_parse({"base_resp": {"status_code": 0}, "model_remains": [
    {"model_name": "video", "current_interval_used_percent": "90%"},
    {"model_name": "general", "current_interval_used_percent": "19%", "end_time": 1893456000000, "current_weekly_status": 3}]})
assert mini["windows"] == {"five_hour": {"pct": 19.0, "resets_at": 1893456000, "span": 18000}}
try:
    quotas.minimax_parse({"base_resp": {"status_code": 1004}})
    raise AssertionError("an error reply read as a plan")
except quotas.NotPlan:
    pass
assert set(quotas.opencode_parse({"rolling": {"percent": 5}, "weekly": {"percent": 30, "resetsAt": "2027-01-04T00:00:00Z"}})["windows"]) == {"five_hour", "week"}
assert quotas.cline_parse({"data": {"weekly": {"percentUsed": 12.5}}})["windows"]["week"]["pct"] == 12.5
assert quotas.cline_parse({"plan": None}) is None
kiro = quotas.kiro_parse({"subscriptionInfo": {"subscriptionTitle": "KIRO PRO"}, "usageBreakdownList": [
    {"resourceType": "CREDIT", "currentUsageWithPrecision": 60, "usageLimitWithPrecision": 200, "currentOverages": 10, "nextDateReset": 1893456000}]})
assert kiro["plan"] == "KIRO PRO" and kiro["windows"]["month"]["pct"] == 25
agy = quotas.antigravity_parse({"groups": [{"displayName": "Gemini", "buckets": [
    {"displayName": "Gemini Pro", "remaining": {"remainingFraction": 0.75}, "resetTime": "2027-01-01T00:00:00Z"}]}]}, now)
assert list(agy["windows"].values())[0]["pct"] == 25 and list(agy["windows"].values())[0]["label"] == "Gemini Pro"
for reader in ("kimi", "minimax", "opencodego", "cline", "kiro"):
    assert quotas.READERS[reader](now, get=lambda *_: (_ for _ in ()).throw(AssertionError(reader))) is None, reader
os.environ["XDG_CONFIG_HOME"] = str(H / ".config")
gh = H / ".config" / "github-copilot"
gh.mkdir(parents=True)
(gh / "apps.json").write_text(json.dumps({"github.com:Iv1": {"oauth_token": "gho_" + "a" * 36}}), "utf-8")
asked = []
quotas.copilot(now, get=lambda url, headers: asked.append(headers["Authorization"]) or {"quota_snapshots": {}})
assert asked == ["token gho_" + "a" * 36]

assert accounts.keychain_service(Path.home() / ".claude", False) == "Claude Code-credentials"
assert accounts.keychain_service(work, True).startswith("Claude Code-credentials-") and len(accounts.keychain_service(work, True)) == 32
calls = []
oauth = {"claudeAiOauth": {"accessToken": "t", "expiresAt": (now + 3600) * 1000}}
fake = lambda args, **_: calls.append(args) or SimpleNamespace(returncode=0, stdout=json.dumps(oauth).encode())
assert accounts.keychain_read("svc", fake)["accessToken"] == "t" and accounts.keychain_read("svc", fake)["accessToken"] == "t"
assert len(calls) == 1 and calls[0][:4] == ["/usr/bin/security", "find-generic-password", "-s", "svc"]
assert accounts.keychain_read("gone", lambda *a, **k: SimpleNamespace(returncode=44, stdout=b"")) is None

question = approvals.codex_question(json.dumps({"questions": [{"question": "Which mode?", "options": [{"label": "Local"}, {"label": "Cloud"}]}]}))
assert question == {"text": "Which mode?", "choices": ["Local", "Cloud"]} and approvals.codex_question("{}") is None
assert approvals.kind_of("kiro", {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "A?", "options": []}]}}) == "question"
options, results = approvals.choices("opencode", {"tool_name": "edit"})
assert "always" in {o["id"] for o in options} and results["always"]["remember"] == "session"
assert "always" not in {o["id"] for o in approvals.choices("opencode", {"tool_name": "edit"}, rules=False)[0]}

assert agents.wsl_path("wsl:Ubuntu", "/home/a/t.jsonl") == ("\\\\wsl.localhost\\Ubuntu\\home\\a\\t.jsonl" if sys.platform == "win32" else None)
assert agents.wsl_path(None, "/home/a/t.jsonl") == "/home/a/t.jsonl" and agents.wsl_path("wsl:x", "/a/../b") is None
assert agents.account_windows("codex", {"primary": {"used_percent": 12, "window_minutes": 300, "resets_at": 5}}) == {
    "five_hour": {"pct": 12, "resets_at": 5}}
settings = agents.remote_settings("192.168.1.2:47615", "k")
hook = settings["hooks"]["PermissionRequest"][0]["hooks"][0]
assert hook["type"] == "http" and hook["url"].startswith("http://192.168.1.2:47615/p/agents/remote") and hook["headers"]["Authorization"] == "Bearer k"

assert install.linux_path("C:\\Program Files\\DashHub\\dashhub.exe") == "/mnt/c/Program Files/DashHub/dashhub.exe"
root = H / "wslroot"
(root / "etc").mkdir(parents=True)
(root / "etc" / "wsl.conf").write_text("[boot]\nsystemd=true\n[automount]\nroot = /win/\n", "utf-8")
(root / "home" / "dev" / ".claude").mkdir(parents=True)
(root / "home" / "empty").mkdir(parents=True)
assert install.wsl_mount(root) == "/win/" and [h.name for h in install.wsl_homes("x", root)] == ["dev"]
line = install.wsl_make("Ubuntu", "/win/")("cmd", "approval_hook.py", "claude 1")
assert "--machine=wsl:Ubuntu" in line and "claude 1" in line
listing = lambda *a, **k: SimpleNamespace(returncode=0, stdout="Ubuntu\r\nbad name!\r\n".encode("utf-16-le"))
assert install.wsl_distros(listing) == (["Ubuntu"] if sys.platform == "win32" else [])


class Host:
    def __init__(self):
        self.state, self.notes, self.settings, self.data = {}, [], {"port": 1}, Path(os.environ["DASHHUB_DATA"])
        self.plugins = {}

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, *args, **kwargs):
        self.notes.append((*args, kwargs))

    def kick(self, *_):
        pass


class Request(dict):
    def __init__(self, body, query=None, pc=None):
        super().__init__(role="webhook")
        if pc:
            self["agent_pc"] = pc
        self.body, self.remote, self.headers, self.content_type = body, "192.168.1.9", {}, "application/json"
        self.match_info, self.query, self.transport, self.host = {"name": "remote"}, query or {}, None, "x"

    async def json(self):
        return self.body


async def main():
    host = Host()
    plugin = agents.Agents(host, HERE)
    plugin._refresh_hooks = lambda: None
    await plugin.start()
    try:
        plugin._event("claude", {"hook_event_name": "UserPromptSubmit", "session_id": "c1", "cwd": "/p/app", "session_title": "Fix  the build"})
        s = plugin.sessions[("claude", "c1")]
        assert s["title"] == "Fix the build"
        plugin._event("claude", {"hook_event_name": "StopFailure", "session_id": "c1", "error": "rate_limit"})
        assert s["status"] == "error" and s["detail"] == plugin.t("agents.stop_rate_limit")
        plugin._event("claude", {"hook_event_name": "Stop", "session_id": "c1", "background_tasks": [
            {"id": "1", "status": "running"}, {"id": "2", "status": "completed"}]})
        assert s["background"] == 1
        plugin._event("claude", {"hook_event_name": "Stop", "session_id": "c1", "background_tasks": []})
        assert "background" not in s
        plugin._event("vibe", {"hook_event_name": "Notification", "session_id": "v1", "notification_type": "question_asked", "message": "Which?"})
        assert plugin.sessions[("vibe", "v1")]["status"] == "waiting" and plugin.sessions[("vibe", "v1")]["detail"] == "Which?"
        plugin._event("vibe", {"hook_event_name": "Notification", "session_id": "v1", "notification_type": "approval_requested", "tool_name": "bash"})
        assert plugin.sessions[("vibe", "v1")]["status"] == "approval"
        plugin._event("claude", {"hook_event_name": "SessionStart", "session_id": "w1", "config_dir": str(work)})
        assert plugin.sessions[("claude", "w1")]["account"] == "work"

        added = plugin.remote_add("  Office   laptop ", "10.0.0.2:1")
        key = added["settings"]["hooks"]["Stop"][0]["hooks"][0]["headers"]["Authorization"].removeprefix("Bearer ")
        assert plugin.remote_key(key) == "Office laptop" and plugin.remote_key("nope") is None
        assert "hash" not in json.dumps(plugin.remote_list())
        host.plugins["agents"] = plugin
        app = {"host": host}
        asked = lambda remote, given: base.agent_pc(SimpleNamespace(app=app, headers={"Authorization": f"Bearer {given}"}), remote)
        assert asked("192.168.1.9", key) == "Office laptop" and asked("8.8.8.8", key) is None and asked("192.168.1.9", "x") is None
        try:
            await plugin.remote_hook(Request({"hook_event_name": "Stop", "session_id": "r1"}))
            raise AssertionError("a remote event came in without a key")
        except agents.web.HTTPForbidden:
            pass
        await plugin.remote_hook(Request({"hook_event_name": "UserPromptSubmit", "session_id": "r1", "cwd": "/home/x/p",
                                          "transcript_path": str(H / "secret.jsonl"), "machine": "wsl:fake"}, pc="Office laptop"))
        r = plugin.sessions[("claude", "r1")]
        assert r["machine"] == "Office laptop" and r["remote"] and ("claude", "r1") not in plugin.transcripts
        r["files"] = {"a": {}}
        try:
            await plugin.git(Request({}, {"agent": "claude", "id": "r1"}))
            raise AssertionError("git ran on another PC's folder")
        except agents.web.HTTPNotFound:
            pass
        plugin.remote_remove(added["id"])
        assert plugin.remote_key(key) is None

        plugin.config["antigravity_approvals"] = False
        reply = await plugin._approval(Request({}), "antigravity", {"hook_event_name": "PermissionRequest", "session_id": "a1",
                                                                     "tool_name": "run_command", "tool_input": {}})
        assert reply.body == b"{}" and plugin.sessions[("antigravity", "a1")]["status"] == "working"
    finally:
        await plugin.stop()


asyncio.run(main())
print("more agents: ok")
