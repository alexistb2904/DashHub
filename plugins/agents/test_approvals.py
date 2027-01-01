import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
home = tempfile.mkdtemp()
os.environ.update(HOME=home, USERPROFILE=home, DASHHUB_DATA=tempfile.mkdtemp(), CODEX_HOME=os.path.join(home, ".codex"))

from aiohttp import web  # noqa: E402

from agents import plugin as agents  # noqa: E402

agents.APPROVAL_TIMEOUT = 0.6


class Host:
    def __init__(self):
        self.state, self.notes, self.settings, self.data = {}, [], {"port": 1}, Path(os.environ["DASHHUB_DATA"])

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, *args, **kwargs):
        self.notes.append((*args, kwargs))

    def kick(self, *_):
        pass


class Transport:
    closing = False

    def is_closing(self):
        return self.closing


class Request(dict):
    def __init__(self, body, name="claude-approval", remote="127.0.0.1", transport=None):
        super().__init__(role="admin")
        self.body, self.remote, self.headers, self.content_type = body, remote, {}, "application/json"
        self.match_info, self.transport, self.host, self.query = {"name": name}, transport or Transport(), "127.0.0.1:1", {}

    async def json(self):
        return self.body


EVENT = {"hook_event_name": "PermissionRequest", "session_id": "s1", "tool_name": "Bash", "cwd": "C:/secret/project",
         "tool_input": {"command": "rm -rf build"}}


async def ask(plugin, transport=None, event=EVENT, name="claude-approval"):
    before = set(plugin.pending)
    task = asyncio.create_task(plugin.approval_hook(Request(dict(event), name=name, transport=transport)))
    while set(plugin.pending) == before:
        await asyncio.sleep(0.01)
    return task, next(iter(set(plugin.pending) - before))


async def decide(plugin, rid, choice):
    try:
        await plugin.decide(Request({"id": rid, "choice": choice}, name=""))
        return "ok"
    except web.HTTPConflict:
        return "conflict"


async def main():
    host = Host()
    plugin = agents.Agents(host, HERE)
    await plugin.stop()
    await plugin.start()
    plugin.config["confirm_risky"] = False

    task, rid = await ask(plugin)
    shown = host.state["agents_approvals"][rid]
    assert shown["expires"] >= shown["since"] and shown["cwd"] == "C:/secret/project" and "rm -rf" in shown["detail"]

    results = await asyncio.gather(decide(plugin, rid, "allow"), decide(plugin, rid, "deny"))
    assert sorted(results) == ["conflict", "ok"], results
    reply = await task
    assert b'"behavior": "allow"' in reply.body or b'"behavior": "deny"' in reply.body
    assert host.state["agents_resolved"][rid]["state"] == "answered"
    assert await decide(plugin, rid, "allow") == "conflict"

    task, rid = await ask(plugin, name="codex-approval")
    reply = await task
    assert reply.body == b"{}" and host.state["agents_resolved"][rid]["state"] == "expired"
    assert await decide(plugin, rid, "allow") == "conflict"
    hook(plugin, "codex", "SessionEnd")

    long = "echo " + "x" * 40_000
    task, rid = await ask(plugin, event={**EVENT, "tool_input": {"command": long}})
    shown = host.state["agents_approvals"][rid]
    assert long in shown["detail"] and shown["expires"] - shown["since"] >= 599, "Claude's request keeps its buttons"
    assert await decide(plugin, rid, "allow") == "ok" and b'"behavior": "allow"' in (await task).body

    transport = Transport()
    task, rid = await ask(plugin, transport)
    transport.closing = True
    assert await decide(plugin, rid, "allow") == "conflict"
    reply = await task
    assert reply.body == b"{}" and host.state["agents_resolved"][rid]["state"] == "disconnected"
    assert plugin.sessions[("claude", "s1")]["status"] == "idle"

    task, rid = await ask(plugin)
    assert await decide(plugin, rid, "defer") == "ok"
    assert (await task).body == b"{}" and host.state["agents_resolved"][rid]["state"] == "deferred"

    task, rid = await ask(plugin)
    public = plugin.redact("agents_approvals", host.state["agents_approvals"])[rid]
    assert public["redacted"] and public["detail"] == "" and public["cwd"] == "" and public["expires"]
    assert all(set(o) == {"id", "label"} for o in public["options"])
    sessions = plugin.redact("agents", host.state["agents"])["sessions"]
    assert sessions and all("log" not in s and "cwd" not in s and s["private"] for s in sessions)
    view = Request({}, name="")
    view["role"] = "view"
    for route in (plugin.diff, plugin.subagent, plugin.git):
        try:
            await route(view)
            raise AssertionError("view-only screen read private data")
        except web.HTTPForbidden:
            pass
    await decide(plugin, rid, "deny")
    await task
    await answered_elsewhere(plugin, host)

    wrap = {"tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"recap": "r", "ask": "Ship it?", "actions": [
        {"action": "commit", "label": "x"}, {"label": "Not yet"}, {"label": " "}, "junk"]}}
    hook(plugin, "claude", "UserPromptSubmit")
    hook(plugin, "claude", "PostToolUse", **wrap)
    hook(plugin, "claude", "Stop")
    s = plugin.sessions[("claude", "s1")]
    assert (s["status"], s["detail"]) == ("waiting", "Ship it?") and host.state["agents"]["attention"] >= 1
    assert host.notes[-1][-1].get("until") == "agents.attention"
    assert host.notes[-1][-1]["open"] == {"plugin": "agents", "params": {"agent": "claude", "id": "s1"}}
    assert s["choices"] == [agents.approvals.i18n.t("agents.app_action_commit", agents.approvals.LOCALES), "Not yet"]
    hook(plugin, "claude", "UserPromptSubmit")
    assert s["status"] == "working" and host.state["agents"]["attention"] == 0 and "ask" not in s and "choices" not in s
    hook(plugin, "claude", "PostToolUse", tool_name="mcp__ccd_turn__wrap_up", tool_input={"recap": "r"})
    hook(plugin, "claude", "Stop")
    assert plugin.sessions[("claude", "s1")]["status"] == "done"

    plugin.config["free_answer"] = False
    question = {**EVENT, "tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "Which?", "options": [{"label": "A"}]}]}}
    task, rid = await ask(plugin, event=question)
    assert host.state["agents_approvals"][rid]["other"] is False
    await decide(plugin, rid, "dismiss")
    await task
    await plugin.stop()


def hook(plugin, agent, name, **fields):
    plugin._event(agent, {"hook_event_name": name, "session_id": "s1", **fields})
    plugin._emit()


async def still_waiting(task):
    await asyncio.sleep(0.05)
    return not task.done()


async def settled(host, task, rid, state="elsewhere"):
    reply = await asyncio.wait_for(task, 3)
    assert reply.body == b"{}" and host.state["agents_resolved"][rid]["state"] == state, host.state["agents_resolved"][rid]
    assert rid not in host.state["agents_approvals"]


def stamp(at):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at))


async def answered_elsewhere(plugin, host):
    agents.APPROVAL_TIMEOUT = 30
    claude = {**EVENT, "prompt_id": "p1"}

    task, rid = await ask(plugin, event=claude)
    hook(plugin, "claude", "PostToolUse", tool_name="Bash", tool_input={"command": "ls"}, prompt_id="p1")
    hook(plugin, "claude", "Stop", agent_id="sub-1", prompt_id="p1")
    hook(plugin, "claude", "UserPromptSubmit", prompt_id="p1")
    assert await still_waiting(task)
    hook(plugin, "claude", "PostToolUse", tool_name="Bash", tool_input={"command": "rm -rf build"}, prompt_id="p1")
    await settled(host, task, rid)
    assert plugin.sessions[("claude", "s1")]["status"] == "working"

    for name, fields in (("Stop", {"prompt_id": "p1"}), ("UserPromptSubmit", {"prompt_id": "p2"}),
                         ("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}})):
        task, rid = await ask(plugin, event=claude)
        hook(plugin, "claude", name, **fields)
        await settled(host, task, rid)

    task, rid = await ask(plugin, event={**claude, "agent_id": "sub-1"})
    hook(plugin, "claude", "Stop", prompt_id="p1")
    assert await still_waiting(task)
    hook(plugin, "claude", "SubagentStop", agent_id="sub-1")
    await settled(host, task, rid)

    hook(plugin, "claude", "UserPromptSubmit")
    hook(plugin, "claude", "PreCompact", trigger="auto")
    live = plugin.sessions[("claude", "s1")]
    assert live["compacting"]["trigger"] == "auto" and live["status"] == "working" and live["detail"] == "Compacting the conversation", live
    hook(plugin, "claude", "PostCompact")
    assert "compacting" not in live and live["detail"] == "", live
    hook(plugin, "claude", "PreCompact", trigger="manual")
    hook(plugin, "claude", "Stop")
    assert "compacting" not in live

    task, rid = await ask(plugin, event=claude)
    hook(plugin, "claude", "SessionEnd")
    await settled(host, task, rid, "disconnected")

    task, rid = await ask(plugin, event={**EVENT, "tool_input": {"command": "x"}}, name="opencode-approval")
    hook(plugin, "opencode", "PermissionReplied")
    await settled(host, task, rid)
    one, first = await ask(plugin, event={**EVENT, "request_id": "per_1"}, name="opencode-approval")
    two, second = await ask(plugin, event={**EVENT, "request_id": "per_2"}, name="opencode-approval")
    hook(plugin, "opencode", "PermissionReplied", request_id="per_1")
    await settled(host, one, first)
    assert await still_waiting(two) and host.state["agents"]["sessions"][0]["approvals"] == [second], "an answer closes its own card only"
    hook(plugin, "opencode", "PermissionReplied", request_id="per_2")
    await settled(host, two, second)

    sid = "01a24189-1e2b-7241-b83f-381f90d863e1"
    folder = os.path.join(os.environ["CODEX_HOME"], "sessions", "2026", "12", "04")
    os.makedirs(folder, exist_ok=True)
    rollout = os.path.join(folder, f"rollout-2026-12-04T15-50-35-{sid}.jsonl")

    def write(*lines):
        with open(rollout, "a", encoding="utf-8") as f:
            f.writelines(json.dumps(o) + "\n" for o in lines)
        home = os.environ["CODEX_HOME"]
        plugin._codex(home, *plugin._codex_scan(home))

    def event(at, kind, **payload):
        return {"timestamp": stamp(at), "type": "event_msg", "payload": {"type": kind, **payload}}

    now = time.time()
    write({"timestamp": stamp(now - 60), "type": "session_meta", "payload": {"id": sid, "cwd": "C:/p"}}, event(now - 60, "task_started"))
    task, rid = await ask(plugin, event={**EVENT, "session_id": sid, "tool_use_id": "c1"}, name="codex-approval")
    key = ("codex", sid)
    assert plugin.sessions[key]["status"] == "approval"
    write(event(now - 30, "item_completed", item={"type": "CommandExecution"}))
    assert await still_waiting(task) and plugin.sessions[key]["status"] == "approval"
    write(event(now + 5, "item_completed", item={"type": "CommandExecution"}))
    assert await still_waiting(task) and plugin.sessions[key]["status"] == "working"
    write(event(now - 30, "task_complete"))
    assert await still_waiting(task)
    write({"timestamp": stamp(now + 6), "type": "response_item",
           "payload": {"type": "function_call", "name": "request_user_input_async", "call_id": "c2", "arguments": "{}"}},
          event(now + 7, "task_complete", last_agent_message="Which one?"))
    await settled(host, task, rid)
    assert plugin.sessions[key]["status"] == "waiting"
    write(event(now + 8, "task_started"), event(now + 9, "task_complete", error={"message": "boom"}))
    assert plugin.sessions[key]["status"] == "error"

    task, rid = await ask(plugin, event={**EVENT, "session_id": sid}, name="codex-approval")
    write(event(time.time() + 1, "turn_aborted"))
    await settled(host, task, rid)


for command, looks in (("cat a.py", True), ("ls -la . b; git -C r status -sb && echo ---", True), ("cat a | head -5", True), ("cat a > b", False),
                       ("ls; rm b", False), ("echo $(rm b)", False), ("git push", False), ("python a.py", False), ("", False)):
    assert agents.only_looks({"tool_name": "Bash", "tool_input": {"command": command}}) is looks, command


async def blocked_by_auto_mode():
    agents.SCREEN_GRACE = 0
    host = Host()
    plugin = agents.Agents(host, HERE)
    await plugin.stop()
    await plugin.start()

    async def away(): return True
    async def present(): return False
    plugin._away = away
    synced = []
    agents.install.sync_unblock = lambda port: synced.append(agents.install.UNBLOCK)
    call = {"tool_name": "Bash", "cwd": "C:/work/app", "tool_input": {"command": "python talk.py", "description": "Talk", "timeout": 5}}
    stop = {"hook_event_name": "Stop", "session_id": "b1", "cwd": "C:/work/app"}

    def deny(**more):
        hook(plugin, "claude", "PermissionDenied", **{"session_id": "b1", "tool_use_id": "t1", "reason": "[Risky]", **call, **more})

    async def card():
        before = set(plugin.pending)
        task = asyncio.create_task(plugin.reply_hook(Request(dict(stop), name="claude-reply")))
        while set(plugin.pending) == before and not task.done():
            await asyncio.sleep(0.01)
        return task, next(iter(set(plugin.pending) - before), None)

    async def retry(**more):
        event = {"hook_event_name": "PreToolUse", "session_id": "b1", **call, **more}
        return json.loads((await plugin.unblock_hook(Request(event, name="claude-unblock"))).body)

    async def nothing(why):
        task, rid = await card()
        assert rid is None and (await task).body == b"{}", why

    async def allow():
        task, rid = await card()
        await decide(plugin, rid, "allow")
        return json.loads((await task).body)

    plugin.config["unblock"] = False
    deny()
    await nothing("the option is off")
    del plugin.config["unblock"]
    for late in (False, True):
        hook(plugin, "claude", "UserPromptSubmit", session_id="b1")
        plugin.config["only_away"], plugin._away = True, present
        deny()
        before = len(host.notes)
        if not late:
            hook(plugin, "claude", "Stop", session_id="b1")
        await nothing("the person is at the PC")
        if late:
            hook(plugin, "claude", "Stop", session_id="b1")
        assert len(host.notes) == before + 1, "without a card, the end of the turn is still announced once"
        plugin.config["only_away"], plugin._away = False, away
    deny(agent_id="sub")
    await nothing("a sub-agent's call is not the end of the turn")
    deny(machine="wsl:Ubuntu")
    await nothing("WSL has no hook to let the call through")
    deny(permission_mode="plan")
    await nothing("plan mode ignores a hook that allows")
    deny()
    hook(plugin, "claude", "PreToolUse", session_id="b1", tool_use_id="t2", tool_name="Bash", tool_input={"command": "ls; npm test"})
    await nothing("Claude went on with something else")

    deny()
    hook(plugin, "claude", "PreToolUse", session_id="b1", tool_use_id="t1", **call)
    hook(plugin, "claude", "PreToolUse", session_id="b1", tool_use_id="t3", tool_name="Read", tool_input={"file_path": "talk.py"})
    notes = len(host.notes)
    task, rid = await card()
    shown = host.state["agents_approvals"][rid]
    assert "[Risky]" in shown["detail"] and "python talk.py" in shown["detail"] and shown["kind"] == "permission", shown
    assert [o["id"] for o in shown["options"]] == ["allow", "deny", "defer"]
    assert plugin.redact("agents_approvals", {rid: shown})[rid]["detail"] == ""
    hook(plugin, "claude", "Stop", session_id="b1")
    assert await still_waiting(task) and len(host.notes) == notes + 1, "one banner, and none that says the work is done"
    assert host.state["agents"]["sessions"][0]["status"] == "approval"
    await decide(plugin, rid, "deny")
    answer = json.loads((await task).body)
    assert answer["decision"] == "block" and "refused" in answer["reason"] and not agents.install.UNBLOCK and await retry() == {}
    await nothing("the same call is not asked about twice")

    deny()
    answer = await allow()
    assert answer["decision"] == "block" and "allowed it" in answer["reason"] and synced[-1]
    for other in ({"tool_input": {"command": "python talk.py && rm -rf ."}}, {"cwd": "C:/"}, {"session_id": "b2"}, {"agent_id": "sub"},
                  {"tool_name": "PowerShell"}, {"tool_input": {**call["tool_input"], "dangerouslyDisableSandbox": True}}):
        assert await retry(**other) == {}, other
    passed = await retry(tool_input={"command": "python talk.py", "description": "Again"})
    assert passed["hookSpecificOutput"]["permissionDecision"] == "allow" and not agents.install.UNBLOCK
    assert await retry() == {}, "one run only"

    def later_stop():
        plugin.grants = {key: (kept, until - 3) for key, (kept, until) in plugin.grants.items()}
        hook(plugin, "claude", "Stop", session_id="b1")

    deny()
    await allow()
    hook(plugin, "claude", "PreToolUse", session_id="b1", tool_use_id="t9", **call)
    hook(plugin, "claude", "Stop", session_id="b1")
    assert (await retry())["hookSpecificOutput"]["permissionDecision"] == "allow", "its own hooks and the late Stop of the held turn keep it"
    issue = {"tool_name": "mcp__github__create_issue", "tool_input": {"title": "T", "description": "harmless"}}
    deny(**issue)
    await allow()
    assert await retry(**{**issue, "tool_input": {"title": "T", "description": "other"}}) == {}, "a description is only a label for a command"
    assert await retry(**issue)

    for end in (later_stop, lambda: hook(plugin, "claude", "PreToolUse", session_id="b1", tool_name="Edit", tool_input={"file_path": "talk.py"}),
                lambda: hook(plugin, "claude", "UserPromptSubmit", session_id="b1"), lambda: hook(plugin, "claude", "SessionEnd", session_id="b1")):
        deny()
        await allow()
        end()
        assert not agents.install.UNBLOCK and await retry() == {}, "an Allow doesn't outlive its turn"

    deny()
    await allow()
    plugin.grants = {key: (kept, 0) for key, (kept, _) in plugin.grants.items()}
    assert await retry() == {}
    plugin._sync_grants()
    assert not agents.install.UNBLOCK

    deny(tool_input={"command": "x" * 100_001})
    await nothing("too long to read on a screen")
    deny()
    task, rid = await card()
    plugin.config["unblock"] = False
    await plugin.configure()
    assert (await task).body == b"{}" and not agents.install.UNBLOCK, "turning the option off closes the card"
    plugin.config["unblock"] = True

    deny()
    task, rid = await card()
    await decide(plugin, rid, "defer")
    assert (await task).body == b"{}" and not agents.install.UNBLOCK
    await plugin.stop()


async def commands():
    CANARY = "CANARY_cmd_77"
    host = Host()
    plugin = agents.Agents(host, HERE)
    await plugin.stop()
    await plugin.start()
    plugin.config["confirm_risky"] = False

    def fire(name, **fields):
        plugin._event("claude", {"hook_event_name": name, "session_id": "s7", "cwd": "C:/work/proj", **fields})
        plugin._emit()

    fire("PreToolUse", tool_name="Bash", tool_use_id="t1", tool_input={"command": f"grep -r {CANARY} src"})
    fire("SubagentStart", agent_id="a" * 36, agent_type="Explore")
    fire("PreToolUse", tool_name="Bash", tool_use_id="t2", agent_id="a" * 36, agent_type="Explore", tool_input={"command": f"grep -r {CANARY} src"})
    state = host.state["agents"]
    full = json.dumps(state)
    assert full.count(CANARY) >= 3, "paired screens keep seeing commands by default"
    shown = plugin.hide_commands("agents", state)
    assert shown is not state
    hidden = json.dumps(shown)
    assert CANARY not in hidden and CANARY in json.dumps(state), "the source state is never touched"
    session = shown["sessions"][0]
    original = state["sessions"][0]
    assert session["status"] == original["status"] == "working" and session["since"] == original["since"]
    assert session["detail"] == "" and all(c["text"] == "" and c["state"] == "running" for c in session["calls"])
    assert [e["status"] for e in session["log"]] == [e["status"] for e in original["log"]] and all(e["text"] for e in session["log"])
    sub = next(iter(session["subagents"].values()))
    assert sub["status"] == "working" and sub["detail"] == "" and all(c["text"] == "" for c in sub.get("calls", []))
    assert plugin.hide_commands("other", state) is state and plugin.hide_commands("agents", "x") == "x"

    task, rid = await ask(plugin, event={**EVENT, "session_id": "s7", "tool_input": {"command": f"rm {CANARY}"}})
    assert CANARY not in json.dumps(host.notes[-1]), "the approval request banner never carries the command"
    assert CANARY in json.dumps(host.state["agents_approvals"])
    approvals_shown = host.state["agents_approvals"][rid]
    assert approvals_shown["detail"] and approvals_shown["options"], "authorized screens keep the approval request"
    assert plugin.hide_commands("agents_approvals", host.state["agents_approvals"]) == host.state["agents_approvals"]
    assert CANARY not in json.dumps(plugin.hide_commands("agents", host.state["agents"]))
    await decide(plugin, rid, "deny")
    await task

    before = len(host.notes)
    fire("PermissionRequest", tool_name="Bash", tool_input={"command": f"deploy {CANARY}"})
    banner = host.notes[-1][-1]
    assert len(host.notes) > before and banner["safe"] == "proj" and CANARY not in banner["safe"]
    assert CANARY in host.notes[-1][2], "the banner shows the command by default"

    named = {"agent": "codex", "title": "Fix the login page"}
    assert "Fix the login page" in plugin._done_title(named), "the end of a session names it"
    assert "Codex" in plugin._done_title({"agent": "codex"}), "a session without a name falls back to its agent"
    assert len(plugin._done_title({**named, "title": "word " * 24})) < 110

    def req(see, commands):
        r = Request({})
        r["role"], r["see"], r["commands"] = "control", see, commands
        return r

    for route in (plugin.diff, plugin.git):
        try:
            await route(req("view", False))
            raise AssertionError("an unpaired client read private data")
        except web.HTTPForbidden:
            pass
    try:
        await plugin.subagent(req("control", False))
        raise AssertionError("a screen with commands off read a sub-agent conversation")
    except web.HTTPForbidden:
        pass
    try:
        await plugin.subagent(req("control", True))
    except web.HTTPNotFound:
        pass
    await plugin.stop()


async def replies():
    agents.SCREEN_GRACE = 0
    host = Host()
    plugin = agents.Agents(host, HERE)
    await plugin.stop()
    await plugin.start()
    said = "All tests pass.\nWant me to open a pull request?"
    stop = {"hook_event_name": "Stop", "session_id": "r1", "cwd": "C:/work/app", "stop_hook_active": False,
            "last_assistant_message": said}

    async def reply_card(event=stop):
        before = set(plugin.pending)
        task = asyncio.create_task(plugin.reply_hook(Request(dict(event), name="claude-reply")))
        while set(plugin.pending) == before and not task.done():
            await asyncio.sleep(0.01)
        return task, next(iter(set(plugin.pending) - before), None)

    task, rid = await reply_card()
    assert rid is None and (await task).body == b"{}", "the option is off by default: the turn ends at once"

    plugin.config["reply_on_stop"] = True
    hook(plugin, "claude", "PostToolUse", session_id="r1", tool_name="mcp__ccd_turn__wrap_up", tool_input={"recap": "r"})
    hook(plugin, "claude", "Stop", session_id="r1")
    task, rid = await reply_card()
    card = host.state["agents_approvals"][rid]
    assert card["reply"] and card["kind"] == "question" and card["message"] == said and card["questions"][0]["question"] == said
    assert card["options"] == [{"id": "done", "label": agents.approvals.i18n.t("agents.done_no_reply", agents.approvals.LOCALES)}]
    assert host.state["agents"]["sessions"][0]["status"] == "waiting"
    hidden = plugin.hide_commands("agents_approvals", host.state["agents_approvals"])[rid]
    assert said not in json.dumps(hidden) and hidden["detail"] and hidden["options"], "no conversation on a screen without it"
    assert said not in json.dumps(plugin.redact("agents_approvals", host.state["agents_approvals"]))
    hook(plugin, "claude", "Stop", session_id="r1")
    assert await still_waiting(task), "the async Stop that runs beside it leaves the card up"
    try:
        await plugin.decide(Request({"id": rid, "choice": "reply", "message": "  "}, name=""))
        raise AssertionError("an empty reply was sent")
    except web.HTTPBadRequest:
        pass
    assert await decide_with(plugin, rid, "reply", message=" Yes, open it. ") == "ok"
    reply = json.loads((await task).body)
    assert reply == {"decision": "block", "reason": "Yes, open it."}, reply
    assert plugin.sessions[("claude", "r1")]["status"] == "working"

    task, rid = await reply_card()
    assert await decide_with(plugin, rid, "answer", answers={"anything": {"labels": [], "other": "Run it again"}}) == "ok"
    assert json.loads((await task).body)["reason"] == "Run it again", "the core question form works too"

    task, rid = await reply_card()
    assert await decide(plugin, rid, "done") == "ok"
    assert (await task).body == b"{}" and host.state["agents_resolved"][rid]["state"] == "answered"

    task, rid = await reply_card({**stop, "stop_hook_active": True})
    plugin.pending[rid]["at"] -= 5
    hook(plugin, "claude", "UserPromptSubmit", session_id="r1")
    await settled(host, task, rid)

    host.clients = set()
    task, rid = await reply_card()
    assert rid is None and (await task).body == b"{}", "no screen: the turn ends at once"
    host.clients = {object()}

    plugin.config["only_away"] = True

    async def present(): return False
    plugin._away = present
    task, rid = await reply_card()
    assert rid is None and (await task).body == b"{}", "at the PC: nothing goes to the Hub"
    plugin.config["only_away"] = False

    rules = [{"type": "addRules", "behavior": "allow", "destination": "localSettings", "rules": [{"toolName": "Bash", "ruleContent": "rm:*"}]}]
    task, rid = await ask(plugin, event={**EVENT, "permission_suggestions": rules})
    shown = host.state["agents_approvals"][rid]
    assert [o["id"] for o in shown["options"]] == ["allow", "deny", "defer"], shown["options"]
    await decide(plugin, rid, "allow")
    assert b'"behavior": "allow"' in (await task).body
    task, rid = await ask(plugin, event={**EVENT, "tool_name": "Read", "tool_input": {"file_path": "a.py"}, "permission_suggestions": rules})
    assert len(host.state["agents_approvals"][rid]["options"]) == 4
    await decide(plugin, rid, "allow")
    assert b'"behavior": "allow"' in (await task).body
    assert agents.approvals.risky({"tool_name": "mcp__github__create_issue"}) and not agents.approvals.risky({"tool_name": "Grep"})

    host.clients = set()
    task = asyncio.create_task(plugin.approval_hook(Request(dict(EVENT))))
    assert (await asyncio.wait_for(task, 2)).body == b"{}" and not plugin.pending, "no screen: straight back to the agent"
    host.clients = {object()}

    cursor = {**EVENT, "session_id": "c9", "tool_input": {"command": "npm publish"}}
    done = await plugin.approval_hook(Request(dict(cursor), name="cursor-approval"))
    assert done.body == b"{}" and not plugin.pending
    plugin.config["cursor_approvals"] = True
    task, rid = await ask(plugin, event=cursor, name="cursor-approval")
    assert host.state["agents_approvals"][rid]["app"] == "Cursor"
    await decide(plugin, rid, "deny")
    body = json.loads((await task).body)
    assert body["hookSpecificOutput"]["decision"]["behavior"] == "deny" and body["hookSpecificOutput"]["decision"]["message"]

    hook(plugin, "claude", "UserPromptSubmit", session_id="d1")
    hook(plugin, "claude", "PreToolUse", session_id="d1", tool_name="Grep", tool_input={"pattern": "x"})
    s = plugin.sessions[("claude", "d1")]
    assert s["doing"] == "reading" and s["tool"] == "Grep" and "took" not in s["turn"]
    hook(plugin, "claude", "PreToolUse", session_id="d1", tool_name="Bash", tool_input={"command": "python -m pytest -q"})
    assert s["doing"] == "testing"
    hook(plugin, "claude", "PostToolUse", session_id="d1", tool_name="Bash", tool_input={"command": "python -m pytest -q"}, tests="fail")
    assert s["tests"]["ok"] is False and "doing" not in s
    hook(plugin, "claude", "Stop", session_id="d1")
    assert s["turn"]["took"] >= 0
    await plugin.stop()


async def answers():
    host = Host()
    plugin = agents.Agents(host, HERE)
    await plugin.stop()
    await plugin.start()
    host.clients = set()
    plugin.config.update(only_away=True, reply_on_stop=True)
    stop = {"hook_event_name": "Stop", "session_id": "q1", "cwd": "C:/work/app"}
    wrap = {"tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"ask": "What next?", "actions": [
        {"label": "Decode, then sort", "line": "I download the tool."}, {"label": "Draft it"}, {"action": "archive"}]}}

    async def card(late=False):
        hook(plugin, "claude", "UserPromptSubmit", session_id="q1")
        hook(plugin, "claude", "PostToolUse", session_id="q1", **wrap)
        assert (await plugin.reply_hook(Request(dict(stop), name="claude-reply"))).body == b"{}", "one card, not two"
        if not late:
            hook(plugin, "claude", "Stop", session_id="q1")
        task = asyncio.create_task(plugin.answer_hook(Request(dict(stop), name="claude-answer")))
        await asyncio.sleep(0.05)
        if late:
            assert not plugin.pending
            hook(plugin, "claude", "Stop", session_id="q1")
        while not plugin.pending:
            await asyncio.sleep(0.01)
        return task, next(iter(plugin.pending))

    for late in (False, True):
        task, rid = await card(late)
        shown, s = host.state["agents_approvals"][rid], host.state["agents"]["sessions"][0]
        assert [o["label"] for o in shown["questions"][0]["options"]] == ["Decode, then sort", "Draft it"] and shown["other"]
        assert s["status"] == "waiting" and s["approvals"] == [rid]
        try:
            await decide_with(plugin, rid, "answer", answers={"What next?": {"labels": ["Nope"]}})
            raise AssertionError("an unknown choice was sent")
        except web.HTTPBadRequest:
            pass
        assert await decide_with(plugin, rid, "answer", answers={"What next?": {"labels": ["Decode, then sort"]}}) == "ok"
        told = json.loads((await task).body)["answer"]
        assert "What next?" in told and '"Decode, then sort" (I download the tool.)' in told
        assert plugin.sessions[("claude", "q1")]["status"] == "working" and not plugin.pending

    task, rid = await card()
    assert await decide_with(plugin, rid, "answer", answers={"What next?": {"other": "Something else"}}) == "ok"
    assert "Something else" in json.loads((await task).body)["answer"]

    task, rid = await card()
    assert await decide(plugin, rid, "defer") == "ok" and (await task).body == b"{}"
    assert plugin.sessions[("claude", "q1")]["status"] == "waiting", "the question still waits on the PC"

    task, rid = await card()
    plugin.pending[rid]["at"] -= 5
    hook(plugin, "claude", "UserPromptSubmit", session_id="q1")
    await settled(host, task, rid)

    hook(plugin, "claude", "Stop", session_id="q1")
    assert (await plugin.answer_hook(Request(dict(stop), name="claude-answer"))).body == b"{}", "a turn without a question asks nothing"
    await plugin.stop()


async def decide_with(plugin, rid, choice, **extra):
    try:
        await plugin.decide(Request({"id": rid, "choice": choice, **extra}, name=""))
        return "ok"
    except web.HTTPConflict:
        return "conflict"


async def answered_in_claude():
    host = Host()
    plugin = agents.Agents(host, HERE)
    await plugin.start()
    os.environ.pop("CLAUDE_CONFIG_DIR", None)
    folder = Path(home) / ".claude" / "sessions"
    folder.mkdir(parents=True, exist_ok=True)
    file, key = folder / "42.json", ("claude", "s1")

    def says(status, at=None):
        file.write_text(json.dumps({"sessionId": "s1", "status": status, "statusUpdatedAt": (at or time.time()) * 1000}), "utf-8")
        plugin._claude_names()
        plugin._claude_closed()

    question = {**EVENT, "tool_name": "AskUserQuestion",
                "tool_input": {"questions": [{"question": "Tea?", "options": [{"label": "Yes"}, {"label": "No"}]}]}}
    task, rid = await ask(plugin, event=question)
    hook(plugin, "claude", "PostToolUse", tool_name="AskUserQuestion", tool_input={**question["tool_input"], "answers": {"Tea?": "Yes"}})
    await settled(host, task, rid)

    # Claude Code leaves the hook running, and a long command only calls the next one when it ends.
    for after, status in (("busy", "working"), ("idle", "idle")):
        says("busy")
        task, rid = await ask(plugin)
        await asyncio.sleep(1.1)
        assert not task.done(), "busy before the window asked is no answer"
        says("waiting")
        await asyncio.sleep(1.1)
        assert not task.done() and plugin.sessions[key]["status"] == "approval"
        says(after)
        await settled(host, task, rid)
        assert plugin.sessions[key]["status"] == status, plugin.sessions[key]

    live = plugin.sessions[key]
    hook(plugin, "claude", "UserPromptSubmit")
    says("idle")
    plugin._quiet_sessions()
    assert live["status"] == "working", "the hooks and the file may cross"
    live["seen"] = live["since"] = time.time() - 20
    says("busy", time.time() - 20)
    plugin._quiet_sessions()
    assert live["status"] == "working"
    says("idle", time.time() - 20)
    plugin._quiet_sessions()
    assert live["status"] == "idle"

    for name in ("Stop", "PreCompact", "PostCompact"):
        hook(plugin, "claude", name, trigger="auto")
        assert live["status"] == "done" and "compacting" not in live, (name, live)
    hook(plugin, "claude", "PreCompact", trigger="manual")
    assert live["status"] == "working"

    file.unlink()
    plugin._claude_names()
    plugin._claude_closed()
    assert live["status"] == "ended"
    await plugin.stop()


asyncio.run(main())
asyncio.run(answered_in_claude())
asyncio.run(blocked_by_auto_mode())
asyncio.run(commands())
asyncio.run(replies())
asyncio.run(answers())
print("approvals: ok")
