import asyncio
import base64
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
home = tempfile.mkdtemp()
os.environ.update(HOME=home, USERPROFILE=home, DASHHUB_DATA=tempfile.mkdtemp(), CODEX_HOME=os.path.join(home, ".codex"))

from aiohttp import web  # noqa: E402

from agents import approval_hook, conversation, install, progress  # noqa: E402
from agents import plugin as agents  # noqa: E402

shape = lambda plan: [(step["text"], step["status"]) for step in (plan or {}).get("steps", [])]

# The desktop app: a list, then moves by number.
LIST = {"items": [{"content": "Read", "status": "in_progress"}, {"content": "Write", "status": "pending"}, {"content": "Test", "status": "pending"}]}
plan = progress.call(None, "mcp__ccd_turn__update_plan", LIST, 100)
plan = progress.call(plan, "mcp__ccd_turn__update_plan", {"done": [1], "start": 2}, 160)
assert shape(plan) == [("Read", "done"), ("Write", "now"), ("Test", "next")]
assert {k: v for k, v in progress.view(plan).items() if k != "steps"} == {"done": 1, "n": 3, "since": 160, "pace": 60}
assert shape(progress.said(plan, "[1/2] Other", 170)) == shape(plan), "a list kept with a tool wins over the lines"
assert shape(progress.prompted(plan)) == shape(plan), "an open list survives a new request"
plan = progress.call(plan, "mcp__ccd_turn__update_plan", {"advance": True}, 200)
plan = progress.call(plan, "mcp__ccd_turn__update_plan", {"advance": True}, 230)
assert progress.view(plan)["done"] == 3 and [step["took"] for step in plan["steps"]] == [60, 40, 30]
assert progress.view(progress.prompted(plan)) is None

# TodoWrite sends the whole list each time, Codex calls its steps "step", and the times follow the text.
plan = progress.call(None, "TodoWrite", {"todos": [{"content": "A", "status": "in_progress"}, {"content": "B", "status": "pending"}]}, 10)
plan = progress.call(plan, "TodoWrite", {"todos": [{"content": "New", "status": "pending"}, {"content": "A", "status": "completed"}, {"content": "B", "status": "in_progress"}]}, 30)
assert shape(plan) == [("New", "next"), ("A", "done"), ("B", "now")] and plan["steps"][1]["took"] == 20
assert shape(progress.call(None, "update_plan", {"plan": [{"step": "X", "status": "completed"}, "junk", {}]}, 1)) == [("X", "done")]
assert progress.call(plan, "TodoWrite", {"todos": "junk"}, 1)["steps"] == plan["steps"] and progress.call(plan, "Bash", None, 1) == plan

plan = None
for subject in ("One", "Two", "Three"):
    plan = progress.call(plan, "TaskCreate", {"subject": subject}, 5)
plan = progress.call(plan, "TaskUpdate", {"taskId": "2", "status": "in_progress"}, 10)
plan = progress.call(plan, "TaskUpdate", {"taskId": "2", "status": "completed"}, 25)
plan = progress.call(plan, "TaskUpdate", {"taskId": "3", "status": "deleted"}, 26)
assert shape(plan) == [("One", "next"), ("Two", "done")] and plan["steps"][1]["took"] == 15

# The lines Claude writes when it is asked to say where it is.
plan = progress.said(None, "Plan:\n[1/3] Lire\n- **[2/3] Écrire**\n[3/3] Tester", 10)
assert shape(plan) == [("Lire", "now"), ("Écrire", "next"), ("Tester", "next")]
plan = progress.said(plan, "[2/3] Écrire", 50)
assert shape(plan)[:2] == [("Lire", "done"), ("Écrire", "now")] and plan["steps"][0]["took"] == 40
assert progress.turn_ended(plan, 60) is plan, "a turn may end in the middle of the plan"
plan = progress.said(plan, "[3/3] Tester", 60)
assert shape(progress.said(plan, "Done:\n[1/3] Lire\n[2/3] Écrire\n[3/3] Tester", 70)) == shape(plan), "the list said again at the end does not start over"
assert progress.view(progress.turn_ended(plan, 90))["done"] == 3
assert progress.view(progress.prompted(plan)) is None
stopped = progress.prompted(progress.prompted(progress.said(progress.said(None, "[1/3] A\n[2/3] B\n[3/3] C", 10), "[2/3] B", 50)))
assert progress.view(stopped) is None and progress.turn_ended(stopped, 60) is stopped
resumed = progress.said(stopped, "[2/3] B", 900)
assert shape(resumed) == [("A", "done"), ("B", "now"), ("C", "next")] and progress.view(resumed)["since"] == 900
assert shape(progress.said(stopped, "[1/3] X", 900)) == [("X", "now"), ("", "next"), ("", "next")]
assert shape(progress.said(None, "[2/4] Later", 1)) == [("", "done"), ("Later", "now"), ("", "next"), ("", "next")]
for text in ("see [1/2]", "[5/4] no", "[0/3] no", "[1/100] no", "10/12 tests pass"):
    assert not progress.said(None, text, 1), text

# The hook that asks for the lines.
install.BRIEF = False
count = lambda event: len(install.entries(install.desired_hooks("claude", 1)[event]))
assert count("SessionStart") == count("SubagentStart") == 1
install.BRIEF = True
assert count("SessionStart") == count("SubagentStart") == 2 and count("PreToolUse") == 1
assert install.desired_hooks("claude", 1)["SessionStart"][1]["command"].endswith("claude 1 brief")
install.BRIEF = False
os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)
note = lambda event: approval_hook.brief({"hook_event_name": event})
assert note("SubagentStart")["hookSpecificOutput"] == {"hookEventName": "SubagentStart", "additionalContext": approval_hook.STEPS}
assert len(approval_hook.STEPS) < 280 and "`[step/total] " in approval_hook.STEPS, "every session pays for it"
assert not any(c.isdigit() for c in approval_hook.STEPS), "a number in the example becomes the number of steps"
assert note("Stop") is None
os.environ["CLAUDE_CODE_ENTRYPOINT"] = "sdk-cli"
assert note("SessionStart") is None
os.environ.pop("CLAUDE_CODE_ENTRYPOINT")


class Clipboard:
    text = None

    async def copy_exact(self, text):
        self.text = text


class Host:
    def __init__(self):
        self.state, self.settings, self.data = {}, {"port": 1}, Path(os.environ["DASHHUB_DATA"])
        self.plugins = {}

    def set_state(self, key, value):
        self.state[key] = value

    def enabled(self, plugin):
        return True

    def notify(self, *args, **kwargs):
        pass

    def kick(self, *_):
        pass


class Request(dict):
    content_type, host, headers = "application/json", "hub", {}

    def __init__(self, body, **more):
        super().__init__(more)
        self.body = body

    async def json(self):
        return self.body


async def main():
    folder = Path(home) / "project"
    folder.mkdir()
    talk = folder / "s1.jsonl"
    subs = folder / "s1" / "subagents"
    subs.mkdir(parents=True)
    (folder / "shot.png").write_bytes(b"x")
    began = time.time() - 600

    def write(file, role, after, *content, **more):
        with file.open("a", encoding="utf-8") as f:
            at = datetime.fromtimestamp(began + after, timezone.utc).isoformat().replace("+00:00", "Z")
            usage = {"usage": {"input_tokens": 5}} if role == "assistant" else {}
            f.write(json.dumps({"type": role, "cwd": str(folder), "timestamp": at, "message": {"role": role, "content": list(content), **usage, **more}}, separators=(",", ":")) + "\n")

    text = lambda said: {"type": "text", "text": said}
    tool = lambda name, **args: {"type": "tool_use", "id": name, "name": name, "input": args}
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(b"x").decode()}}
    write(talk, "user", 0, text("Build it"))
    write(talk, "assistant", 1, text("[1/3] Read\n[2/3] Build\n[3/3] Check"))
    write(talk, "assistant", 61, text("[2/3] Build"), tool("mcp__claude-vscode__suggestSession", title="Fix the cache", prompt="In x.py, fix the cache {now}"))
    write(talk, "user", 62, {"type": "tool_result", "tool_use_id": "t", "content": [image]})
    write(talk, "assistant", 63, text("See `shot.png` and `gone.png`"), tool("mcp__ccd_session__spawn_task", title="Delete the old file"))

    host = Host()
    plugin = agents.Agents(host, HERE)
    plugin._refresh_hooks = lambda: None
    plugin.config = {"reply_on_stop": True, "need_screen": False, "codex": False, "account_usage": False}
    await plugin.start()

    async def event(name, wait=0.4, **more):
        plugin._event("claude", {"hook_event_name": name, "session_id": "s1", "cwd": str(folder), "transcript_path": str(talk), **more})
        await asyncio.sleep(wait)
        return host.state["agents"]["sessions"][0]

    s = await event("PreToolUse", tool_name="Bash", tool_input={"command": "make"}, tool_use_id="b1")
    assert (s["plan"]["done"], s["plan"]["n"], s["plan"]["pace"]) == (1, 3, 60), s["plan"]
    assert [step["status"] for step in s["plan"]["steps"]] == ["done", "now", "next"]
    assert [i["text"] for i in s["ideas"]] == ["Fix the cache", "Delete the old file"]
    assert s["ideas"][0].keys() == {"id", "text"}, "the long prompt stays on the server"
    assert [p["name"] for p in s["pictures"]] == ["", "shot.png"]
    assert conversation.pictures.load(str(talk), s["pictures"][0]["ref"], "", True) is None
    line = json.loads(talk.read_bytes()[int(s["pictures"][0]["ref"].split(".")[0]):].split(b"\n")[0])
    assert next(conversation.pictures._all(line, ""))["call"] == "t", "the place of the picture is the line that holds it"

    write(subs / "agent-a1.jsonl", "user", 70, text("Look"))
    write(subs / "agent-a1.jsonl", "assistant", 71, text("[1/2] Search"))
    await event("SubagentStart", agent_id="a1", agent_type="Explore")
    write(subs / "agent-a1.jsonl", "assistant", 90, text("[2/2] Report"))
    s = await event("PostToolUse", agent_id="a1", agent_type="Explore", tool_name="Read", tool_input={"file_path": "x"}, tool_use_id="r1")
    assert s["subagents"]["a1"]["plan"]["done"] == 1 and "typical" not in s["subagents"]["a1"]
    for n, took in enumerate((40, 60, 3)):
        sub = plugin._sub(plugin.sessions[("claude", "s1")], f"old{n}", "Explore", "x")
        sub["began"] -= took
        plugin._sub_done(plugin.sessions[("claude", "s1")], sub)
    assert plugin.typical == {"claude:Explore": [40, 60]}, "one that ends at once says nothing of how long they take"
    s = await event("SubagentStop", agent_id="a1", agent_type="Explore", last_assistant_message="All good")
    assert s["subagents"]["a1"]["detail"] == "All good"
    s = await event("SubagentStart", agent_id="a2", agent_type="Explore")
    assert s["subagents"]["a2"]["typical"] == 50

    run = dict(agent_id="a2", agent_type="Explore", tool_name="Bash")
    merge, other = {"command": "python merge.py"}, {"command": "cat a.py"}
    for n in range(3):
        await event("PreToolUse", wait=0, tool_input=merge, tool_use_id=f"m{n}", **run)
        await event("PostToolUseFailure", wait=0, tool_input=merge, tool_use_id=f"m{n}", error="Exit code 1\nTraceback\nFileNotFoundError: x.json\n", **run)
        await event("PreToolUse", wait=0, tool_input=other, tool_use_id=f"o{n}", **run)
        s = await event("PostToolUse", tool_input=other, tool_use_id=f"o{n}", **run)
    sub = s["subagents"]["a2"]
    assert (sub["fails"]["n"], sub["fails"]["text"], sub["fails"]["why"]) == (3, "Runs merge.py", "FileNotFoundError: x.json"), sub
    assert sub["act"] == "read" and sub["stage"] == 1
    hidden = plugin.hide_commands("agents", host.state["agents"])["sessions"][0]["subagents"]["a2"]["fails"]
    assert hidden["n"] == 3 and hidden["text"] == hidden["why"] == ""
    await event("PreToolUse", wait=0, tool_input=merge, tool_use_id="m9", **run)
    s = await event("PostToolUse", tool_input=merge, tool_use_id="m9", **run)
    assert "fails" not in s["subagents"]["a2"], "the call that failed went through"
    await event("PreToolUse", agent_id="a2", agent_type="Explore", tool_name="SubagentHandback", tool_input={"message": "## Two files found\nMore"}, tool_use_id="h")
    s = await event("SubagentStop", agent_id="a2", agent_type="Explore", last_assistant_message="Handed back.")
    assert s["subagents"]["a2"]["detail"] == "Two files found"

    shown = host.state["agents"]
    private = plugin.redact("agents", shown)["sessions"][0]
    assert not {"plan", "ideas", "pictures", "fails", "subagents"} & private.keys()
    quiet = plugin.hide_commands("agents", shown)["sessions"][0]
    assert "plan" in quiet and not {"ideas", "pictures"} & quiet.keys()

    first, second = (i["id"] for i in s["ideas"])
    ask = lambda do, idea=first, **more: plugin.idea(Request({"agent": "claude", "id": "s1", "idea": idea, "do": do}, **more))

    async def refused(kind, call):
        try:
            await call
        except kind:
            return True

    assert await refused(web.HTTPForbidden, ask("copy", role="view")) and await refused(web.HTTPForbidden, ask("copy", commands=False))
    assert await refused(web.HTTPConflict, ask("copy")) and await refused(web.HTTPConflict, ask("send"))
    assert await refused(web.HTTPBadRequest, ask("copy", "nope")) and await refused(web.HTTPBadRequest, ask("other"))
    host.plugins["clipboard"] = clipboard = Clipboard()
    assert json.loads((await ask("read")).body) == {"prompt": "In x.py, fix the cache {now}"}, "what Copy and Send use can be read first"
    await ask("copy")
    assert clipboard.text == "In x.py, fix the cache {now}"
    await ask("discard", second)
    answer = asyncio.get_running_loop().create_future()
    plugin.pending["r"] = {"key": ("claude", "s1"), "answer": answer, "reply": True, "public": {"id": "r", "kind": "question", "reply": True, "tool": "x"}}
    await ask("send")
    assert answer.result() == "In x.py, fix the cache {now}"
    plugin.pending.clear()
    s = await event("PreToolUse", tool_name="Bash", tool_input={"command": "ls"}, tool_use_id="b2")
    assert s["ideas"] == [], "a suggestion that was used or discarded does not come back with the next reading"

    write(talk, "user", 300, text("Something else"))
    assert "plan" not in await event("UserPromptSubmit")
    write(talk, "assistant", 310, text("Done."), stop_reason="end_turn")
    await event("Stop")
    assert plugin.scans[str(talk)]["offset"] == talk.stat().st_size, "a short answer after a plan is read like any other"
    assert json.loads(plugin.ideas_store.read_text("utf-8")).keys() == {f"claude:s1:{first}", f"claude:s1:{second}"}, "kept for after a restart"

    # An agent without a transcript of Claude Code tells its list through its hooks.
    plugin._event("gemini", {"hook_event_name": "PostToolUse", "session_id": "g1", "cwd": home, "tool_name": "write_todos",
                             "tool_input": {"todos": [{"description": "A", "status": "completed"}, {"description": "B", "status": "in_progress"}]}})
    await asyncio.sleep(0.4)
    assert next(x for x in host.state["agents"]["sessions"] if x["agent"] == "gemini")["plan"]["done"] == 1
    faces = plugin.stream_deck({"type": "agents.progress", "only": "gemini"}, 1, 1)["faces"]
    assert faces[0]["text"] == "1/2"

    sid = "01999999-0000-7000-8000-000000000001"
    day = Path(home) / ".codex" / "sessions" / time.strftime("%Y/%m/%d")
    day.mkdir(parents=True)
    rollout = day / f"rollout-{sid}.jsonl"

    def codex(*rows):
        with rollout.open("a", encoding="utf-8") as f:
            for kind, payload in rows:
                f.write(json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(), "type": kind, "payload": payload}) + "\n")
        plugin._codex(str(day.parents[3]), *plugin._codex_scan(str(day.parents[3])))
        return plugin.sessions[("codex", sid)].get("plan")

    steps = {"plan": [{"step": "Read", "status": "completed"}, {"step": "Fix", "status": "completed"}]}
    call = ("response_item", {"type": "function_call", "name": "update_plan", "call_id": "c1", "arguments": json.dumps(steps)})
    assert codex(("session_meta", {"id": sid, "cwd": "C:/p"}), ("event_msg", {"type": "task_started"}), call)["done"] == 2
    assert codex(("event_msg", {"type": "task_started"})) is None, "a new request ends a finished list"
    for n in range(3):
        codex(("response_item", {"type": "function_call", "name": "shell", "call_id": f"f{n}", "arguments": json.dumps({"command": "make"})}),
              ("response_item", {"type": "function_call_output", "call_id": f"f{n}", "output": json.dumps({"output": "boom", "metadata": {"exit_code": 2}})}))
    assert plugin.sessions[("codex", sid)]["fails"]["n"] == 3
    script = 'await tools.update_plan({explanation: "x", plan: [{step: "Read it", status: "completed"}, {"step": \'Fix\', "status": "in_progress"}]});'
    plan = codex(("event_msg", {"type": "task_started"}), ("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": "x1", "input": script}))
    assert [(row["text"], row["status"]) for row in plan["steps"]] == [("Read it", "done"), ("Fix", "now")]
    assert "fails" not in plugin.sessions[("codex", sid)], "a new request starts without the failures of the last one"
    await plugin.stop()


asyncio.run(main())
print("progress ok")
