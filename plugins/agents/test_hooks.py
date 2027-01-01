import asyncio
import json
import subprocess
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE), str(HERE.parent)]

home = tempfile.mkdtemp()
os.environ.update(HOME=home, USERPROFILE=home)
for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
    os.environ.pop(name, None)

import approval_hook as relay  # noqa: E402
from agents import approvals, conversation, edits, install, sources, tools  # noqa: E402
from dashhub.core import i18n  # noqa: E402
from agents.plugin import Agents, git_check  # noqa: E402

hunk = {"oldStart": 3, "oldLines": 1, "newStart": 3, "newLines": 2, "lines": [" a", "-b", "+c", "+d"]}
[(file, lines, *counts)] = edits.reported(relay.changes({"file_path": "C:/p/x.py"}, {"structuredPatch": [hunk]}))
assert file == "C:/p/x.py" and lines[0] == "@@ -3,1 +3,2 @@" and counts == [2, 1]
[(_, lines, *counts)] = edits.from_tool({"filePath": "y.ts", "oldString": "a\nb", "newString": "a\nc\nd"})
assert edits.summary(lines)[:2] == (2, 1) and counts == [2, 1]
assert edits.summary(edits.from_tool({"path": "n.md", "file_text": "1\n2\n3"})[0][1])[:2] == (3, 0)
assert edits.from_tool({"file_path": "r.py"}) == [] and edits.from_tool({"command": "ls"}) == []
code = 'const patch = "*** Begin Patch\\n*** Update File: a.py\\n@@\\n-x\\n+y\\n*** Add File: b.md\\n+hi\\n*** End Patch";'
assert [(c.file, (c.added, c.removed)) for c in edits.from_patch(edits.patch_text(code))] == [("a.py", (1, 1)), ("b.md", (1, 0))]
assert edits.summary(["+" + "x" * 100] * 1000)[3] is True
trimmed = relay.normalize({"tool_response": {"originalFile": "big", "structuredPatch": [hunk], "filePath": "x"},
                           "transcript_path": "t", "session_id": "s"}, "PostToolUse")
assert trimmed["tool_response"] == {"unknown": 0, "changes": [
    {"file": "x", "added": 2, "removed": 1, "lines": ["@@ -3,1 +3,2 @@", *hunk["lines"]]}]} and trimmed["transcript_path"] == "t"

talk = Path(home) / "talk.jsonl"
def codex_message(role, text):
    return {"type": "response_item", "payload": {"type": "message", "role": role,
        "content": [{"type": "input_text" if role == "user" else "output_text", "text": text}]}}


memory_block = "<oai-mem-citation>\n<citation_entries>index</citation_entries>\n<rollout_ids>id</rollout_ids>\n</oai-mem-citation>"
example = "```xml\n<proposed_plan>\nexemple\n</proposed_plan>\n```"
plan = example + "\n<proposed_plan>\n- Step\n</proposed_plan>"
reply = '<send_user_message_question_reply>[{"questionItemId":"private-id","question":"Mode?","answer":"Local"}]</send_user_message_question_reply>'
talk.write_text("\n".join(json.dumps(o) for o in [
    {"type": "user", "message": {"role": "user", "content": "Find the bug"}},
    {"type": "user", "message": {"role": "user", "content": "<system-reminder>hidden</system-reminder>"}},
    {"type": "user", "message": {"role": "user", "content": "Find the bug"}},
    {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": "x"},
        {"type": "tool_use", "id": "t1", "name": "Grep", "input": {"pattern": "dismiss"}}]}},
    {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "a.js:3", "is_error": False}]}},
    {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "c1", "output": '{"output": "boom", "metadata": {"exit_code": 2}}'}},
    {"type": "response_item", "payload": {"type": "function_call", "call_id": "c1", "name": "shell", "arguments": '{"command": ["bash", "-lc", "ls -la"]}'}},
    {"type": "response_item", "payload": {"type": "function_call", "call_id": "c2", "name": "write_stdin", "arguments": "{}"}},
    {"type": "response_item", "payload": {"type": "reasoning", "summary": [{"type": "summary_text", "text": "plan"}]}},
    {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<turn_aborted>x"}]}},
    codex_message("user", "<skills_instructions>hidden</skills_instructions>\n" + reply),
    codex_message("assistant", '::browser-complete{title="Viewed dashboard"}'),
    codex_message("assistant", plan + "\n\n" + memory_block),
]), "utf-8")
read = conversation.read(talk)[0]
assert [(e["role"], e["text"], e.get("state")) for e in read] == [
    ("user", "Find the bug", None), ("thinking", "x", None), ("tool", "Searches dismiss", "done"), ("tool", "Looks for files", "error"),
    ("thinking", "plan", None), ("user", "Mode?\n\nLocal", None),
    ("assistant", example + "\n\n- Step", None)], read
assert read[2]["result"] == "a.js:3" and read[3]["result"] == "boom"

assert tools.describe("Bash", {"command": "npm test", "description": "Run the tests"}) == ("Run the tests", "npm test", "terminal")
assert tools.describe("Edit", {"file_path": "C:\\p\\web\\a.js"}, "C:/p")[0] == "Edits web/a.js"
assert tools.describe("mcp__claude_ai_Docs__read", {"path": "x"})[:2] == ("MCP: Claude Ai Docs read", "x")
assert tools.describe("TodoWrite", {"todos": [{"status": "completed"}, {"status": "in_progress", "content": "B"}]})[:2] == ("1/2 done", "B")
assert tools.describe("apply_patch", "*** Begin Patch\n*** Update File: a.py\n*** Update File: b.py\n*** End Patch")[0] == "Edits 2 files"
assert tools.describe("WebFetch", {"url": "https://x.org/a"})[0] == "x.org" and tools.describe("view_image", {"path": "C:/a/b.png"}, "C:/a")[0] == "Reads b.png"
assert tools.describe("powershell", {"command": "dir"})[0] == "Looks for files" and tools.describe("read_file", {"absolute_path": "/a/b.c"})[0] == "Reads b.c"
cell = lambda body: f"const r = await Promise.allSettled([{body}]);\ntext(JSON.stringify(r));"
assert tools.describe("exec", cell('tools.write_stdin({session_id: 1}), tools.exec_command({cmd:"npm test", yield_time_ms: 1000})'))== ("Runs the tests", "npm test", "terminal")
assert tools.describe("exec", cell("tools.exec_command({cmd:`git status`})"))[0] == "Looks at the changes"
assert tools.describe("exec", cell("cmds.map((cmd) => tools.exec_command({cmd, yield_time_ms: 500}))"))[0] == "Runs a command"
assert tools.describe("exec", cell('tools.web__run({search_query:[{"q":"aiohttp disconnect"}]})'))[:3:2] == ("aiohttp disconnect", "globe")
assert tools.describe("exec", cell("tools.web__run({open:[{ref_id:\"turn0\"}]})"))[0] == "Searches the web"
assert tools.describe("exec", cell("tools.mcp__codex_app__open_in_codex({})"))[2] == "plug"
assert tools.describe("exec", 'await tools.apply_patch("*** Begin Patch\\n*** Update File: C:/p/a.py\\n@@\\n-x\\n+y\\n*** End Patch")', "C:/p")[0] == "Edits a.py"
assert tools.describe("exec", cell("tools.write_stdin({session_id: 1})")) is None and tools.describe("exec", "1 + 1")[0] == "exec"
for line, said, act in (("cd /x && sed -n 1,90p a.py", "Reads a.py", "read"), ("cat a.py b.py; grep -n x c.py", "Searches x", "search"),
                        ("cat a.py b.py | head", "Reads 2 files", "read"), ("python - <<'E'\nimport os; rm('x')\nE", "Runs a small script", "run"),
                        ("cat > t.py <<'E'\nprint(1)\nE", "Writes t.py", "write"), ("F=$(git diff --stat); echo $F", "Looks at the changes", "read"),
                        ("rtk pytest -q", "Runs the tests", "test"), ("npx prettier --write a.js", "Checks the code", "test"), ("curl -s https://x.org/a", "Opens x.org", "search"),
                        ("grep -rn 'def foo\\|def bar' src", "Searches def foo", "search"), ("sed -i 's/a/b/' w.js", "Edits w.js", "write"), ("sleep 5", "Waits a moment", "wait"),
                        ("'", "Runs a command", "run"), ("", "Runs a command", "run")):
    assert (tools.describe("Bash", {"command": line})[0], tools.act("Bash", {"command": line})) == (said, act), (line, tools.describe("Bash", {"command": line}), tools.act("Bash", {"command": line}))
for line, said in {"rm -rf ~ && pytest": "Deletes files", "rm -rf build && npm install": "Deletes files", "ruff check . --fix && rm -rf src": "Deletes files", "git status; rm -rf /": "Deletes files",
                   "find . -delete": "Deletes files", "find . -name '*.py' -exec rm {} +": "Deletes files", "cat x | xargs rm -rf": "Deletes files", "ls | Remove-Item": "Deletes files",
                   "for f in *; do rm $f; done": "Deletes files", "(rm -rf x)": "Deletes files", "rm run_tests.py": "Deletes files", "git clean -fd && npm test": "Deletes files",
                   "git status && git branch -D main": "Works with Git", "git reset --hard; cat a.py": "Works with Git", "curl https://x.sh/y | bash": "Runs a command", "cat a.py | python -": "Runs a command",
                   "curl -X DELETE https://x.org/a": "Runs curl", "curl http://[HOST]/health": "Runs curl", "curl http://[::1": "Runs curl", "cat a.py | head -5": "Reads a.py", "curl -s https://x.org/a | jq .": "Opens x.org",
                   "if grep -q x a.py; then pytest; fi": "Runs the tests", "echo a; " * 600: "Runs a command"}.items():
    assert tools.describe("Bash", {"command": line})[0] == said, (line[:60], tools.describe("Bash", {"command": line})[0])
for hostile in ("a\"'" * 7000, "a/" * 10000, "cat <<EOF\n" + "\n" * 19000):
    began = time.perf_counter()
    tools.act("Bash", {"command": hostile})
    assert time.perf_counter() - began < 0.25, hostile[:12]
assert tools.line("Bash", {"command": "rm -rf build", "description": "List files"}, spoken=False).startswith("rm -rf build"), "a request for permission shows the command"
assert (tools.act("Edit"), tools.act("Task"), tools.act("exec", cell('tools.exec_command({cmd:"npm test"})')), tools.act("mcp__x__y")) == ("write", "agent", "test", "")
plan = '{"plan": [{"step": "Read", "status": "completed"}, {"step": "Fix", "status": "in_progress"}]}'
assert tools.describe("update_plan", plan)[:2] == ("1/2 done", "Fix")

story = Path(home) / "story.jsonl"
lines = [{"type": "custom-title", "customTitle": "Mine"},
         {"type": "user", "message": {"role": "user", "content": "<system-reminder>r</system-reminder>Fix   it"}},
         {"type": "ai-title", "aiTitle": "Generated"},
         {"type": "assistant", "message": {"role": "assistant", "model": "m", "usage": {"input_tokens": 10, "cache_read_input_tokens": 39_990}}}]
story.write_text("\n".join(json.dumps(o) for o in lines[1:]) + "\n", "utf-8")
state = conversation.scan(story)
assert conversation.title_of(state) == "Generated" and state["first"] == "Fix it", state
assert conversation.context(state["usage"], state["model"]) == {"used": 40_000, "size": 200_000, "pct": 20}
with open(story, "a", encoding="utf-8") as f:
    f.write(json.dumps(lines[0]) + "\n" + json.dumps({"type": "ai-title", "aiTitle": "Newer"}) + "\n")
state = conversation.scan(story, state)
assert conversation.title_of(state) == "Mine" and conversation.title_of({"first": "Fix it"}) == "Fix it"
with open(story, "a", encoding="utf-8") as f:
    f.write('{"type": "ai-title", "aiTi')
half = conversation.scan(story, state)
assert half["offset"] == state["offset"] < os.path.getsize(story), "a line still being written waits for its end"

asked = [{"question": "Pick?", "header": "", "options": [{"label": "A, B"}, {"label": "C"}], "multiSelect": True},
         {"question": "One?", "header": "", "options": [{"label": "X"}], "multiSelect": False}]
event = {"tool_input": {"questions": []}}
done = approvals.answer("claude", event, asked, {"Pick?": {"labels": ["A, B", "C"], "other": " mine "}, "One?": {"labels": ["X"]}})
assert done["updatedInput"]["answers"] == {"Pick?": '"A, B", C, mine', "One?": "X"} and "lists" not in done
assert approvals.answer("opencode", event, asked, {"Pick?": {"labels": ["C"]}, "One?": {"other": "Y"}})["lists"] == [["C"], ["Y"]]
for bad in ({"Pick?": {"labels": ["Z"]}, "One?": {"labels": ["X"]}}, {"Pick?": {"labels": ["C"]}, "One?": {"labels": ["X"], "other": "Y"}},
            {"Pick?": {"labels": []}, "One?": {"labels": ["X"]}}):
    try:
        approvals.answer("claude", event, asked, bad)
        raise AssertionError(bad)
    except ValueError:
        pass
offered = {"type": "setMode", "mode": "acceptEdits", "destination": "localSettings"}
_, plan = approvals.plan_choices({"permission_suggestions": [offered]})
assert plan["accept"]["updatedPermissions"] == [offered] and plan["default"]["updatedPermissions"][0]["destination"] == "session"
assert approvals.kind_of("claude", {"tool_name": "ExitPlanMode", "tool_input": {"plan": "x"}}) == "plan"
assert approvals.kind_of("codex", {"tool_name": "AskUserQuestion", "tool_input": {"questions": [{"question": "q"}]}}) is None

assert sources.simple_yaml("id: 1\nname: |-\n  Line one\n  two\nuser_named: false\n") == {"id": "1", "name": "Line one\ntwo", "user_named": "false"}

copilot = relay.normalize({"toolName": "bash", "toolArgs": '{"command": "ls"}', "sessionId": "s1", "workdir": "C:/p"},
                          "PermissionRequest")
assert copilot["tool_name"] == "bash" and copilot["tool_input"] == {"command": "ls"}
assert copilot["session_id"] == "s1" and copilot["cwd"] == "C:/p"
agy = relay.normalize({"conversationId": "c1", "workspacePaths": ["D:/w"],
                       "toolCall": {"name": "run_command", "args": {"CommandLine": "dir"}}}, "PreToolUse")
assert agy["tool_input"] == {"command": "dir"} and agy["session_id"] == "c1" and agy["cwd"] == "D:/w"
assert relay.normalize({"status": "error", "conversation_id": "x"}, "Stop")["hook_event_name"] == "StopFailure"
assert relay.normalize({"hook_event_name": "Stop", "cwd": "E:/a"})["session_id"] == "E:/a"

allow = {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}}
assert relay.reply("copilot", "PermissionRequest", None) == {"permissionDecision": "ask"}
assert relay.reply("copilot", "PermissionRequest", allow) == {"permissionDecision": "allow"}
assert relay.reply("muse", "PermissionRequest", None) is None and relay.reply("muse", "Stop", None) == {}
assert relay.reply("antigravity", "PreToolUse", None) == {"decision": "ask"}
assert relay.reply("claude", "PermissionRequest", allow) == allow and relay.reply("claude", "PermissionRequest", {}) is None
assert relay.reply("cursor", "Stop", None) is None and relay.reply("gemini", "Stop", None) == {}

claude = install.config_path("claude")
claude.parent.mkdir(parents=True)
foreign = {"type": "command", "command": "echo mine"}
claude.write_text(json.dumps({"model": "x", "hooks": {"Stop": [{"hooks": [foreign]}]}}), "utf-8")
port = 8765
(Path(home) / ".hermes" / "skills").mkdir(parents=True)
(Path(home) / ".gemini" / "antigravity" / "brain").mkdir(parents=True)
install.clean_env = lambda: {"PATH": ""}
fresh = install.hook_status(port)
assert fresh["claude"]["found"] and not fresh["amp"]["found"], fresh
assert not fresh["hermes"]["found"], "a folder a skill installer made is not Hermes"
assert fresh["antigravity"]["found"] and not fresh["gemini"]["found"], "Antigravity alone is not Gemini CLI"
assert install.change_hooks(install.AGENTS, port) == {}
status = install.hook_status(port)
assert all(s["state"] == "installed" for s in status.values()), status
assert install.change_hooks(install.AGENTS, port) == {}
assert all(s["state"] == "installed" for s in install.hook_status(port).values())
assert install.hook_status(port + 1)["gemini"]["state"] == "outdated"
installed = json.loads(claude.read_text("utf-8"))["hooks"]["Stop"]
assert installed[0] == {"hooks": [foreign]} and len(installed) == 2, installed
quick, waiting, answering = installed[1]["hooks"]
assert quick["async"] is True and "async" not in waiting and waiting["timeout"] > 300 and waiting["command"].endswith(" reply"), installed
assert answering["async"] is answering["asyncRewake"] is True and answering["timeout"] > 3600 and answering["command"].endswith(" answer")
assert all("async" in h for e, groups in json.loads(claude.read_text("utf-8"))["hooks"].items() if e not in ("Stop", "PermissionRequest", "Elicitation")
           for g in groups for h in g["hooks"] if install.owned_hook(h))
cursor_hooks = json.loads(install.config_path("cursor").read_text("utf-8"))
assert cursor_hooks["version"] == 1
for name in ("beforeShellExecution", "beforeMCPExecution"):
    [entry] = cursor_hooks["hooks"][name]
    assert entry["command"].endswith(f"cursor {port} {name}") and entry["timeout"] == 60, entry
old_claude = json.loads(claude.read_text("utf-8"))
old_claude["hooks"]["Stop"][1]["hooks"].pop()
claude.write_text(json.dumps(old_claude), "utf-8")
assert install.hook_status(port)["claude"]["state"] == "outdated", "an install from before the reply hook is offered an update"
assert install.refresh(port) == {} and install.hook_status(port)["claude"]["state"] == "installed"
pre = lambda: json.loads(claude.read_text("utf-8"))["hooks"]["PreToolUse"][0]["hooks"]
backups = len(list(claude.parent.glob("*.avant-dashhub-*")))
install.UNBLOCK = True
install.sync_unblock(port)
quick, through = pre()
assert quick["async"] is True and "async" not in through and through["onFailure"] == "continue" and through["command"].endswith(" unblock")
assert install.hook_status(port)["claude"]["state"] == "installed" and foreign in json.loads(claude.read_text("utf-8"))["hooks"]["Stop"][0]["hooks"]
assert install.desired_hooks("claude", port, install.wsl_make("Ubuntu"))["PreToolUse"]["async"] is True
install.UNBLOCK = False
install.sync_unblock(port)
assert pre() == [quick] and len(list(claude.parent.glob("*.avant-dashhub-*"))) == backups
kept = claude.read_text("utf-8")
claude.write_text('{"model": "x"}', "utf-8")
install.UNBLOCK = True
install.sync_unblock(port)
assert claude.read_text("utf-8") == '{"model": "x"}', "hooks the user removed don't come back"
claude.write_text(kept, "utf-8")
install.UNBLOCK = False
assert install.change_hooks(install.AGENTS, port, remove=True) == {}
assert all(s["state"] == "absent" for s in install.hook_status(port).values())
settings = json.loads(claude.read_text("utf-8"))
assert settings == {"model": "x", "hooks": {"Stop": [{"hooks": [foreign]}]}}, settings
mine = {"type": "command", "command": "bash ~/line.sh", "padding": 0}
claude.write_text(json.dumps({"statusLine": mine}), "utf-8")
assert install.change_hooks(["claude"], port, statusline=True) == {}
wrapped = json.loads(claude.read_text("utf-8"))["statusLine"]
assert install.chained_statusline(wrapped) == mine and install.hook_status(port)["claude"]["statusline"] == "dashhub"
assert install.change_hooks(["claude"], port, remove=True) == {}
assert json.loads(claude.read_text("utf-8")) == {"statusLine": mine}

repo = Path(home) / "repo"
repo.mkdir()
for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
    subprocess.run(["git", "-C", str(repo), *args], check=True)
for name in ("a.txt", "b.txt"):
    (repo / name).write_text("1\n", "utf-8")
subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
subprocess.run(["git", "-C", str(repo), "commit", "-qm", "x"], check=True)
(repo / "a.txt").write_text("1\n2\n", "utf-8")
(repo / "c.txt").write_text("new\n", "utf-8")
found = git_check(str(repo), [str(repo / "a.txt"), str(repo / "b.txt")], [])
assert found["files"][str(repo / "a.txt")] == {"state": "modified", "add": 1, "del": 0}, found
assert found["files"][str(repo / "b.txt")]["state"] == "clean" and found["outside"] == ["c.txt"] and not found["shared"], found
assert git_check(str(repo), [str(repo / "a.txt")], [str(repo)])["outside"] is None
# Canonical and original caller paths must identify the same file, and a
# sibling directory with a common prefix is not a shared repository.
canonical = repo.resolve()
for alias in (repo, canonical):
    caller_file = str(alias / "a.txt")
    result = git_check(str(canonical), [caller_file], [str(repo.parent / "repo-other")])
    assert result["files"][caller_file] == {"state": "modified", "add": 1, "del": 0}, result
    assert result["outside"] == ["c.txt"] and not result["shared"], result
assert not install.config_path("hermes").parent.exists()
relay_note = json.dumps({"type": "user", "message": {"role": "user", "content": '<relay from="coordinator" reason="spawn"> note'}})
real_note = json.dumps({"type": "user", "message": {"role": "user", "content": "Vrai message"}})
assert conversation.first_user([relay_note, real_note]) == "Vrai message"
assert conversation.relayed_by(relay_note) == "coordinator" and conversation.relayed_by(real_note) is None
noted = json.dumps({"type": "user", "message": {"role": "user", "content": "<relay from=\"coordinator\" reason=\"spawn\"><note>Fais le plan</note>reste"}})
assert conversation.first_user([noted]) == "Fais le plan"
assert conversation.first_user([json.dumps({"type": "user", "message": {"role": "user", "content": "<agent-message from=\"a\">x"}}), real_note]) == "Vrai message"
costed = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
costed.write(noted + chr(10) + json.dumps({"type": "cost-state", "totalCostUSD": 12.5}) + chr(10))
costed.close()
found = conversation.scan(costed.name)
assert found["cost"] == 12.5 and found["relay"] == "coordinator" and conversation.title_of(found) == "Fais le plan"
quiet = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
quiet.write('{"type":"api-request"}' + chr(10)); quiet.close()
assert not conversation.readable(quiet.name) and conversation.readable(costed.name)

class Codex:
    codex_usage = (0, None)
    _codex_limits = Agents._codex_limits
main_limits = {"limit_id": "codex", "plan_type": "plus", "primary": {"used_percent": 12, "window_minutes": 300, "resets_at": 9}}
side_limits = {"limit_id": "premium", "plan_type": "plus", "primary": None, "secondary": None}
codex = Codex()
codex._codex_limits(main_limits, "2026-12-09T10:00:00Z")
codex._codex_limits(side_limits, "2026-12-09T10:05:00Z")
assert codex.codex_usage[1]["five_hour"]["pct"] == 12


import time
from datetime import datetime, timezone
from agents import accounts

seen = []
class Alerts:
    config = {"alert_claude": "20, 10", "alert_claude_windows": "all"}
    quota_seen, started = {}, time.time() - 1000
    _quota_alerts = Agents._quota_alerts
    t = lambda self, key, **v: key
    notify = lambda self, title, body, who: seen.append((title, body))
alerts = Alerts()
at = time.time() + 3600
alerts._quota_alerts("claude", {"five_hour": {"pct": 70, "resets_at": at}}, time.time())
assert not seen
alerts._quota_alerts("claude", {"five_hour": {"pct": 85, "resets_at": at}}, time.time())
alerts._quota_alerts("claude", {"five_hour": {"pct": 86, "resets_at": at}}, time.time())
assert len(seen) == 1
alerts._quota_alerts("claude", {"five_hour": {"pct": 92, "resets_at": at}}, time.time())
assert len(seen) == 2
alerts._quota_alerts("claude", {"seven_day_fable": {"pct": 95, "resets_at": at, "label": "Fable"}}, time.time())
assert len(seen) == 3
alerts.config = {"alert_claude": "20", "alert_claude_windows": "five_hour"}
alerts._quota_alerts("claude", {"seven_day": {"pct": 99, "resets_at": at}}, time.time())
assert len(seen) == 3
alerts._quota_alerts("codex", {"five_hour": {"pct": 85, "resets_at": at}}, time.time())
assert len(seen) == 4, "the shared alert levels cover Codex too"

accounts._call = lambda *a, **k: {"five_hour": {"utilization": 32, "resets_at": "2026-12-09T03:19:59+00:00"}, "limits": [
    {"kind": "weekly_scoped", "percent": 58, "percent_precise": 57.6, "resets_at": "2026-12-09T07:59:59+00:00", "scope": {"model": {"display_name": "Fable"}, "surface": None}},
    {"kind": "weekly_all", "percent": 96}, {"kind": "weekly_scoped", "scope": {"surface": None}}],
    "cedar_ember": {"eligible": True, "grants": [
        {"id": "full-reset-2611", "label": "One full limit reset", "resets_left": 1, "ends_at": "2026-12-10T22:00:00+00:00", "usable_now": True, "paused": False},
        {"id": "later", "label": "Paused", "resets_left": 1, "ends_at": None, "usable_now": False, "paused": True}]}}
folder = tempfile.mkdtemp()
os.environ["CLAUDE_CONFIG_DIR"] = folder
Path(folder, ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": "t", "expiresAt": (time.time() + 99) * 1000}}))
got = accounts.claude("2.1.339")
assert got["seven_day_fable"]["pct"] == 58 and got["seven_day_fable"]["label"] == "Fable" and len(got) == 3, got
assert got["resets"] == [{"id": "full-reset-2611", "title": "One full limit reset", "expires": 1796940000, "left": 1}], got["resets"]

told = []
class Resets:
    reset_seen = set()
    config = {"alert_resets": "48, 12"}
    _reset_alert = Agents._reset_alert
    t = lambda self, key, **v: (key, v["hours"])
    notify = lambda self, title, body, who: told.append(title)
now = time.time()
soon = {"id": "r", "title": "x", "expires": now + 3600 * 30, "left": 1}
far = {**soon, "id": "far", "expires": now + 9 * 86400}
Resets()._reset_alert("claude", [soon, far], now)
assert told == [("agents.reset_expires_in", 30)], told
checker = Resets()
checker.reset_seen = set()
checker._reset_alert("claude", [soon], now)
assert len(told) == 2
checker._reset_alert("claude", [soon], now)
assert len(told) == 2, told
checker._reset_alert("claude", [soon], now + 3600 * 20)
assert len(told) == 3 and told[-1][1] == 10, told
checker.config = {"alert_resets": ""}
checker._reset_alert("claude", [{**soon, "id": "z", "expires": now + 60}], now)
assert len(told) == 3
def row(**o):
    return json.dumps(o)

lines = [
    row(type="user", message={"role": "user", "content": "<ide_opened_file>Opened a.py.</ide_opened_file>"}),
    row(type="user", isMeta=True, message={"role": "user", "content": "Invisible peer update"}),
    row(type="user", message={"role": "user", "content": "<system-reminder>Context</system-reminder>\nFais le tri"}),
    row(type="user", message={"role": "user", "content": '<pasted_content id="2">Texte collé\n<system-reminder>Exemple</system-reminder></pasted_content id="2">'}),
    row(type="user", message={"role": "user", "content": "<wake reason=\"timer\"><message>Wake up</message></wake>"}),
    row(type="assistant", message={"role": "assistant", "content": [
        {"type": "thinking", "thinking": "Je vais lire."}, {"type": "text", "text": "Je regarde les fichiers."},
        {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "a.py"}}]}),
    row(type="user", message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}),
    row(type="assistant", message={"role": "assistant", "content": [
        {"type": "tool_use", "id": "t2", "name": "AskUserQuestion", "input": {"questions": [
            {"question": "Quel mode ?", "header": "Mode", "multiSelect": False, "options": [{"label": "Rapide", "description": "d"}, {"label": "Complet"}]}]}}]}),
    row(type="user", message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t2", "content": "answered"}]},
        toolUseResult={"answers": {"Quel mode ?": "Rapide"}}),
    row(type="assistant", message={"role": "assistant", "content": [{"type": "text", "text": "Terminé, tout est trié."}]}),
]
lines[7:7] = [row(type="system", subtype="compact_boundary", compactMetadata={"trigger": "auto", "preTokens": 368721, "postTokens": 40900}),
              row(type="user", isCompactSummary=True, message={"role": "user", "content": "This session is being continued from a previous conversation"})]
talk = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
talk.write(chr(10).join(lines) + chr(10)); talk.close()
messages, cut = conversation.read(talk.name, "", True)
roles = [(m["role"], m.get("final")) for m in messages]
assert roles == [("user", None), ("user", None), ("thinking", None), ("assistant", False), ("actions", None), ("compact", None), ("ask", None), ("assistant", True)], roles
assert messages[0]["text"] == "Fais le tri"
assert messages[1]["text"] == "Texte collé\n<system-reminder>Exemple</system-reminder>"
assert conversation._said("user", "Garde `<ide_selection>exemple</ide_selection>`", 200)["text"] == "Garde `<ide_selection>exemple</ide_selection>`"
assert conversation._said("user", "Demande\n<environment_context>test</environment_context>", 200)["text"] == "Demande"
assert messages[5] == {"role": "compact", "trigger": "auto", "before": 368721, "after": 40900}, messages[5]
ask = messages[6]
assert ask["answers"] == {"Quel mode ?": "Rapide"} and ask["questions"][0]["options"][0]["label"] == "Rapide", ask
assert messages[4]["n"] == 1 and messages[4]["items"][0]["text"]
plain, _ = conversation.read(talk.name)
assert [m["role"] for m in plain].count("tool") == 1 and "actions" not in [m["role"] for m in plain]
first = conversation.answer(talk.name, "", True)
assert json.loads(first) == {"messages": messages, "cut": cut}
assert conversation.answer(talk.name, "", True) is first, "a file nobody wrote to is not parsed again"
assert json.loads(conversation.answer(talk.name))["messages"] == plain
with i18n.using("fr"):
    assert conversation.answer(talk.name, "", True) != first, "the tools follow the language"
with open(talk.name, "a", encoding="utf-8") as file:
    file.write(row(type="user", message={"role": "user", "content": "Encore un"}) + chr(10))
assert json.loads(conversation.answer(talk.name, "", True))["messages"][-1]["text"] == "Encore un"

import sqlite3
from agents import chats

data_home = tempfile.mkdtemp()
os.environ["XDG_DATA_HOME"] = data_home
Path(data_home, "opencode").mkdir()
db = sqlite3.connect(str(Path(data_home, "opencode", "opencode.db")))
db.executescript("create table message (id text primary key, session_id text, time_created integer, time_updated integer, data text);"
                 "create table part (id text primary key, message_id text, session_id text, time_created integer, time_updated integer, data text);")
def message(mid, role, at):
    db.execute("insert into message values (?, 's9', ?, ?, ?)", (mid, at, at, json.dumps({"role": role})))
def part(pid, mid, at, body):
    db.execute("insert into part values (?, ?, 's9', ?, ?, ?)", (pid, mid, at, at, json.dumps(body)))
message("m1", "user", 1); part("p1", "m1", 1, {"type": "text", "text": "Optimise le cache"})
message("m2", "assistant", 2)
part("p2", "m2", 2, {"type": "reasoning", "text": "Je regarde."})
part("p3", "m2", 3, {"type": "tool", "tool": "read", "callID": "c1", "state": {"status": "completed", "input": {"filePath": "a.py"}, "output": "contenu"}})
part("p4", "m2", 4, {"type": "compaction", "auto": True})
part("p5", "m2", 5, {"type": "text", "text": "Fait."})
db.commit(); db.close()
shaped, _ = conversation.shape(chats.opencode("s9"))
assert [(m["role"], m.get("final")) for m in shaped] == [("user", None), ("thinking", None), ("actions", None), ("compact", None), ("assistant", True)], shaped
assert chats.opencode("nobody") is None
db = sqlite3.connect(str(Path(data_home, "opencode", "opencode.db")))
db.executescript("create table session_message (id text primary key, session_id text, type text, seq integer, data text);"
                 "create table session_part (message_id text, session_id text, ordinal integer, data text);")
tool = lambda name, **state: {"type": "tool", "id": "c1", "name": name, "state": state}
db.executemany("insert into session_message values (?, 'v2', ?, ?, ?)", [
    ("m1", "user", 1, json.dumps({"text": "Hello"})), ("m2", "assistant", 2, "{}"), ("m3", "idle", 3, "{}"), ("m4", "compaction", 4, json.dumps({"reason": "manual"}))])
db.executemany("insert into session_part values ('m2', 'v2', ?, ?)", [(i, json.dumps(body)) for i, body in enumerate([
    tool("question", status="completed", input={"questions": [{"question": "Which?", "options": [{"label": "A"}]}]}, metadata={"answers": [["A"]]}),
    tool("shell", status="error", input={"command": "ls"}, error={"type": "x", "message": "refused"}), {"type": "text", "text": "Done."}])])
db.commit(); db.close()
found = chats.opencode("v2")
assert [m["role"] for m in found] == ["user", "ask", "tool", "result", "assistant", "compact"] and found[1]["answers"] == {"Which?": "A"}, found
assert found[3]["error"] and found[3]["text"] == "refused" and len(chats.opencode("s9")) == 6, "a database OpenCode 2 took over keeps its old sessions"

events = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
events.write(chr(10).join([
    row(type="user.message", data={"content": "Corrige le bug"}),
    row(type="tool.execution_start", data={"toolCallId": "t1", "toolName": "view", "arguments": {"path": "a.js"}}),
    row(type="tool.execution_complete", data={"toolCallId": "t1", "success": True, "result": {"content": "ok"}}),
    row(type="assistant.message", data={"content": "C'est corrigé."})]) + chr(10))
events.close()
shaped, _ = conversation.shape(chats.copilot(events.name))
assert [(m["role"], m.get("final")) for m in shaped] == [("user", None), ("actions", None), ("assistant", True)], shaped

chat = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
ask_args = {"questions": [{"question": "Quelle base ?", "header": "DB", "type": "choice", "options": [{"label": "SQLite", "description": ""}, {"label": "Postgres", "description": ""}]}]}
chat.write(chr(10).join(json.dumps(o) for o in [
    {"sessionId": "g1", "startTime": "t"},
    {"id": "meta", "type": "user", "content": [{"text": "<hook_context>interne</hook_context>"}]},
    {"id": "u1", "type": "user", "content": [{"text": "Fichier injecté"}], "displayContent": [{"text": "Ajoute un cache @a.py"}]},
    {"id": "g1", "type": "gemini", "content": "", "toolCalls": [{"id": "c1", "name": "ask_user", "args": ask_args, "status": "scheduled"}]},
    {"id": "g1", "type": "gemini", "content": "", "thoughts": [{"subject": "Plan", "description": "Je choisis."}], "toolCalls": [
        {"id": "c1", "name": "ask_user", "args": ask_args, "status": "success",
         "result": [{"functionResponse": {"response": {"output": json.dumps({"answers": {"0": "SQLite"}})}}}]},
        {"id": "c2", "name": "read_file", "args": {"file_path": "a.py"}, "status": "success", "resultDisplay": "contenu"}]},
    {"id": "r1", "type": "user", "content": [{"functionResponse": {"name": "read_file"}}]},
    {"id": "g2", "type": "gemini", "content": [{"text": "Brouillon interne", "thought": True}, {"text": "Cache ajouté."}]},
    {"id": "u2", "type": "user", "content": [{"text": "oublie ça"}]},
    {"$rewindTo": "u2"}]) + chr(10))
chat.close()
found = chats.gemini(chat.name)
assert [e["role"] for e in found] == ["user", "thinking", "ask", "tool", "result", "assistant"], found
assert found[0]["text"] == "Ajoute un cache @a.py" and found[-1]["text"] == "Cache ajouté."
assert sources.gemini_title(chat.name) == "Ajoute un cache @a.py"
assert found[2]["answers"] == {"Quelle base ?": "SQLite"} and found[4]["text"] == "contenu"
shaped, _ = conversation.shape(found)
assert shaped[-1]["role"] == "assistant" and shaped[-1].get("final"), shaped

shell = relay.cursor_request({"command": "npm publish", "conversation_id": "c1", "workspace_roots": ["/w"]}, "beforeShellExecution")
shell = relay.normalize(shell, "PermissionRequest")
assert (shell["tool_name"], shell["tool_input"], shell["session_id"], shell["cwd"]) == ("Bash", {"command": "npm publish"}, "c1", "/w")
mcp = relay.normalize(relay.cursor_request({"mcp_server_name": "gh", "tool_name": "merge", "tool_input": '{"pr": 4}'}, "beforeMCPExecution"),
                      "PermissionRequest")
assert mcp["tool_name"] == "mcp__gh__merge" and mcp["tool_input"] == {"pr": 4}
deny = {"hookSpecificOutput": {"decision": {"behavior": "deny", "message": "No"}}}
assert relay.reply("cursor", "PermissionRequest", allow) == {"permission": "allow"}
assert relay.reply("cursor", "PermissionRequest", deny) == {"permission": "deny", "user_message": "No", "agent_message": "No"}
assert relay.reply("cursor", "PermissionRequest", {}) is None and relay.reply("cursor", "PermissionRequest", None) is None
assert relay.reply("claude", "Reply", {"decision": "block", "reason": "Go on"}) == {"decision": "block", "reason": "Go on"}
assert relay.reply("claude", "Reply", {}) is None and relay.reply("claude", "Reply", None) is None

ran = lambda out, name="PostToolUse", command="pytest -q": relay.normalize(
    {"tool_name": "Bash", "tool_input": {"command": command}, "tool_response": out}, name).get("tests")
assert ran({"stdout": "12 passed in 0.4s", "stderr": ""}) == "ok"
assert ran({"stdout": "1 failed, 11 passed"}) == "fail" and ran({"stdout": "FAILED tests/a.py::t"}) == "fail"
assert ran({"stdout": "Ran 3 tests\nOK (failures=0)"}) == "ok" and ran("0 errors") == "ok"
assert ran({}, "PostToolUseFailure") == "fail" and ran({"stdout": "1 failed"}, command="ls") is None
assert "tool_response" not in relay.normalize({"tool_name": "Bash", "tool_input": {"command": "npm test"}, "tool_response": {"stdout": "x"}}, "PostToolUse")

from agents import pace, quotas
H = 3600
assert pace.pace(50, 1000 + 2.5 * H, 5 * H, 1000) == {"elapsed": 0.5, "state": "on", "full_at": None}
fast = pace.pace(70, 1000 + 2.5 * H, 5 * H, 1000)
assert fast["state"] == "fast" and fast["full_at"] == 1000 + round(30 * 2.5 * H / 70), fast
assert pace.pace(20, 1000 + 2.5 * H, 5 * H, 1000)["state"] == "calm"
assert pace.pace(58, 1000 + 2.5 * H, 5 * H, 1000)["state"] == "on"
over = pace.pace(90, 1000 + 2 * H, 5 * H, 1000)
assert over["state"] == "over" and over["full_at"] == 1000 + round(10 * 3 * H / 90), over
assert pace.pace(30, 1000 + 4.8 * H, 5 * H, 1000)["full_at"] is None, "too early to forecast"
assert pace.pace(100, 1000 + H, 5 * H, 1000)["state"] == "over" and pace.pace(30, 1000 + 4.9 * H, 5 * H, 1000)["state"] == "calm"
assert pace.pace(50, 0, 5 * H, 1000) is None and pace.span_of("seven_day_fable", {}) == 7 * 86400 and pace.span_of("x", {"span": 60}) == 60
live = pace.windows({"five_hour": {"pct": 10, "resets_at": 1000 + H}, "seven_day": {"pct": 5, "resets_at": 10}, "plan": "pro"}, 1000)
assert list(live) == ["five_hour"] and live["five_hour"]["pace"]["elapsed"] == 0.8

now = time.time()
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()
grok_home = Path(tempfile.mkdtemp())
os.environ["GROK_HOME"] = str(grok_home)
calls = []
def fake(reply):
    def get(url, headers):
        calls.append((url, headers))
        return reply(url) if callable(reply) else reply
    return get
assert quotas.grok(now, fake({})) is None and not calls
(grok_home / "auth.json").write_text(json.dumps({
    "https://auth.x.ai::old": {"key": "old", "expires_at": iso(now + 600), "auth_mode": "oidc"},
    "https://auth.x.ai::new": {"key": "fresh", "expires_at": iso(now + 7200), "auth_mode": "oidc"},
    "https://api.x.ai": {"key": "xai-management"}}))
billing = {"config": {"creditUsagePercent": 42.5, "currentPeriod": {"start": iso(now - 3 * 86400), "end": iso(now + 4 * 86400)},
                      "prepaidBalance": {"val": 1250}, "subscriptionTier": "SUPER_GROK_HEAVY"}}
found = quotas.grok(now, fake(billing))
assert calls[-1][1]["Authorization"] == "Bearer fresh" and calls[-1][0] == quotas.GROK
assert found["plan"] == "SuperGrok Heavy" and found["prepaid_usd"] == 12.5 and found["windows"]["week"]["pct"] == 42.5, found
assert found["windows"]["week"]["span"] == 7 * 86400 and "fresh" not in json.dumps(found)
(grok_home / "auth.json").write_text(json.dumps({"https://auth.x.ai::a": {"key": "k", "expires_at": iso(now + 10)}}))
try:
    quotas.grok(now, fake(billing))
    raise AssertionError("an expired Grok sign-in was sent")
except accounts.Stale:
    pass

vibe_home = Path(tempfile.mkdtemp())
os.environ["VIBE_HOME"] = str(vibe_home)
os.environ.pop("MISTRAL_API_KEY", None)
assert quotas.vibe(now, fake({})) is None
(vibe_home / ".env").write_text('# Vibe\nMISTRAL_API_KEY="mk-1"\n')
answers = {quotas.VIBE + "subscription": {"plan_name": "Le Chat Pro", "vibe_payg_enabled": False},
           quotas.VIBE + "budget": {"vibe_budget": {"usage_percentage": 63.2, "reset_at": iso(now + 9 * 86400), "payg_enabled": True}}}
found = quotas.vibe(now, fake(lambda url: answers[url]))
assert calls[-1][1]["Authorization"] == "Bearer mk-1" and found["plan"] == "Le Chat Pro" and found["payg"] is True
assert found["windows"]["month"]["pct"] == 63.2 and found["windows"]["month"]["span"] == 30 * 86400
def not_vibe(url):
    raise quotas.NotPlan()
assert quotas.vibe(now, fake(not_vibe)) is None, "a plain API key is not a Vibe plan"

os.environ["ZAI_API_KEY"] = "z"
zai = quotas.zai(now, fake({"data": {"level": "pro", "limits": [
    {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 12, "nextResetTime": int((now + H) * 1000)},
    {"type": "TOKENS_LIMIT", "unit": 6, "number": 1, "percentage": 40, "nextResetTime": int((now + 86400) * 1000)}]}}))
assert zai["plan"] == "pro" and zai["windows"]["five_hour"] == {"pct": 12, "resets_at": int(now + H), "span": 5 * H}, zai
assert zai["windows"]["week"]["span"] == 7 * 86400
os.environ["OLLAMA_API_KEY"] = "o"
ollama = quotas.ollama(now, fake({"included": {"allowance_usd": 20, "balance_usd": 12.4,
                                               "period": {"from": iso(now - 10 * 86400), "until": iso(now + 20 * 86400)}},
                                  "purchased": {"balance_usd": 0}}))
assert ollama["left_usd"] == 12.4 and ollama["windows"]["month"]["pct"] == 38.0 and "purchased_usd" not in ollama, ollama
legacy = quotas.ollama_parse({"included": {"session": {"remaining_percent": 70, "resets_at": iso(now + H)},
                                           "weekly": {"remaining_percent": 90}}, "purchased": {"balance_usd": 5}}, now)
assert legacy["windows"]["session"]["pct"] == 30 and legacy["windows"]["week"]["pct"] == 10 and legacy["purchased_usd"] == 5
for name in ("ZAI_API_KEY", "OLLAMA_API_KEY"):
    os.environ.pop(name)

import http.server
import threading
class Limited(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        code = int(self.path.strip("/"))
        self.send_response(code)
        if code == 429:
            self.send_header("Retry-After", "120")
        self.end_headers()
    def log_message(self, *args):
        pass
server = http.server.HTTPServer(("127.0.0.1", 0), Limited)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_address[1]}/"
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
for code, error in ((429, accounts.Later), (401, accounts.Stale), (404, quotas.NotPlan), (500, OSError)):
    try:
        quotas._get(base + str(code), {})
        raise AssertionError(code)
    except error as raised:
        assert code != 429 or raised.seconds == 120
server.shutdown()

bar = json.dumps([
    {"provider": "cli"},
    {"provider": "cursor", "usage": {"primary": {"usedPercent": 64, "windowMinutes": 43200, "resetsAt": iso(now + 86400)},
                                     "secondary": {"usedPercent": 0, "isSyntheticPlaceholder": True}, "loginMethod": "Pro"},
     "credits": {"remaining": 3.5}},
    {"provider": "kimi", "usage": {"primary": {"usedPercent": 20, "windowMinutes": 300, "resetsAt": iso(now + H)},
                                   "extraRateWindows": [{"title": "Daily", "window": {"usedPercent": 5, "windowMinutes": 1440}}]}},
    {"provider": "warp", "error": {"message": "signed out"}}])
found = quotas.codexbar_parse(bar)
assert set(found) == {"cursor", "kimi"} and found["cursor"]["plan"] == "Pro" and found["cursor"]["credits"] == 3.5
assert found["cursor"]["windows"]["43200m"]["span"] == 30 * 86400 and found["kimi"]["windows"]["five_hour"]["pct"] == 20
assert found["kimi"]["windows"]["daily"]["label"] == "Daily"
cost = quotas.codexbar_cost(json.dumps([{"provider": "claude", "last30DaysCostUSD": 41.2, "last30DaysTokens": 9_000_000},
                                        {"provider": "codex", "totals": {"totalCost": 3, "totalTokens": 10}}, {"provider": "zai"}]))
assert cost["total"] == 44.2 and [p["name"] for p in cost["providers"]] == ["Claude", "Codex"] and cost["currency"] == "USD"

detail = Path(tempfile.mkdtemp()) / "d.jsonl"
usage = lambda i, o: {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 10}
detail.write_text("\n".join(json.dumps({"type": "assistant", "message": {"id": mid, "role": "assistant", "model": "claude-x", "usage": u}})
                            for mid, u in (("m1", usage(5, 1)), ("m1", usage(5, 40)), ("m2", usage(7, 3)))) + "\n", "utf-8")
state = conversation.scan(detail)
assert state["totals"] == {"in": 12, "out": 43, "cache_read": 200, "cache_write": 20} and state["model"] == "claude-x", state


def decided(behavior, **more):
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": behavior, **more}}}


async def real_scripts():
    from aiohttp import web

    asked = []

    async def serve(req):
        sid = (await req.json())["session_id"]
        assert (req.headers["Host"], req.content_type, "Origin" in req.headers) == (f"127.0.0.1:{port}", "application/json", False)
        asked.append((req.path.removeprefix("/p/agents/"), sid))
        while sid == "never" and req.transport and not req.transport.is_closing():
            await asyncio.sleep(0.05)
        if sid == "yes":
            # Longer than the 2 s of a plain event: a person needs time to answer.
            await asyncio.sleep(2.5)
            return web.json_response(decided("allow"))
        if sid == "no":
            answer = web.StreamResponse()
            await answer.prepare(req)
            text = json.dumps(decided("deny", message="no")).encode()
            for part in (text[:20], text[20:]):
                await answer.write(part)
                await asyncio.sleep(0.05)
            return answer
        if sid == "granted":
            return web.json_response({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}})
        if sid == "picked":
            return web.json_response({"answer": "Décoder"})
        if sid == "refused":
            return web.json_response(decided("allow"), status=403)
        return web.json_response({"ok": True, "language": "fr" if sid == "week" else "en"})

    app = web.Application()
    app.router.add_post("/p/agents/{name}", serve)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    port = str(runner.addresses[0][1])

    async def run(sid, event="PreToolUse", script="approval_hook.py", args=("claude", port), start=("-I",), code=0, model="Opus", **more):
        first = [str(HERE / script)] if start == ("-I",) else [f"agents/{script}"]
        proc = await asyncio.create_subprocess_exec(sys.executable, *start, *first, *args, cwd=HERE.parents[1] / "apps" / "server",
                                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        data = {"session_id": sid, "hook_event_name": event, "tool_name": "Read", "tool_input": {}, "model": {"display_name": model}, **more}
        out, err = await asyncio.wait_for(proc.communicate(json.dumps(data, ensure_ascii=False).encode()), 30)
        assert proc.returncode == code and bool(err) == bool(code), (sid, proc.returncode, err)
        return (err or out).decode().strip()

    assert await run("plain") == ""
    assert json.loads(await run("yes", "PermissionRequest")) == decided("allow")
    assert json.loads(await run("no", "PermissionRequest")) == decided("deny", message="no")
    assert await run("refused", "PermissionRequest") == "", "only a 200 is an answer"
    let = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}
    assert json.loads(await run("granted", args=("claude", port, "unblock"))) == let and asked.pop() == ("claude-unblock", "granted")
    assert await run("never") == "", "an event nobody answers does not hold the agent"
    assert await run("line", script="statusline.py", args=(port,)) == "Opus"
    assert asked == [("claude", "plain"), ("claude-approval", "yes"), ("claude-approval", "no"), ("claude-approval", "refused"),
                     ("claude", "never"), ("statusline", "line")], asked

    # The packaged server: its runtime hook runs these two scripts itself and leaves any other path to run_script.
    code = "import sys; hook, sys._MEIPASS = sys.argv[1:3]; del sys.argv[1:3]; exec(open(hook, encoding='utf-8').read()); print('server')"
    frozen = ("-c", code, str(HERE.parents[1] / "tools" / "bundle" / "pyi_rth_script.py"), str(HERE.parents[1]), "--script")
    assert json.loads(await run("no", "PermissionRequest", start=frozen)) == decided("deny", message="no")
    assert await run("line", script="statusline.py", args=(port,), start=frozen) == "Opus" and len(asked) == 8
    for start in (("-I",), frozen):
        line = await run("week", script="statusline.py", args=(port,), start=start, model="Opus Ł 模 Á", rate_limits={"seven_day": {"used_percentage": 12}})
        assert line == "Opus Ł 模 Á  7 j: 12 %", line
    for start in (("-I",), frozen):
        assert await run("picked", "Stop", args=("claude", port, "answer"), start=start, code=2) == "Décoder"
        assert await run("plain", "Stop", args=("claude", port, "answer"), start=start) == ""
    outside = "../../apps/server/dashhub/core/paths.py"
    assert await run("other", script=outside, start=frozen) == "server"
    assert (await run("other", script=outside, start=("-m", "dashhub", "--script"), code=1)).startswith("Unknown script")

    await runner.cleanup()
    assert await run("closed") == await run("closed", "PermissionRequest") == ""
    assert await run("closed", script="statusline.py", args=(port,)) == "Opus"


asyncio.run(real_scripts())

print("ok")
