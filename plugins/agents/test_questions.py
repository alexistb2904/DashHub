import asyncio
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
home = tempfile.mkdtemp()
os.environ.update(HOME=home, USERPROFILE=home, DASHHUB_DATA=tempfile.mkdtemp(), CODEX_HOME=os.path.join(home, ".codex"))

from aiohttp import ClientSession, web  # noqa: E402

from agents import approval_hook as relay, approvals, install, plugin as agents  # noqa: E402

AB = ["A", "B"]
LABELS = [{"label": "A", "description": "a"}, {"label": "B"}]
ASKED = {
    "codex": ("message_user.request_user_input", {"questions": [{"id": "x", "header": "H", "question": "Which?", "options": LABELS}]}),
    "copilot": ("ask_user", {"question": "Which?", "choices": AB}),
    "cursor": ("AskQuestion", {"questions": [{"id": "q", "prompt": "Which?", "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]}]}),
    "muse": ("ask_user_question", {"questions": [{"question": "Which?", "options": LABELS}]}),
    "antigravity": ("ask_question", {"questions": [{"question": "Which?", "options": AB, "is_multi_select": False}]}),
    "hermes": ("clarify", {"questions": [{"question": "Which?", "choices": AB}]}),
    "grok": ("ask_user_question", {"questions": [{"question": "Which?", "options": LABELS}]}),
    "kimi": ("AskUserQuestion", {"questions": [{"question": "Which?", "options": LABELS, "multi_select": False}]}),
    "vibe": ("ask_user_question", {"questions": [{"question": "Which?", "options": LABELS}]}),
    "commandcode": ("AskUserQuestion", {"questions": [{"question": "Which?", "options": LABELS}]}),
    "droid": ("AskUser", {"questionnaire": "1. [question] Which?\n[topic] T\n[option] A\n[option] B\n"}),
    "auggie": ("ask-user", {"question": "Which?", "options": AB}),
    "pi": ("question", {"question": "Which?", "options": LABELS}),
}
assert set(ASKED) == relay.QUESTIONERS
for agent, (tool, args) in ASKED.items():
    [found] = approvals.asked(args)
    assert relay.asks_user(tool) and found["question"] == "Which?" and [o["label"] for o in found["options"]] == AB, agent
for tool in ("Bash", "mcp__crm__ask_user", "task_user", "Read", "answer_question_bank", "",
             "deepwiki-ask_question", "deepwiki_ask_question", "deepwiki__ask_question", "deepwiki.ask_question"):
    assert not relay.asks_user(tool), tool
[found] = approvals.asked({"questions": [{"title": "Name?"}]})
assert found["options"] == [], "a question of Codex without choices takes a typed answer"
assert approvals.asked({"question": "Which?", "options": '["A", "B"]'})[0]["options"][1]["label"] == "B"
for bad in (None, {}, {"questions": [{"options": AB}]}, {"questions": [{"question": "Same"}, {"question": "Same"}]},
            {"questions": [{"question": f"Q{n}"} for n in range(9)]}, {"question": "Which?", "options": [{"id": "no label"}]}):
    assert approvals.asked(bad) == [], bad

SCHEMA = {"type": "object", "required": ["env", "count", "sure", "tags"], "properties": {
    "env": {"type": "string", "title": "Environment", "enum": ["p", "s"], "enumNames": ["Production", "Staging"]},
    "count": {"type": "integer", "maximum": 5}, "sure": {"type": "boolean"}, "note": {"type": "string"},
    "tags": {"type": "array", "items": {"oneOf": [{"const": 1, "title": "One"}, {"const": 2, "title": "Two"}]}}}}
fields = approvals.form(SCHEMA, "Deploy?")
assert [f["name"] for f in fields] == ["env", "count", "sure", "tags"], "an optional field is not asked beside required ones"
names = [f["question"]["question"] for f in fields]
yes = fields[2]["question"]["options"][0]["label"]
given = {names[0]: {"labels": ["Staging"]}, names[1]: {"other": "3"}, names[2]: {"labels": [yes]}, names[3]: {"labels": ["One", "Two"]}}
assert approvals.form_content(fields, given) == {"env": "s", "count": 3, "sure": True, "tags": [1, 2]}
for wrong in ({names[1]: {"other": "three"}}, {names[1]: {"other": "9"}}, {names[0]: {"other": "typed"}}):
    try:
        approvals.form_content(fields, {**given, **wrong})
        raise AssertionError(wrong)
    except ValueError:
        pass
assert approvals.form({"properties": {"x": {"type": "object"}}}) == [] == approvals.form({})

port = 47615
timeout = lambda text: json.loads(text)["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"]
assert install.change_hooks(["codex", "kimi", "grok", "droid"], port) == {}
codex = json.loads(install.config_path("codex").read_text("utf-8"))["hooks"]["PreToolUse"]
assert codex[0]["matcher"] == install.CODEX_QUESTION and "--hold" in codex[0]["hooks"][0]["command"] and timeout(install.config_path("grok").read_text("utf-8")) == 600
assert 'event = "PreToolUse"' in install.config_path("kimi").read_text("utf-8") and "timeout = 600" in install.config_path("kimi").read_text("utf-8")
assert all(install.hook_status(port)[agent]["state"] == "installed" for agent in ("codex", "kimi", "grok", "droid"))


class Host:
    def __init__(self, port):
        self.state, self.notes, self.settings, self.data, self.clients = {}, [], {"port": port}, Path(os.environ["DASHHUB_DATA"]), {1}

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, *args, **kwargs):
        self.notes.append((*args, kwargs))

    def kick(self, *_):
        pass


async def main():
    app = web.Application()
    table = {}

    async def serve(req):
        return await table[req.match_info["name"]](req)

    app.router.add_post("/p/agents/{name}", serve)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    port = runner.addresses[0][1]
    host = Host(port)
    plugin = agents.Agents(host, HERE)
    await plugin.stop()
    await plugin.start()
    table.update({name: handler for method, name, handler in plugin.routes() if method == "POST"})

    async def far(): return True
    plugin._away = far

    async def run(agent, event, hold=("--hold",)):
        name = event.pop("hook_event_name")
        cmd = [sys.executable, "-I", str(HERE / "approval_hook.py"), agent, str(port), *([] if agent == "claude" else [name]), *hold]
        proc = await asyncio.create_subprocess_exec(*cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = await asyncio.wait_for(proc.communicate(json.dumps({"hook_event_name": name, "cwd": "C:/work/app", **event}).encode()), 20)
        assert proc.returncode == 0 and not err, (agent, err)
        return json.loads(out) if out.strip() else None

    async def card(task):
        while not plugin.pending and not task.done():
            await asyncio.sleep(0.02)
        assert plugin.pending, task.result()
        [(rid, _)] = plugin.pending.items()
        return rid, host.state["agents_approvals"][rid]

    async def decide(rid, choice, **more):
        async with ClientSession() as http, http.post(f"http://127.0.0.1:{port}/p/agents/decide", json={"id": rid, "choice": choice, **more}) as r:
            return r.status

    def reason(out):
        out = out.get("hookSpecificOutput") or out
        verdict = out.get("permissionDecision") or out.get("decision") or out.get("permission")
        return verdict, out.get("permissionDecisionReason") or out.get("reason") or out.get("agent_message") or out.get("answer")

    async def one(agent, choice, **more):
        tool, args = ASKED[agent]
        task = asyncio.create_task(run(agent, {"hook_event_name": "PreToolUse", "session_id": f"s-{agent}", "tool_name": tool, "tool_input": args}))
        rid, shown = await card(task)
        assert shown["kind"] == "question" and shown["app"] == agents.NAMES[agent] and plugin.sessions[(agent, f"s-{agent}")]["status"] == "waiting"
        assert await decide(rid, choice, **more) == 200
        return await task

    for agent in ASKED:
        verdict, text = reason(await one(agent, "answer", answers={"Which?": {"labels": ["B"]}}))
        assert verdict == ("deny" if agent not in ("hermes", "pi") else None) and "Which?" in text and "Answer: B" in text, (agent, verdict, text)
        assert plugin.sessions[(agent, f"s-{agent}")]["status"] == "working"
    assert "chose not to answer" in reason(await one("kimi", "dismiss"))[1]
    assert await one("kimi", "defer") is None
    left = plugin.sessions[("kimi", "s-kimi")]
    assert (left["status"], left["detail"], left["choices"]) == ("waiting", "Which?", AB), "the PC asks now, and the screen says so"
    seen = json.dumps(plugin.redact("agents", host.state["agents"]))
    assert "Which?" not in seen and '"A"' not in seen, "nor does the question reach them once it is back in the agent"
    assert await one("antigravity", "defer") == {"decision": "ask"}, "left to the agent, its usual answer goes back"

    quiet = {"hook_event_name": "PreToolUse", "session_id": "s-kimi", "tool_name": ASKED["kimi"][0], "tool_input": ASKED["kimi"][1]}
    for key, value in (("hold_questions", False), ("only_away", True)):
        async def near(): return False
        plugin._away = near
        plugin.config[key] = value
        host.notes.clear()
        assert await run("kimi", dict(quiet)) is None and not plugin.pending and not host.notes, key
        del plugin.config[key]
    agents.APPROVAL_TIMEOUT = 0.5
    assert await run("kimi", dict(quiet)) is None, "at the PC the question is only held for a moment"
    plugin._away = far

    assert await run("kimi", dict(quiet), hold=()) is None and not plugin.pending, "a hook installed before can't wait"
    form = {"hook_event_name": "Elicitation", "session_id": "e1", "mcp_server_name": "db", "message": "How many?", "mode": "form",
            "requested_schema": {"type": "object", "properties": {"n": {"type": "integer"}}}}
    host.notes.clear()
    task = asyncio.create_task(run("claude", dict(form)))
    rid, shown = await card(task)
    assert "How many" not in json.dumps(host.notes), "a banner also goes to the screens that may only look"
    assert len(host.notes) == 1 and host.notes[0][-1]["approval_id"] == rid, host.notes
    assert shown["questions"][0]["question"] == "How many?" and shown["other"] is True
    assert await decide(rid, "answer", answers={"How many?": {"other": "many"}}) == 400 and rid in plugin.pending
    assert await decide(rid, "answer", answers={"How many?": {"other": "4"}}) == 200
    assert await task == {"hookSpecificOutput": {"hookEventName": "Elicitation", "action": "accept", "content": {"n": 4}}}
    picks = {**form, "requested_schema": {"type": "object", "properties": {"ok": {"type": "boolean"}}}}
    task = asyncio.create_task(run("claude", picks))
    rid, shown = await card(task)
    assert shown["other"] is False, "a form with fixed answers takes no other"
    await decide(rid, "defer")
    assert await task is None
    task = asyncio.create_task(run("claude", dict(form)))
    assert await decide((await card(task))[0], "dismiss") == 200 and (await task)["hookSpecificOutput"] == {"hookEventName": "Elicitation", "action": "decline"}
    assert await run("claude", {**form, "mode": "url", "url": "https://example.com"}) is None, "a page to open stays on the PC"

    command = [sys.executable, "-I", str(HERE / "approval_hook.py")]
    bridge = Path(home) / "bridge.py"
    bridge.write_text((HERE / "bridges/hermes.py").read_text("utf-8").replace("{RELAY}", json.dumps([*command, "hermes", str(port)])), "utf-8")
    spec = importlib.util.spec_from_file_location("bridge", bridge)
    hermes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hermes)
    hooks = {}
    hermes.register(type("Ctx", (), {"register_hook": lambda self, name, hook: hooks.update({name: hook})})())
    task = asyncio.create_task(asyncio.to_thread(hooks["pre_tool_call"], tool_name="clarify", args=ASKED["hermes"][1], session_id="h1"))
    rid, shown = await card(task)
    assert shown["expires"] - shown["since"] <= 25, "Hermes stops a plugin after 30 seconds"
    await decide(rid, "answer", answers={"Which?": {"labels": ["A"]}})
    out = await task
    assert out["action"] == "block" and "Answer: A" in out["message"]

    node = shutil.which("node")
    if node:
        script = Path(home) / "pi.ts"
        script.write_text((HERE / "bridges/pi.ts").read_text("utf-8").replace("{RELAY}", json.dumps([*command, "pi", str(port)])) + f"""
const on: any = {{}};
bridge({{ on: (name: string, hook: any) => {{ on[name] = hook; }} }});
const ctx = {{ sessionManager: {{ getSessionId: () => "p1" }}, cwd: "C:/work/app" }};
const other = await on.tool_call({{ toolName: "read", input: {{}} }}, ctx);
console.log(JSON.stringify([other ?? null, await on.tool_call({{ toolName: "question", input: {json.dumps(ASKED["pi"][1])} }}, ctx)]));
""", "utf-8")
        script.write_text(script.read_text("utf-8").replace("export default function (pi", "function bridge(pi"), "utf-8")
        proc = await asyncio.create_subprocess_exec(node, "--experimental-strip-types", "--no-warnings", str(script.rename(script.with_suffix(".mts"))),
                                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        task = asyncio.create_task(proc.communicate())
        rid, _ = await card(task)
        await decide(rid, "answer", answers={"Which?": {"labels": ["A"]}})
        out, err = await task
        assert proc.returncode == 0, err
        [other, blocked] = json.loads(out)
        assert other is None and blocked["block"] is True and "Answer: A" in blocked["reason"]

    await plugin.stop()
    await runner.cleanup()


asyncio.run(main())
print("questions: ok")
