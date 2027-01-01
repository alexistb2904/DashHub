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

from agents import plugin as agents  # noqa: E402
from agents import workflows  # noqa: E402

RUN = "wf_1234abcd-111"
SCRIPT = """export const meta = {
  name: 'review-it',
  description: "Don't miss a \\"bug\\"",
  phases: [{ title: 'Find', detail: 'x' }, { title: 'Fix' }],
}
const later = { title: 'not a phase' }
"""


class Host:
    def __init__(self):
        self.state, self.notes, self.settings, self.data = {}, [], {"port": 1}, Path(os.environ["DASHHUB_DATA"])

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, *args, **kwargs):
        self.notes.append((*args, kwargs))

    def kick(self, *_):
        pass


async def main():
    folder = Path(home) / "project" / "s1"
    run = folder / "subagents" / "workflows" / RUN
    (folder / "workflows" / "scripts").mkdir(parents=True)
    run.mkdir(parents=True)
    transcript = folder.with_suffix(".jsonl")
    transcript.write_text("", "utf-8")
    (folder / "workflows" / "scripts" / f"review-it-{RUN}.js").write_text(SCRIPT, "utf-8")
    journal = run / "journal.jsonl"

    def say(**row):
        with journal.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def begin(aid, label, phase):
        (run / f"agent-{aid}.meta.json").write_text(json.dumps({"agentType": "workflow-subagent"}), "utf-8")
        (run / f"agent-{aid}.jsonl").write_text('{"type":"user","message":{"role":"user","content":"look"}}\n', "utf-8")
        say(type="started", key=aid, agentId=aid, label=label, phase=phase)

    host = Host()
    plugin = agents.Agents(host, HERE)
    await plugin.stop()
    await plugin.start()
    key = ("claude", "s1")

    async def fire(name, **fields):
        plugin._event("claude", {"hook_event_name": name, "session_id": "s1", "cwd": home, "transcript_path": str(transcript), **fields})
        while plugin.scanning:
            await asyncio.sleep(0.01)
        plugin._emit()
        return host.state["agents"]["sessions"][0]

    say(type="launched")
    await fire("UserPromptSubmit", prompt="go")
    shown = await fire("PreToolUse", tool_name="Read", tool_use_id="t1", agent_id="a1", agent_type="workflow-subagent", tool_input={"file_path": "a.py"})
    assert shown["workflows"][0]["n"] == 0 and "a1" in shown["subagents"], "the hook can come before the journal"
    begin("a1", "find:bugs", "Find")
    begin("a2", "find:style", "Find")
    say(type="result", agentId="a2", result={"summary": "Two problems\nmore"})
    shown = await fire("PreToolUse", tool_name="Bash", tool_use_id="t2", agent_id="a1", agent_type="workflow-subagent", tool_input={"command": "SECRET"})
    flow = shown["workflows"][0]
    assert (flow["name"], flow["description"], flow["status"]) == ("review-it", 'Don\'t miss a "bug"', "working")
    assert flow["phases"] == [{"title": "Find", "n": 2, "done": 1}, {"title": "Fix", "n": 0, "done": 0}]
    assert flow["agents"]["a1"]["name"] == "find:bugs" and len(flow["agents"]["a1"]["calls"]) == 2 and not shown["subagents"]
    assert flow["agents"]["a1"]["act"] and flow["agents"]["a1"]["began"] == flow["agents"]["a1"]["since"], "its Dashy shows what it does"
    assert flow["agents"]["a2"]["detail"] == "Two problems" and plugin.sub_files[(*key, "a1")].endswith("agent-a1.jsonl")
    assert "SECRET" not in json.dumps(plugin.hide_commands("agents", host.state["agents"]))
    assert "workflows" not in plugin.redact("agents", host.state["agents"])["sessions"][0]

    await fire("PreToolUse", tool_name="Workflow", tool_use_id="t3", tool_input={"script": SCRIPT})
    host.notes.clear()
    shown = await fire("Stop")
    assert shown["status"] == "working" and "1" in shown["detail"] and host.state["agents"]["working"] == 1 and not host.notes
    await fire("UserPromptSubmit", prompt="something else")
    shown = await fire("Stop")
    assert host.notes and shown["status"] == "working", "an answer given while the workflow runs is worth a notification"

    await fire("PostToolUse", tool_name="Bash", tool_use_id="t4", agent_id="a2", agent_type="workflow-subagent", tool_input={"command": "SECRET"})
    ended = plugin.sessions[key]
    await fire("SessionEnd")
    assert ended["workflows"][0]["status"] == ended["workflows"][0]["agents"]["a1"]["status"] == "unknown"
    assert "SECRET" not in json.dumps(plugin.hide_commands("agents", host.state["agents"]))
    shown = await fire("SessionStart", source="resume")
    assert shown["workflows"][0]["status"] == "unknown" and shown["status"] == "idle", "a run does not outlive the process that started it"
    plugin.resumed.clear()

    workflows.MAX_AGENTS = 1
    shown = await fire("SubagentStop", agent_id="a2", agent_type="workflow-subagent")
    shown = await fire("SubagentStop", agent_id="a2", agent_type="workflow-subagent")
    assert list(shown["workflows"][0]["agents"]) == ["a1"] and shown["workflows"][0]["n"] == 2 and not shown["subagents"]
    workflows.MAX_AGENTS = 60
    await fire("Stop")

    files = [journal, *run.glob("agent-*"), run]
    for file in files:
        os.utime(file, (time.time() - 2000,) * 2)
    lost = workflows.read(str(transcript), {})[0][0]
    assert lost["status"] == lost["agents"]["a1"]["status"] == "unknown", "a run nobody writes to is not working forever"
    for file in files:
        os.utime(file)

    report = {"status": "killed", "workflowName": "review-it", "durationMs": 61000, "totalTokens": 1200, "phases": [{"title": "Find"}, {"title": "Fix"}],
              "result": "a report nobody reads again",
              "workflowProgress": [{"type": "workflow_agent", "agentId": "a1", "state": "progress"}, {"type": "workflow_agent", "agentId": "a2", "state": "done"}]}
    (folder / "workflows" / f"{RUN}.json").write_text(json.dumps(report), "utf-8")
    await plugin.poll()
    while plugin.scanning:
        await asyncio.sleep(0.01)
    plugin._emit()
    shown = host.state["agents"]["sessions"][0]
    flow = shown["workflows"][0]
    assert (flow["status"], flow["took"], flow["tokens"], flow["agents"]["a1"]["status"]) == ("stopped", 61, 1200, "stopped")
    assert shown["status"] == "done" and sum("review-it" in entry["text"] for entry in shown["log"]) == 2, "one line when it starts, one when it ends"
    assert "nobody reads again" not in str(plugin.flow_caches), "the cache keeps what a run shows, not its whole report"

    await fire("UserPromptSubmit", prompt="again")
    await fire("Stop")
    assert host.notes, "a turn without a running workflow still notifies"
    await plugin.stop()

    copy = workflows.meta("export const meta = { name: 'one', phases: [{ title: 'A' }] }\nconst x = { title: 'B' }")
    assert copy == {"name": "one", "phases": ["A"]}
    launch = (time.time() - 60, SCRIPT)
    os.remove(folder / "workflows" / "scripts" / f"review-it-{RUN}.js")
    os.remove(folder / "workflows" / f"{RUN}.json")
    assert workflows.read(str(transcript), {}, launch)[0][0]["name"] == "review-it", "a run without its own copy of the script"


asyncio.run(main())
print("ok")
