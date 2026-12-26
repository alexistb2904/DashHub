import json
import os
import re
import socket
import sys

APPROVERS = {"claude", "codex", "copilot", "cursor", "muse", "opencode", "qwen", "workbuddy", "zcode", "kiro", "antigravity"}
ANTIGRAVITY_ASKS = {"run_command"}
CLINE = {"TaskStart": "taskStart", "TaskResume": "taskResume", "TaskCancel": "taskCancel", "TaskComplete": "taskComplete",
         "PreToolUse": "preToolUse", "PostToolUse": "postToolUse", "UserPromptSubmit": "userPromptSubmit", "PreCompact": "preCompact"}
CLINE_NAMES = {"TaskStart": "SessionStart", "TaskResume": "SessionStart", "TaskCancel": "Interrupt", "TaskComplete": "Stop"}
CURSOR_ASKS = {"beforeShellExecution", "beforeMCPExecution"}
REPLY_WAIT = 310
TEST_COMMAND = re.compile(r"\b(pytest|py\.test|unittest|jest|vitest|mocha|cargo test|go test|dotnet test|npm (run )?test|yarn test|"
                          r"pnpm test|make test|rspec|phpunit|gradlew test)\b")
# A count above zero ("1 failed", "Failed: 2", "failures=1"), FAILED lines, a traceback or a non-zero exit. "0 errors" passes.
TEST_FAILED = re.compile(r"\b[1-9]\d*\s+(failed|failures?|errors?)\b|\b(failed|failures?|errors?)(:\s*|=)[1-9]|(?-i:\bFAIL(ED)?\b)"
                         r"|traceback|assertionerror|exit code [1-9]", re.I)
ASKS = {"AskUserQuestion", "ExitPlanMode"}
MAX_DIFF = 200_000
MAX_EVENT = 1_500_000
ALIASES = {"CommandLine": "command", "FilePath": "file_path", "Path": "path", "Url": "url", "Query": "query",
           "Pattern": "pattern"}


def first(*values):
    return next((value for value in values if value), None)


def normalize(event, name=""):
    call = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else {}
    args = first(event.get("tool_input"), event.get("toolInput"), event.get("toolArgs"), call.get("args"))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {"command": args}
    if isinstance(args, dict):
        args = {ALIASES.get(key, key): value for key, value in args.items()}
    roots = first(event.get("workspace_roots"), event.get("workspacePaths"), event.get("workspaceRoots"))
    cwd = first(event.get("cwd"), event.get("workdir"), event.get("workspaceRoot"), roots[0] if isinstance(roots, list) else None,
                os.getcwd())
    event.update(
        hook_event_name=name or event.get("hook_event_name") or event.get("hookEventName") or "",
        tool_name=first(event.get("tool_name"), event.get("toolName"), call.get("name")) or "",
        tool_input=args if isinstance(args, dict) else {},
        cwd=cwd,
        session_id=str(first(event.get("session_id"), event.get("sessionId"), event.get("conversation_id"),
                             event.get("conversationId"), event.get("taskId"), os.environ.get("GEMINI_SESSION_ID"), cwd)),
    )
    if event["hook_event_name"] == "Stop" and event.get("status") == "error":
        event["hook_event_name"] = "StopFailure"
    response = event.pop("tool_response", None)
    outputs = [response] + [event.pop(bulky, None) for bulky in ("tool_output", "toolResult")]
    if event["hook_event_name"] == "PostToolUse" and "command" not in event["tool_input"] and any(refused(o) for o in outputs):
        event["hook_event_name"] = "PostToolUseFailure"
    tests = test_result(event, outputs)
    if tests:
        event["tests"] = tests
    if found := changes(event["tool_input"], response):
        event["tool_response"] = found
    return event


def refused(output):
    return isinstance(output, dict) and bool(output.get("is_error") is True or output.get("success") is False or output.get("error")
                                             or output.get("resultType") in ("failure", "denied", "rejected"))


def split(text):
    lines = text.replace("\r\n", "\n").split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def changes(args, response):
    """What the tool itself reports it changed, one entry per file, or None when it does not say."""
    if not isinstance(response, dict):
        return None
    args = args if isinstance(args, dict) else {}
    found, room, unknown = [], MAX_DIFF, 0

    def add(file, lines, added=None, removed=None):
        nonlocal room
        lines = [line for line in lines if isinstance(line, str)]
        size = sum(map(len, lines))
        counted = [sum(line.startswith(sign) for line in lines) if n is None else n for sign, n in (("+", added), ("-", removed))]
        found.append({"file": str(file or ""), "added": counted[0], "removed": counted[1], "lines": lines if size <= room else []})
        room -= min(size, room)

    def hunks(patch):
        return [line for hunk in patch if isinstance(hunk, dict) and isinstance(hunk.get("lines"), list)
                for line in (f"@@ -{hunk.get('oldStart')},{hunk.get('oldLines')} +{hunk.get('newStart')},{hunk.get('newLines')} @@", *hunk["lines"])]

    def body(patch):
        lines = split(patch) if isinstance(patch, str) else []
        return lines[next((i for i, line in enumerate(lines) if line.startswith("@@")), len(lines)):]

    shell = response.get("bashEditDiff")
    details = response.get("metadata") if isinstance(response.get("metadata"), dict) else {}
    display = response.get("returnDisplay")
    file = first(response.get("filePath"), args.get("file_path"), args.get("filePath"), args.get("path"))
    if isinstance(shell, dict):
        shown = {str(f.get("filePath")).replace("\\", "/"): hunks(f["hunks"]) for f in shell.get("files") or []
                 if isinstance(f, dict) and isinstance(f.get("hunks"), list)}
        counts = shell.get("changedLines") if isinstance(shell.get("changedLines"), list) else []
        names = shell.get("changedFiles") if isinstance(shell.get("changedFiles"), list) else []
        for i, name in enumerate(names or list(shown)):
            path = str(name).replace("\\", "/")
            lines = next((v for k, v in shown.items() if path == k or path.endswith("/" + k) or k.endswith("/" + path)), None)
            n = counts[i] if i < len(counts) and isinstance(counts[i], dict) else None
            if n and all(type(n.get(k)) is int for k in ("added", "removed")):
                add(name, lines or [], n["added"], n["removed"])
            elif lines is not None:
                add(name, lines)
            else:
                unknown += 1
        more = shell.get("moreFiles")
        unknown += more if type(more) is int else 0
        if not found and not unknown and shell.get("unavailable"):
            return {"unavailable": True}
    elif isinstance(response.get("structuredPatch"), list):
        lines = hunks(response["structuredPatch"])
        content = args.get("content")
        if not lines and response.get("type") == "create" and isinstance(content, str):
            lines = ["+" + line for line in split(content)]
        add(file, lines)
    elif isinstance(args.get("new_source"), str):
        old, mode, cell = None, args.get("edit_mode"), str(args.get("cell_id") or "")
        try:
            cells = json.loads(response["original_file"])["cells"]
            old = next((c.get("source") or "" for c in cells if c.get("id") == cell), None)
            # Older notebooks have no cell ids. Claude calls their cells cell-0, cell-1 and so on.
            if old is None and (place := re.fullmatch(r"cell-(\d+)", cell)):
                old = cells[int(place[1])].get("source") or ""
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            pass
        if old is None and mode != "insert":
            return {"changes": [], "unknown": 1}
        import difflib

        before = [] if mode == "insert" else split(old if isinstance(old, str) else "".join(map(str, old)))
        add(first(response.get("notebook_path"), args.get("notebook_path")),
            list(difflib.unified_diff(before, [] if mode == "delete" else split(args["new_source"]), lineterm="", n=2))[2:])
    elif isinstance(display, dict) and isinstance(display.get("fileDiff"), str):
        stat = display.get("diffStat") if isinstance(display.get("diffStat"), dict) else {}
        plus, minus = stat.get("model_added_lines"), stat.get("model_removed_lines")
        add(first(display.get("filePath"), file), body(display["fileDiff"]), *((plus, minus) if type(plus) is int and type(minus) is int else ()))
    elif details:
        listed = details.get("files") if isinstance(details.get("files"), list) else [details.get("filediff")]
        for f in listed:
            if isinstance(f, dict) and type(f.get("additions")) is int and type(f.get("deletions")) is int:
                add(first(f.get("filePath"), f.get("file"), file), body(first(f.get("patch"), f.get("diff"), details.get("diff") if len(listed) == 1 else "")),
                    f["additions"], f["deletions"])
        if not found and details.get("exists") is False and isinstance(args.get("content"), str):
            add(file, ["+" + line for line in split(args["content"])])
        if not found:
            return None
    else:
        return None
    return {"changes": found, "unknown": unknown, **({"shell": True} if isinstance(shell, dict) else {})}


def _text(value):
    if isinstance(value, dict):
        return "\n".join(v for v in value.values() if isinstance(v, str))
    if isinstance(value, list):
        return "\n".join(_text(v) for v in value)
    return value if isinstance(value, str) else ""


def test_result(event, outputs):
    """"ok" or "fail" for a test run that just ended, judged here so the output itself never leaves the hook."""
    name, args = event["hook_event_name"], event["tool_input"]
    command = args.get("command") if isinstance(args, dict) else None
    if name not in ("PostToolUse", "PostToolUseFailure") or not isinstance(command, str) or not TEST_COMMAND.search(command):
        return None
    if name == "PostToolUseFailure":
        return "fail"
    return "fail" if TEST_FAILED.search("\n".join(_text(o) for o in outputs)) else "ok"


def cline_event(event, name):
    inner = event.pop(CLINE.get(name, ""), None)
    inner = inner if isinstance(inner, dict) else {}
    if name in ("PreToolUse", "PostToolUse"):
        event.update(tool_name=str(inner.get("tool") or inner.get("toolName") or ""), tool_input=inner.get("parameters") if isinstance(inner.get("parameters"), dict) else {})
        if name == "PostToolUse" and inner.get("success") is False:
            name = "PostToolUseFailure"
    elif name == "UserPromptSubmit":
        event["prompt"] = str(inner.get("prompt") or "")[:2000]
    return event, CLINE_NAMES.get(name, name)


def borrowed(agent):
    """Grok runs the hooks of Claude Code and Cursor as its own. Those calls belong to Grok, or to nobody when Grok has its own."""
    if agent not in ("claude", "cursor") or not os.environ.get("GROK_HOOK_EVENT"):
        return agent
    home = os.environ.get("GROK_HOME") or os.path.join(os.path.expanduser("~"), ".grok")
    return None if os.path.exists(os.path.join(home, "hooks", "dashhub.json")) else "grok"


def cursor_request(event, name):
    """A Cursor beforeShellExecution / beforeMCPExecution call in the PermissionRequest shape."""
    if name == "beforeShellExecution":
        command = event.get("command")
        event.update(tool_name="Bash", tool_input={"command": command if isinstance(command, str) else ""})
    else:
        args = event.get("tool_input")
        if isinstance(args, str):
            try:
                parsed = json.loads(args)
            except ValueError:
                parsed = None
            args = parsed if isinstance(parsed, dict) else {"input": args}
        event.update(tool_name=f"mcp__{event.get('mcp_server_name') or 'mcp'}__{event.get('tool_name') or 'tool'}",
                     tool_input=args if isinstance(args, dict) else {})
    return event


def reply(agent, name, result):
    if name == "Reply":
        return result if isinstance(result, dict) and result.get("decision") == "block" and result.get("reason") else None
    output = result.get("hookSpecificOutput") if isinstance(result, dict) else None
    decision = output.get("decision") if isinstance(output, dict) else None
    behavior = decision.get("behavior") if isinstance(decision, dict) else None
    if agent == "cline":
        return {"cancel": False}
    if agent == "antigravity" and name == "PermissionRequest":
        if behavior == "allow":
            return {"decision": "allow"}
        if behavior == "deny":
            return {"decision": "deny", **({"reason": decision["message"]} if decision.get("message") else {})}
        return {"decision": "ask"}
    if agent in ("grok", "kimi", "vibe", "commandcode", "droid", "auggie", "pi"):
        return None
    if agent == "cursor":
        # Cursor blocks on an answer outside its schema: no decision prints nothing, and Cursor goes on as usual.
        if name != "PermissionRequest" or behavior not in ("allow", "deny"):
            return None
        if behavior == "allow":
            return {"permission": "allow"}
        message = decision.get("message")
        return {"permission": "deny", **({"user_message": message, "agent_message": message} if message else {})}
    if agent == "copilot":
        return {"permissionDecision": behavior or "ask"} if name == "PermissionRequest" else {}
    if agent == "muse":
        return {"permissionDecision": behavior} if behavior else None if name == "PermissionRequest" else {}
    if agent == "antigravity":
        return {"decision": "ask"} if name == "PreToolUse" else {}
    if agent == "gemini":
        return {}
    return result if output else None


def main(*args):
    machine = next((a.split("=", 1)[1] for a in args if a.startswith("--machine=")), "")
    agent, port, name = ([a for a in args if not a.startswith("--")] + ["", "", ""])[:3]
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")
    agent = borrowed(agent)
    if not agent:
        return
    try:
        event = json.loads(raw) if raw.strip() else {}
    except ValueError:
        event = {}
    event = event if isinstance(event, dict) else {}
    if agent == "cursor" and name in CURSOR_ASKS:
        event, name = cursor_request(event, name), "PermissionRequest"
    if agent == "cline":
        event, name = cline_event(event, name)
    asking, unblocking = name == "reply", name == "unblock"
    event = normalize(event, "" if name in ("event", "reply", "unblock") else name)
    if agent == "antigravity" and event["hook_event_name"] == "PreToolUse" and event["tool_name"] in ANTIGRAVITY_ASKS:
        event["hook_event_name"] = "PermissionRequest"
    if machine.startswith("wsl:"):
        event["machine"] = machine[:60]
    for variable in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        if os.environ.get(variable) and agent in ("claude", "codex"):
            event["config_dir"] = os.environ[variable][:1024]
    event.setdefault("entrypoint", os.environ.get("CLAUDE_CODE_ENTRYPOINT", ""))
    approval = event["hook_event_name"] == "PermissionRequest" and agent in APPROVERS
    result = None
    wait = REPLY_WAIT if asking else 605 if event["tool_name"] in ASKS or approval and agent == "claude" else 48 if agent != "antigravity" else 55
    path = f"/p/agents/{agent}-{name}" if asking or unblocking else f"/p/agents/{agent}-approval" if approval else f"/p/agents/{agent}"
    body = json.dumps(event)
    if len(body) > MAX_EVENT:
        # The server refuses a larger request, and the whole edit would be lost with it.
        event["tool_input"] = {k: v[:20_000] if isinstance(v, str) else v for k, v in event["tool_input"].items() if not isinstance(v, (list, dict))}
        event["cut"] = True
        body = json.dumps(event)
    address = "127.0.0.1", int(port)
    # A plain socket, because http.client loads the whole email package: 40 ms of CPU at each tool call.
    head = f"POST {path} HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
    try:
        # Windows takes the whole timeout to say that a local port is closed, and the agent waits for this hook.
        with socket.create_connection(address, 0.3) as link:
            link.settimeout(wait if approval or asking else 2)
            link.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            link.sendall((head + body).encode("ascii"))
            answer = b""
            for part in iter(lambda: link.recv(65536), b""):
                answer += part
                top, end, content = answer.partition(b"\r\n\r\n")
                length = re.search(rb"(?i)\r\ncontent-length:\s*(\d+)", top)
                if end and length and len(content) >= int(length[1]):
                    break
        if (approval or asking or unblocking) and re.match(rb"HTTP/1\.\d 200 ", answer):
            result = json.loads(answer.partition(b"\r\n\r\n")[2])
    except (OSError, ValueError):
        pass
    output = reply(agent, "Reply" if asking else event["hook_event_name"], result)
    if output is not None:
        print(json.dumps(output))


if __name__ == "__main__":
    main(*sys.argv[1:])
