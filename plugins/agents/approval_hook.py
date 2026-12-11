import http.client
import json
import os
import re
import sys

APPROVERS = {"claude", "codex", "copilot", "cursor", "muse", "opencode"}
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
    args = first(event.get("tool_input"), event.get("toolArgs"), call.get("args"))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {"command": args}
    if isinstance(args, dict):
        args = {ALIASES.get(key, key): value for key, value in args.items()}
    roots = first(event.get("workspace_roots"), event.get("workspacePaths"))
    cwd = first(event.get("cwd"), event.get("workdir"), roots[0] if isinstance(roots, list) else None, os.getcwd())
    event.update(
        hook_event_name=name or event.get("hook_event_name") or "",
        tool_name=first(event.get("tool_name"), event.get("toolName"), call.get("name")) or "",
        tool_input=args if isinstance(args, dict) else {},
        cwd=cwd,
        session_id=str(first(event.get("session_id"), event.get("sessionId"), event.get("conversation_id"),
                             event.get("conversationId"), os.environ.get("GEMINI_SESSION_ID"), cwd)),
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


def main(agent, port, name=""):
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")
    try:
        event = json.loads(raw) if raw.strip() else {}
    except ValueError:
        event = {}
    event = event if isinstance(event, dict) else {}
    if agent == "cursor" and name in CURSOR_ASKS:
        event, name = cursor_request(event, name), "PermissionRequest"
    asking = name == "reply"
    event = normalize(event, "" if name in ("event", "reply") else name)
    event.setdefault("entrypoint", os.environ.get("CLAUDE_CODE_ENTRYPOINT", ""))
    approval = event["hook_event_name"] == "PermissionRequest" and agent in APPROVERS
    result = None
    wait = REPLY_WAIT if asking else 605 if event["tool_name"] in ASKS else 48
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
