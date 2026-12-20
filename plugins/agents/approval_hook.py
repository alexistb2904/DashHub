import http.client
import json
import os
import re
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
    tests = test_result(event, outputs)
    if tests:
        event["tests"] = tests
    if isinstance(response, dict) and isinstance(response.get("structuredPatch"), list):
        event["tool_response"] = {"structuredPatch": response["structuredPatch"], "filePath": response.get("filePath")}
    return event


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
        event.update(tool_name=str(inner.get("tool") or ""), tool_input=inner.get("parameters") if isinstance(inner.get("parameters"), dict) else {})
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
    asking = name == "reply"
    event = normalize(event, "" if name in ("event", "reply") else name)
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
    wait = REPLY_WAIT if asking else 605 if event["tool_name"] in ASKS else 48 if agent != "antigravity" else 55
    path = f"/p/agents/{agent}-reply" if asking else f"/p/agents/{agent}-approval" if approval else f"/p/agents/{agent}"
    connection = http.client.HTTPConnection("127.0.0.1", int(port), timeout=wait if approval or asking else 2)
    try:
        connection.request("POST", path, json.dumps(event), {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status == 200 and (approval or asking):
            result = json.load(response)
    except (OSError, ValueError, http.client.HTTPException):
        pass
    finally:
        connection.close()
    output = reply(agent, "Reply" if asking else event["hook_event_name"], result)
    if output is not None:
        print(json.dumps(output))


if __name__ == "__main__":
    main(*sys.argv[1:])
