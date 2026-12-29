"""Lines counted for each agent, compared to what git says changed in a real repository."""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
home = tempfile.mkdtemp()
os.environ.update(HOME=home, USERPROFILE=home, DASHHUB_DATA=home)
for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "COPILOT_HOME"):
    os.environ.pop(name, None)

from activity.agents import AgentActivity  # noqa: E402
from agents import approval_hook as relay, edits, plugin as agents, sources  # noqa: E402


def git(repo, *args):
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True,
                          capture_output=True, text=True, encoding="utf-8").stdout


def hunks(repo, file):
    found = []
    for line in git(repo, "diff", "-U1", "--", file).split("\n"):
        if line.startswith("@@"):
            found.append({"oldStart": 1, "oldLines": 1, "newStart": 1, "newLines": 1, "lines": []})
        elif found and line[:1] in ("+", "-", " "):
            found[-1]["lines"].append(line)
    return found


class Bench:
    def __init__(self, repo):
        self.repo, self.calls = repo, 0
        self.host = SimpleNamespace(data=Path(home), settings={"port": 1}, set_state=lambda *_: None, kick=lambda *_: None,
                                    notify=lambda *a, **k: None, plugins={})
        self.plugin = agents.Agents(self.host, HERE)

    async def start(self):
        self.plugin._refresh_hooks = lambda: None
        await self.plugin.start()
        self.reducer = AgentActivity()
        self.reducer.begin(time.time() - 60)
        self.host.activity_agent_marker = self.reducer.mark

    def counted(self):
        rows = [r for r in self.reducer.drain(time.time()) if r.kind == "agent_event"]
        return (sum(r.added for r in rows), sum(r.removed for r in rows), sum(r.edits for r in rows if r.category == "unmeasured"))

    def truth(self):
        """What git measured since the last step, which then becomes the new starting point."""
        git(self.repo, "add", "-A")
        rows = [line.split("\t") for line in git(self.repo, "diff", "--cached", "--numstat").splitlines()]
        git(self.repo, "commit", "-qm", "step", "--allow-empty")
        return sum(int(r[0]) for r in rows), sum(int(r[1]) for r in rows), 0

    async def send(self, agent, name, tool, args, call=None, response=None, sid="one", **extra):
        event = {"session_id": sid, "tool_name": tool, "tool_input": json.loads(json.dumps(args)), "cwd": str(self.repo),
                 **({"tool_use_id": call} if call else {}), **({"tool_response": response} if response is not None else {}), **extra}
        event = json.loads(json.dumps(relay.normalize(event, name)))
        await self.plugin._watch(agent, event)
        self.plugin._event(agent, event)

    async def play(self, agent, tool, args, act=None, response=None, name="PostToolUse", **extra):
        self.calls += 1
        call = f"call-{self.calls}"
        await self.send(agent, "PreToolUse", tool, args, call, **extra)
        if act:
            act()
        await self.send(agent, name, tool, args, call, response() if callable(response) else response, **extra)
        return self.counted()


async def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        repo = Path(folder) / "sample"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / ".gitattributes").write_text("* -text\n")
        bench = Bench(repo)
        await bench.start()
        path = lambda name: str(repo / name)
        write = lambda name, text: lambda: (repo / name).write_bytes(text.encode())
        text = "".join(f"line {i}\n" for i in range(40))
        checks = 0

        async def same(what, *args, unmeasured=0, expected=None, **kwargs):
            nonlocal checks
            found, truth = await bench.play(*args, **kwargs), bench.truth()
            wanted = expected if expected is not None else (*truth[:2], unmeasured)
            assert found == wanted, f"{what}: counted {found}, git says {truth}"
            checks += 1

        bench.truth()
        await same("Claude writes a new file", "claude", "Write", {"file_path": path("a.py"), "content": text}, write("a.py", text),
                   {"type": "create", "filePath": path("a.py"), "content": text, "structuredPatch": []})
        changed = text.replace("line 3\n", "line three\nand more\n")
        await same("Claude edits", "claude", "Edit", {"file_path": path("a.py"), "old_string": "line 3\n", "new_string": "line three\nand more\n"},
                   write("a.py", changed), lambda: {"filePath": path("a.py"), "structuredPatch": hunks(repo, "a.py")})
        big = "".join(f"{i} " + "x" * 120 + "\n" for i in range(3000))
        await same("a very large new file", "claude", "Write", {"file_path": path("big.txt"), "content": big}, write("big.txt", big),
                   {"type": "create", "filePath": path("big.txt"), "structuredPatch": []})
        await same("a very large edit", "claude", "MultiEdit", {"file_path": path("big.txt"), "edits": []}, write("big.txt", big.replace("x\n", "y\n")),
                   lambda: {"filePath": path("big.txt"), "structuredPatch": hunks(repo, "big.txt")})

        def shell_diff(*names, **more):
            return lambda: {"stdout": "", "bashEditDiff": {
                "files": [{"filePath": n, "hunks": hunks(repo, n)} for n in names], "changedFiles": [path(n) for n in names],
                "changedLines": [{"added": sum(x[0] == "+" for h in hunks(repo, n) for x in h["lines"]),
                                  "removed": sum(x[0] == "-" for h in hunks(repo, n) for x in h["lines"])} for n in names], **more}}

        await same("Claude edits with sed", "claude", "Bash", {"command": "sed -i s/line/row/ a.py"},
                   write("a.py", changed.replace("line", "row")), shell_diff("a.py"))
        await same("git brings lines back", "claude", "Bash", {"command": "git -C . checkout main -- a.py"}, write("a.py", text),
                   shell_diff("a.py"), expected=(0, 0, 0))
        await same("a shell that changed a file nobody could read", "claude", "Bash", {"command": "make assets"}, None,
                   {"bashEditDiff": {"changedFiles": [path("x.png")], "changedLines": [None]}}, unmeasured=1)
        await same("a shell that changed nothing", "claude", "Bash", {"command": "echo a > /dev/null && ls 2>&1"}, None, {"stdout": ""})
        await same("Claude in PowerShell", "claude", "PowerShell", {"command": f"Set-Content -Path {path('ps.txt')} -Value \"a`nb\""},
                   write("ps.txt", "a\nb\n"), {"stdout": ""})
        await same("PowerShell writes where nobody looks", "claude", "PowerShell", {"command": "$x | Out-File $target"}, None, {"stdout": ""}, unmeasured=1)

        cells = {"cells": [{"id": "c1", "source": ["a = 1\n", "b = 2"]}]}
        found = await bench.play("claude", "NotebookEdit", {"notebook_path": path("n.ipynb"), "cell_id": "c1", "new_source": "a = 1\nb = 3\nc = 4"},
                                 None, {"notebook_path": path("n.ipynb"), "original_file": json.dumps(cells)})
        assert found == (2, 1, 0), found
        old = json.dumps({"cells": [{"source": "a = 1\nb = 2\nc = 3"}, {"source": []}]})
        for args, original, wanted in (({"cell_id": "cell-0", "new_source": "a = 1\nb = 5\nc = 3"}, old, (1, 1, 0)),
                                       ({"cell_id": "cell-0", "new_source": "", "edit_mode": "delete"}, old, (0, 3, 0)),
                                       ({"cell_id": "cell-1", "new_source": "d = 4"}, old, (1, 0, 0)),
                                       ({"cell_id": "cell-9", "new_source": "d = 4"}, old, (0, 0, 1)),
                                       ({"cell_id": "cell-0", "new_source": "d = 4"}, None, (0, 0, 1)),
                                       ({"new_source": "d = 4", "edit_mode": "insert"}, None, (1, 0, 0))):
            found = await bench.play("claude", "NotebookEdit", {"notebook_path": path("n.ipynb"), **args}, None,
                                     {"notebook_path": path("n.ipynb"), "original_file": original})
            assert found == wanted, (args, found)

        body = "one\r\ntwo\r\nform\x0cfeed\r\nthree"
        await same("Windows line ends, form feed, no last line end", "gemini", "write_file", {"file_path": path("w.txt"), "content": body}, write("w.txt", body))
        await same("a whole file rewritten with one line changed", "gemini", "write_file", {"file_path": path("a.py"), "content": text.replace("line 9\n", "nine\n")},
                   write("a.py", text.replace("line 9\n", "nine\n")))
        await same("Gemini's own numbers", "gemini", "replace", {"file_path": path("a.py"), "old_string": "nine", "new_string": "9"},
                   write("a.py", text.replace("line 9\n", "9\n")), lambda: {"returnDisplay": {
                       "fileDiff": git(repo, "diff", "a.py"), "fileName": "a.py", "filePath": path("a.py"),
                       "diffStat": {"model_added_lines": 1, "model_removed_lines": 1}}})
        await same("replace all", "cursor", "StrReplace", {"path": path("a.py"), "old_string": "line", "new_string": "row", "replace_all": True},
                   write("a.py", text.replace("line", "row")))
        await same("a refused edit", "qwen", "edit", {"file_path": path("a.py"), "old_string": "nope", "new_string": "x\ny"}, None, {"error": {"message": "not found"}})
        await same("an edit that found nothing to replace", "kiro", "fsReplace", {"path": path("a.py"), "oldStr": "nope", "newStr": "x\ny"})
        patch = "*** Begin Patch\n*** Update File: a.py\n@@\n-row 0\n+zero\n*** Delete File: ps.txt\n*** Add File: new.md\n+hello\n+there\n*** End Patch"

        def apply():
            write("a.py", text.replace("line", "row").replace("row 0\n", "zero\n"))()
            write("new.md", "hello\nthere\n")()
            (repo / "ps.txt").unlink()

        await same("a patch over three files", "droid", "ApplyPatch", {"input": patch}, apply)
        await same("a lock file", "droid", "Create", {"file_path": path("package-lock.json"), "content": text}, write("package-lock.json", text), expected=(0, 0, 0))
        await same("OpenCode's own numbers", "opencode", "edit", {"filePath": path("new.md"), "oldString": "there", "newString": "you"},
                   write("new.md", "hello\nyou\n"), {"metadata": {"filediff": {"file": path("new.md"), "additions": 1, "deletions": 1}}})
        await same("another tool with a path and a text", "claude", "mcp__notes__create", {"path": "/inbox", "content": "a\nb"}, expected=(0, 0, 0))
        await same("a script without a window", "claude", "Write", {"file_path": path("sdk.py"), "content": "1\n2\n"}, write("sdk.py", "1\n2\n"),
                   {"type": "create", "filePath": path("sdk.py"), "structuredPatch": []}, entrypoint="sdk-cli")
        assert ("claude", "one") in bench.plugin.sessions and not any(k[1] == "sdk" for k in bench.plugin.sessions)

        event, name = relay.cline_event({"taskId": "t", "postToolUse": {"toolName": "replace_in_file", "success": True, "parameters": {
            "path": path("new.md"), "diff": "------- SEARCH\nhello\n=======\nhi\nall\n+++++++ REPLACE"}}}, "PostToolUse")
        assert (event["tool_name"], name) == ("replace_in_file", "PostToolUse")
        assert edits.from_tool({"path": "n", "diff": "<<<<<<< SEARCH\na\n=======\nb\nc\n>>>>>>> REPLACE"})[0][2:] == (2, 1)

        # Two agents at once: the slow command of one sees the lines the other wrote meanwhile.
        await bench.send("claude", "PreToolUse", "Bash", {"command": "npm run format"}, "slow", sid="slow")
        write("a.py", text + "from the other\nagent\n")()
        await bench.send("claude", "PostToolUse", "Edit", {"file_path": path("a.py")}, "quick", {"filePath": path("a.py"), "structuredPatch": hunks(repo, "a.py")}, sid="quick")
        write("b.css", "a\n")()
        git(repo, "add", "-N", "b.css")
        await bench.send("claude", "PostToolUse", "Bash", {"command": "npm run format"}, "slow", shell_diff("a.py", "b.css")(), sid="slow")
        found, truth = bench.counted(), bench.truth()
        assert found == truth, (found, truth)

        # The same for an edit tool measured by reading the file: it waited for approval while another agent wrote there.
        kept = (repo / "a.py").read_text()
        late = {"file_path": path("a.py"), "content": kept + "quick\nslow\n"}
        await bench.send("gemini", "PreToolUse", "write_file", late, "g1", sid="slow")
        write("a.py", kept + "quick\n")()
        await bench.send("claude", "PostToolUse", "Edit", {"file_path": path("a.py")}, "q2", {"filePath": path("a.py"), "structuredPatch": hunks(repo, "a.py")}, sid="quick")
        write("a.py", kept + "quick\nslow\n")()
        await bench.send("gemini", "PostToolUse", "write_file", late, "g1", sid="slow")
        found, truth = bench.counted(), bench.truth()
        assert found == truth == (2, 0, 0), (found, truth)

        await same("a command that failed after it wrote", "gemini", "run_shell_command", {"command": f"echo a > {path('half.txt')} && exit 1"},
                   write("half.txt", "a\n"), name="PostToolUseFailure")
        huge = ("x" * 99 + "\n") * 9_900
        await same("a file almost too large", "gemini", "write_file", {"file_path": path("huge.txt"), "content": huge}, write("huge.txt", huge))
        await same("a file grown too large to read", "gemini", "write_file", {"file_path": path("huge.txt"), "content": huge * 2},
                   write("huge.txt", huge * 2), expected=(0, 0, 1))
        await same("a script that calls a service", "claude", "mcp__forge__create_or_update_file", {"path": "a.py", "content": text},
                   entrypoint="sdk-cli", expected=(0, 0, 0))

        await shells(bench, repo, same, shell_diff, write, path, text)

        # Claude's hooks are not waited for: an edit can be heard of after the start of the command that follows it.
        kept = (repo / "a.py").read_text()
        write("a.py", kept + "1\n" * 10)()
        response = {"filePath": path("a.py"), "structuredPatch": hunks(repo, "a.py")}
        bench.truth()
        await bench.send("claude", "PreToolUse", "Bash", {"command": "make format"}, "formatted")
        await bench.send("claude", "PostToolUse", "Edit", {"file_path": path("a.py")}, "before", response)
        write("a.py", kept + "1\n" * 10 + "2\n" * 6)()
        await bench.send("claude", "PostToolUse", "Bash", {"command": "make format"}, "formatted", shell_diff("a.py")())
        assert bench.counted() == (16, 0, 0)

        # Amp says nothing before it writes a file: a new one is exact, one written over is not measured.
        born = edits.born
        for when, wanted in ((time.time(), (40, 0, 0)), (0, (0, 0, 1))):
            edits.born = lambda _: when
            await bench.send("amp", "PostToolUse", "create_file", {"path": path("a.py"), "content": text}, f"amp-{when}")
            assert bench.counted() == wanted
        edits.born = born
        assert edits.from_tool({"path": "n", "old_str": ", debug", "new_str": ""})[0][2:] == (1, 1)
        assert edits.from_tool({"path": "n", "old_str": "x\n", "new_str": ""})[0][2:] == (0, 1)

        # What an agent types must never hold the server, however it is written.
        began = time.perf_counter()
        for hard in ("\n".join('std::cout << "v" << x << std::endl;' for _ in range(3000)), "echo " + "QUJD" * 25_000 + " | base64 -d > out.bin",
                     "git " + "-c " * 5000, '"' + '\\"' * 9000, "<<<<<<< SEARCH\n=======\n" * 5000,
                     "sed " * 5000, "perl -" * 3300, "open(" * 4000, "New-Item " * 2200, "--fix --check " * 1400, "bash -c 'x' " * 1600):
            edits.targets("Bash", {"command": hard}, str(repo))
            edits.may_write(hard), edits.moves(hard), edits.from_tool({"path": "n", "diff": hard})
        assert time.perf_counter() - began < 2, time.perf_counter() - began
        assert edits.may_write("cat <<EOF > a.txt\nx\nEOF") and not edits.may_write("cat <<EOF\na > b\nEOF")
        assert edits.targets("Bash", {"command": "echo a > '\\??\\UNC\\host\\share\\a.txt'"}, "") == []

        # The same hook delivered twice is one edit.
        for _ in range(2):
            await bench.send("claude", "PostToolUse", "Write", {"file_path": path("t.py"), "content": "a\n"}, "twice",
                             {"type": "create", "filePath": path("t.py"), "structuredPatch": []})
        assert bench.counted() == (1, 0, 0)
        args = {"file_path": path("t2.py"), "content": "a\n"}
        await bench.send("gemini", "PreToolUse", "write_file", args, "again")
        write("t2.py", "a\n")()
        for _ in range(2):
            await bench.send("gemini", "PostToolUse", "write_file", args, "again")
        assert bench.counted() == (1, 0, 0)
        # Without an id, two copies on each side of a round second are still one call, and a later one is another.
        real = time.time
        for at, wanted in ((3.95, (1, 1, 0)), (4.05, (0, 0, 0)), (9, (1, 1, 0))):
            agents.time.time = lambda: real() // 4 * 4 + at - 12
            await bench.send("amp", "PostToolUse", "edit_file", {"path": path("t2.py"), "old_str": "a\n", "new_str": "b\n"})
            agents.time.time = real
            assert bench.counted() == wanted, at

        # A picture of the files taken for a call that never ends goes away with the tracking.
        await bench.send("gemini", "PreToolUse", "write_file", args, "refused")
        bench.host.activity_agent_marker = None
        await bench.send("gemini", "PostToolUse", "write_file", args, "other")
        assert not bench.plugin.watched
        bench.host.activity_agent_marker = bench.reducer.mark

        # Another PC sends its hooks as they are, without the relay.
        request = SimpleNamespace(get=lambda key: "Laptop", content_type="application/json", query={"agent": "claude"}, json=lambda: asyncio.sleep(0, {
            "session_id": "far", "hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_use_id": "r1", "cwd": "/home/someone/site",
            "tool_input": {"file_path": "/home/someone/site/a.py"},
            "tool_response": {"filePath": "/home/someone/site/a.py", "originalFile": "secret", "structuredPatch": [{"lines": [" a", "-b", "+c", "+d"]}]}}))
        await bench.plugin.remote_hook(request)
        assert bench.counted() == (2, 1, 0)

        opencode_waits()
        opencode_answers()
        await codex(bench)
        await copilot(bench)
        await bench.plugin.stop()
        print(f"lines: {checks} agent edits match git, plus Codex, Copilot, remote and parallel sessions: ok")


async def shells(bench, repo, same, shell_diff, write, path, text):
    """Commands, whose changes are named, reported, half known or silent."""
    # Nothing is known of a command that failed, except that it writes.
    await same("Claude writes, then its tests fail", "claude", "Bash", {"command": "cat > n.py <<'EOF'\n1\n2\nEOF\npytest"},
               write("n.py", "1\n2\n"), name="PostToolUseFailure", expected=(0, 0, 1))
    await same("Claude reads, and that fails", "claude", "Bash", {"command": "grep x n.py 2>/dev/null"}, None, name="PostToolUseFailure")
    write("a.py", text)()
    bench.truth()
    for i, command in enumerate(("git checkout -b feature && python gen.py", "ruff format . && git stash list", "git merge-base HEAD main; make x",
                                 "git restore --staged a.py && make x", "git switch -c x 2>&1 | tail -1")):
        await same(command, "claude", "Bash", {"command": command}, write("a.py", text + "x\n" * (i + 1)), shell_diff("a.py"))
    for i, command in enumerate(("git checkout -b f origin/main", "gh pr checkout 12", "bash -c 'git pull'", 'powershell -NoProfile -Command "git checkout main"')):
        await same(command, "claude", "Bash", {"command": command}, write("a.py", text + "y\n" * (i + 1)), shell_diff("a.py"), expected=(0, 0, 0))
    assert not edits.moves('git commit -m "undo git pull"') and not edits.moves("bash -c \"git commit -m 'undo git pull'\"")

    # Claude says nothing for a folder it gave up on, whatever it says for another one.
    silent = {"command": "cat > n.py <<'EOF'\n1\nEOF"}
    await same("a folder Claude reports", "claude", "Bash", silent, None, {"stdout": ""}, expected=(0, 0, 0))
    await same("a folder Claude never reported", "claude", "Bash", silent, None, {"stdout": ""}, cwd="/elsewhere", expected=(0, 0, 1))
    gone = {"bashEditDiff": {"files": [], "unavailable": "snapshot failed"}}
    await same("a folder Claude gave up on", "claude", "Bash", silent, None, gone, expected=(0, 0, 1))
    await same("reading in that folder", "claude", "Bash", {"command": "ls"}, None, gone, expected=(0, 0, 0))

    write("a.py", text)()
    bench.truth()
    # The first names its file, the others say only that they write.
    await same("a formatter on one file", "gemini", "run_shell_command", {"command": f"ruff format {path('a.py')}"}, write("a.py", text.replace("line", "row")))
    for command in ("npx prettier --write src", "black . &> log", "cargo fmt", "npx eslint --fix src", 'bash -c "sed -i s/a/b/ *.py"'):
        await same(command, "cursor", "Shell", {"command": command}, None, expected=(0, 0, 1))
    for command in ("black --check .", "ruff format --diff .", "eslint --fix-dry-run .", "make &>/dev/null", "rm -rf dist", "cp -r a b"):
        await same(command, "cursor", "Shell", {"command": command}, None, expected=(0, 0, 0))
    await same("a copy", "cursor", "Shell", {"command": f"cp {path('a.py')} {path('copy.py')}"}, write("copy.py", text.replace("line", "row")))
    await same("a deleted file", "claude", "PowerShell", {"command": f"Remove-Item {path('copy.py')}"}, (repo / "copy.py").unlink, {"stdout": ""})
    await same("a named file and a pattern", "gemini", "run_shell_command", {"command": f"sed -i 's/row 1$/one/' *.css {path('a.py')}"},
               write("a.py", text.replace("line", "row").replace("row 1\n", "one\n")), unmeasured=1)


def opencode_waits():
    """OpenCode must not write before DashHub has read the file."""
    if not shutil.which("node"):
        return
    folder = Path(tempfile.mkdtemp())
    (folder / "relay.py").write_text("import sys\nsys.stdin.read()\nopen(sys.argv[1], 'w').close()\n", "utf-8")
    # A slow runner can need more than a second to start Python.
    bridge = (HERE / "bridges" / "opencode.js").read_text("utf-8").replace("ask(payload, 1000)", "ask(payload, 25000)")
    (folder / "bridge.mjs").write_text(bridge.replace("{RELAY}", json.dumps([sys.executable, str(folder / "relay.py"), str(folder / "read")])), "utf-8")
    (folder / "run.mjs").write_text("""import fs from "node:fs";
import plugin from "./bridge.mjs";
const hooks = await plugin.server({});
for (const tool of ["read", "write"]) {
  await hooks["tool.execute.before"]({ tool, callID: tool }, { args: {} });
  console.log(tool, fs.existsSync(process.argv[2]));
  await new Promise((resolve) => setTimeout(resolve, 1500));
  fs.rmSync(process.argv[2], { force: true });
}
process.exit();""", "utf-8")
    said = subprocess.run(["node", str(folder / "run.mjs"), str(folder / "read")], capture_output=True, text=True, timeout=30)
    assert said.stdout.split() == ["read", "false", "write", "true"], said


def opencode_answers():
    """Each request and each answer carry the id of the request, and one answered at once in OpenCode asks for no card."""
    if not shutil.which("node"):
        return
    folder = Path(tempfile.mkdtemp())
    (folder / "relay.py").write_text("""import json, sys
event = json.loads(sys.stdin.read())
with open(sys.argv[1], "a") as f:
    f.write(json.dumps(event) + chr(10))
decision = {"behavior": "allow", "lists": [["Tea"], ["Milk", "Oat"]]} if event.get("request_id") == "frm_1" else {"behavior": "deny"}
if event["session_id"] == "two":
    print(json.dumps({"hookSpecificOutput": {"decision": decision}}))
""", "utf-8")
    (folder / "bridge.mjs").write_text((HERE / "bridges" / "opencode.js").read_text("utf-8").replace(
        "{RELAY}", json.dumps([sys.executable, str(folder / "relay.py"), str(folder / "sent")])), "utf-8")
    (folder / "run.mjs").write_text("""import plugin from "./bridge.mjs";
const { event } = await plugin.server({ serverUrl: "http://127.0.0.1:9" });
const say = (type, properties) => event({ event: { type, properties: { sessionID: "s", ...properties } } });
await say("permission.asked", { id: "quick", permission: "bash" });
await say("permission.replied", { requestID: "quick" });
await say("permission.asked", { id: "slow", permission: "bash" });
await say("question.asked", { id: "which", questions: [] });
setTimeout(() => process.exit(), 4000);""", "utf-8")
    subprocess.run(["node", str(folder / "run.mjs")], check=True, timeout=30)
    sent = sorted((e["hook_event_name"], e["request_id"]) for e in map(json.loads, (folder / "sent").read_text().splitlines()))
    assert sent == [("PermissionReplied", "quick"), ("PermissionRequest", "slow"), ("PermissionRequest", "which")], sent

    # OpenCode 2: an object with setup(), forms in place of questions, and the events of every folder.
    (folder / "sent").unlink()
    (folder / "two.mjs").write_text("""import plugin from "./bridge.mjs";
const replies = [];
const options = [{ value: "tea", label: "Tea" }, { value: "coffee", label: "Coffee" }];
const field = { key: "q0", title: "Drink", description: "Which?", type: "string", options, custom: true };
const created = (id, fields) => ({ type: "form.created", location: { directory: "here" }, data: { form: { id, sessionID: "two", title: "Questions", fields } } });
const events = [
  created("frm_1", [field, { key: "q1", description: "Extras?", type: "multiselect", options: [{ value: "milk", label: "Milk" }], custom: true }]),
  created("frm_2", [field]),
  created("frm_3", [{ key: "n", type: "number" }]),
  { type: "permission.asked", location: { directory: "here" }, data: { id: "per_1", sessionID: "two", action: "shell", resources: ["ls"] } },
  { type: "session.execution.started", data: { sessionID: "two" } },
  { type: "session.execution.started", data: { sessionID: "elsewhere" } },
  { type: "session.renamed", location: { directory: "there" }, data: { sessionID: "elsewhere", title: "x" } },
];
await plugin.setup({
  location: { directory: "here" }, event: { subscribe: async function* () { yield* events; } }, tool: { hook: async () => {} },
  permission: { reply: async (x) => replies.push(x) },
  session: { form: { reply: async (x) => replies.push(x), cancel: async (x) => replies.push(x) } },
});
setTimeout(() => { console.log(JSON.stringify(replies)); process.exit(); }, 4000);""", "utf-8")
    env = {k: v for k, v in os.environ.items() if k != "OPENCODE_PID"}
    said = json.loads(subprocess.run(["node", str(folder / "two.mjs")], check=True, capture_output=True, text=True, timeout=30, env=env).stdout)
    assert sorted(said, key=str) == sorted([
        {"sessionID": "two", "formID": "frm_1", "answer": {"q0": "tea", "q1": ["milk", "Oat"]}}, {"sessionID": "two", "formID": "frm_2"},
        {"sessionID": "two", "requestID": "per_1", "decision": "reject"}], key=str), said
    sent = sorted((e["session_id"], e["hook_event_name"]) for e in map(json.loads, (folder / "sent").read_text().splitlines()))
    assert sent == [("two", "Notification"), *[("two", "PermissionRequest")] * 3, ("two", "UserPromptSubmit")], sent


def stamp(at=None):
    return datetime.fromtimestamp(at or time.time(), timezone.utc).isoformat().replace("+00:00", "Z")


async def codex(bench):
    root = Path(home) / ".codex"
    rollout = root / "sessions" / time.strftime("%Y/%m/%d") / "rollout-2026-01-01T00-00-00-01a25271-b94a-7933-86f1-8f0f9ddd547e.jsonl"
    rollout.parent.mkdir(parents=True)
    patch = "*** Begin Patch\n*** Update File: a.py\n@@\n-x\n+y\n+z\n*** End Patch"

    def say(*rows, shown=True):
        with open(rollout, "a", encoding="utf-8") as file:
            file.writelines(json.dumps({"timestamp": stamp(at), "type": kind, "payload": payload}) + "\n" for kind, payload, at in rows)
        bench.plugin._codex(str(root), *bench.plugin._codex_scan(str(root)))
        return bench.counted() if shown else None

    def item(kind, now=None, **payload):
        return ("event_msg" if kind.endswith(("completed", "end")) else "response_item"), {"type": kind, **payload}, now

    call = lambda n, text: item("custom_tool_call", name="apply_patch", call_id=n, input=text)
    done = lambda n, text="Success": item("custom_tool_call_output", call_id=n, output=json.dumps({"output": text, "metadata": {"exit_code": 0 if text == "Success" else 1}}))
    changes = {"a.py": {"type": "update", "unified_diff": "@@ -1 +1,2 @@\n-x\n+y\n+z\n"}, "b.py": {"type": "add", "content": "1\n2\n3\n"}}
    confirmed = item("item_completed", item={"type": "FileChange", "id": "f1", "status": "completed", "changes": changes})
    assert say(call("c1", patch), confirmed, done("c1")) == (5, 1, 0)
    refused = item("item_completed", item={"type": "FileChange", "id": "f2", "status": "declined", "changes": changes})
    assert say(call("c2", patch), refused, done("c2")) == (0, 0, 0)
    assert say(item("patch_apply_end", call_id="c3", success=True, changes=changes)) == (5, 1, 0)
    # A version that confirms nothing: the patch counts once its call succeeded, even when both arrive in two reads.
    assert say(call("c4", patch)) == (0, 0, 0) and say(done("c4")) == (2, 1, 0)
    assert say(call("c5", patch), done("c5", "failed")) == (0, 0, 0)
    shell = lambda n, cmd: item("function_call", name="exec_command", call_id=n, arguments=json.dumps({"cmd": cmd}))
    assert say(shell("c6", "cat > x.txt <<'EOF'\na > b\nEOF"), done("c6")) == (0, 0, 1)
    assert say(shell("c7", "grep -n 'a > b' x.txt 2>/dev/null"), done("c7")) == (0, 0, 0)
    # A patch written before a command started, read in the log after it, is not taken off that command.
    say(item("patch_apply_end", time.time() - 3, call_id="c9", success=True, changes={"late.py": {"type": "add", "content": "1\n" * 50}}))
    bench.plugin._count_edit({"agent": "claude", "id": "one", "project": "sample"}, "after", [edits.Change("late.py", [], 10, 0)], began=time.time() - 1)
    assert bench.counted() == (10, 0, 0)
    old = item("patch_apply_end", time.time() - 3600, call_id="c8", success=True, changes=changes)
    assert say(old) == (0, 0, 0), "from before tracking started"

    # A fork opens with a copy of the earlier session, stamped with the time of the fork.
    edit = lambda n, at: item("patch_apply_end", at, call_id=n, success=True, changes=changes)
    forked = time.time() - 20
    rollout = rollout.with_name("rollout-2026-01-01T00-00-01-01a25271-b94a-7933-86f1-8f0f9ddd5999.jsonl")
    copied = (("session_meta", {"id": "f", "forked_from_id": "01a25271-b94a-7933-86f1-8f0f9ddd547e"}, forked),
              item("task_started", forked, turn_id="t1"), call("c1", patch), edit("c1", forked), shell("c6", "cat > x.txt"), done("c6"))
    say(*((kind, payload, forked + .1) for kind, payload, _ in copied), shown=False)
    assert not [r for r in bench.reducer.drain(time.time()) if r.kind == "agent_event"], "neither the lines nor the tasks"
    assert say(edit("c20", forked + 10)) == (5, 1, 0)


async def copilot(bench):
    folder = sources.copilot_folder("cop")
    folder.mkdir(parents=True)
    (folder / "workspace.yaml").write_text(f"id: cop\ncwd: {bench.repo}\n", "utf-8")
    log = folder / "events.jsonl"
    args = {"path": str(bench.repo / "c.py"), "file_text": "1\n2\n"}
    log.write_text("", "utf-8")
    await bench.send("copilot", "PostToolUse", "create", args, sid="cop")
    rows = [{"type": "tool.execution_start", "data": {"toolCallId": "k0", "toolName": "create", "arguments": {"path": "package-lock.json"}}}]
    rows += [{"type": "tool.execution_complete", "timestamp": stamp(), "data": {
        "toolCallId": call, "success": True, "toolTelemetry": {"metrics": {"linesAdded": added, "linesRemoved": 0}}}} for call, added in (("k0", 40), ("k1", 2))]
    log.write_text("".join(json.dumps(row) + "\n" for row in rows), "utf-8")
    bench.plugin._event("copilot", {"session_id": "cop", "hook_event_name": "SessionEnd"})
    assert bench.counted() == (2, 0, 0)


asyncio.run(main())
