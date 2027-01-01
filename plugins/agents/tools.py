import json
import re
from pathlib import Path
from urllib.parse import urlparse

from dashhub.core import i18n

from . import commands, edits

LOCALES = Path(__file__).parent / "locales"
ALIASES = {
    "bash": "Bash", "shell": "Bash", "powershell": "Bash", "run_shell_command": "Bash", "exec_command": "Bash",
    "local_shell": "Bash", "local_shell_call": "Bash", "read_file": "Read", "view": "Read", "read": "Read", "view_image": "Read",
    "write_file": "Write", "write": "Write", "create": "Write", "edit": "Edit", "replace": "Edit", "apply_diff": "Edit",
    "str_replace_editor": "Edit", "str_replace_based_edit_tool": "Edit", "multiedit": "MultiEdit", "grep": "Grep",
    "rg": "Grep", "search_code": "Grep", "grep_search": "Grep", "search_file_content": "Grep", "glob": "Glob",
    "file_search": "Glob", "list": "Glob", "web_search": "WebSearch", "google_web_search": "WebSearch",
    "websearch": "WebSearch", "webfetch": "WebFetch", "web_fetch": "WebFetch", "write_todos": "TodoWrite",
    "todowrite": "TodoWrite", "update_plan": "TodoWrite", "task": "Task", "skill": "Skill", "use_mcp_tool": "MCP",
    "web__run": "WebSearch",
}
HIDDEN = {"write_stdin"}
CODE_CALL = re.compile(r"\btools\.(\w+)\s*\(")
CODE_ARG = re.compile(r"""\b(cmd|command|q|query|url|path)["']?\s*:\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`]*`)""")
CODE_STEP = re.compile(r"""\bstep["']?\s*:\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`[^`]*`)\s*,\s*["']?status["']?\s*:\s*["'](\w+)""")
WRAPPERS = re.compile(r"^(?:(?:/usr)?/bin/)?(?:ba|z)?sh\s+-l?c\s+|^(?:pwsh|powershell)(?:\.exe)?\s+(?:-NoProfile\s+)?-Command\s+", re.I)
ICONS = {"Bash": "terminal", "Read": "note", "Write": "note", "Edit": "type", "MultiEdit": "type", "Grep": "folder",
         "Glob": "folder", "WebSearch": "globe", "WebFetch": "globe", "TodoWrite": "check", "Task": "bot", "Agent": "bot",
         "Skill": "puzzle", "MCP": "plug"}


def t(key, **values):
    return i18n.t(key, LOCALES, **values)


def _args(raw):
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {"input": raw}
    return raw if isinstance(raw, dict) else {}


def _text(value, limit=160):
    if isinstance(value, list):
        value = " ".join(str(part) for part in value)
    return " ".join(str(value or "").split())[:limit]


def command(value):
    if isinstance(value, list) and len(value) >= 3 and str(value[1]).lstrip("-").lower() in ("lc", "c", "command"):
        value = value[2]
    return WRAPPERS.sub("", _text(value, 300)).strip("'\"")[:160]


def relative(file, cwd=""):
    file = str(file or "").replace("\\", "/")
    root = str(cwd or "").replace("\\", "/").rstrip("/")
    if root and file.lower().startswith(root.lower() + "/"):
        return file[len(root) + 1:]
    return file.rsplit("/", 1)[-1] if "/" in file else file


def _file(args):
    return next((args[k] for k in ("file_path", "filePath", "absolute_path", "path", "notebook_path") if isinstance(args.get(k), str)), "")


def shell_text(payload):
    raw = payload.get("arguments") or payload.get("input") or payload.get("action")
    if payload.get("name") == "exec" and isinstance(raw, str):
        return "\n".join(m.group(2)[1:-1].replace("\\n", "\n") for m in CODE_ARG.finditer(raw) if m.group(1) in ("cmd", "command"))
    return edits.command_of(_args(raw))


def _code(script):
    calls = list(CODE_CALL.finditer(script))
    for n, call in enumerate(calls):
        name = call.group(1)
        if name in HIDDEN or name == "update_plan":
            continue
        if name == "apply_patch":
            return name, script
        end = calls[n + 1].start() if n + 1 < len(calls) else len(script)
        found = CODE_ARG.search(script, call.end(), end)
        if not found:
            return name, {}
        value = found.group(2)
        try:
            value = json.loads(value) if value[0] == '"' else value[1:-1]
        except ValueError:
            value = value[1:-1]
        return name, {"query" if found.group(1) == "q" else found.group(1): value}
    return None if calls else ("exec", script)


def code_plan(script):
    """The plan inside a script of Codex, which is JavaScript and not JSON."""
    at = script.find("tools.update_plan")
    rows = CODE_STEP.findall(script, at) if at >= 0 else []
    return {"plan": [{"step": step[1:-1], "status": status} for step, status in rows]} if rows else None


def _sought(pattern):
    """A search is often a regular expression: its first choice says enough of what is looked for."""
    first = re.split(r"\\?\|", pattern)[0]
    plain = re.sub(r"\\[bBsSwWdD][*+?]?|\\(?=\W)|[\^$()]|\.[*+]\??", " ", first)
    return " ".join(plain.split()) if re.search(r"\w{2}", plain) else pattern


def _spoken(line):
    found = commands.say(line)
    if not found:
        return t("agents.tool_runs_a_command")
    _, key, value = found
    if key == "agents.tool_reads" and len(value) != 1:
        return t("agents.tool_reads_n_files", n=len(value))
    value = _text(value[0] if isinstance(value, list) else value, 80)
    if key == "agents.tool_searches":
        return t(key, pattern=_sought(value)) if value else t("agents.cmd_lists_files")
    return t(key, file=value, name=value, host=value)


def shell_call(tool, raw=None):
    args = _args(raw)
    if str(tool or "") != "shell" and ALIASES.get(str(tool or "").lower()) != "Bash":
        return None
    value = args.get("command") or args.get("cmd") or args.get("input") or ""
    if isinstance(value, list):
        value = value[2] if len(value) >= 3 and str(value[1]).lstrip("-").lower() in ("lc", "c", "command") else " ".join(map(str, value))
    return WRAPPERS.sub("", str(value))


ACTS = {"Read": "read", "Write": "write", "Edit": "write", "MultiEdit": "write", "Grep": "search", "Glob": "search", "WebSearch": "search",
        "WebFetch": "search", "Task": "agent", "Agent": "agent", "Workflow": "agent", "apply_patch": "write"}


def act(tool, raw=None):
    """What a call looks like from the outside: write, test, read, search, run, agent, or "" for anything else."""
    name = str(tool or "")
    line = shell_call(name, raw)
    if line is not None:
        found = commands.say(line)
        return found[0] if found else "run"
    if name == "exec" and isinstance(raw, str) and (inner := _code(raw)) and inner[0] != "exec":
        return act(*inner)
    return ACTS.get(ALIASES.get(name.lower(), name), "")


def describe(tool, raw=None, cwd="", spoken=True):
    """Return (title, sub, icon) for a tool call, or None when the call should stay hidden."""
    name = str(tool or "")
    if name in HIDDEN:
        return None
    if name == "exec" and isinstance(raw, str) and "tools." in raw:
        inner = _code(raw)
        if inner is None:
            return None
        if inner[0] != "exec":
            return describe(*inner, cwd, spoken)
    args = _args(raw)
    kind = ALIASES.get(name.lower(), name)
    if name.startswith("mcp__"):
        _, server, *rest = name.split("__")
        title = t("agents.tool_mcp", server=server.replace("_", " ").title(), tool=" ".join(rest).replace("_", " "))
        sub = next((_text(args[k]) for k in ("title", "path", "file_path") if args.get(k)), "")
        return title, sub, "plug"
    if kind == "Bash" or name == "shell":
        line = command(args.get("command") or args.get("cmd") or args.get("input") or "")
        described = _text(args.get("description"), 120)
        if not spoken and line:
            return line, described, "terminal"
        if described:
            return described, line, "terminal"
        return _spoken(shell_call("Bash", args)), line, "terminal"
    if name == "apply_patch" or (kind == "Edit" and isinstance(args.get("input"), str)):
        patch = edits.patch_text(args.get("input") or args.get("patch"))
        files = [c.file for c in edits.from_patch(patch)] if patch else []
        if len(files) == 1:
            return t("agents.tool_edits", file=relative(files[0], cwd)), "", "type"
        if files:
            return t("agents.tool_edits_n_files", n=len(files)), ", ".join(relative(f, cwd) for f in files[:4]), "type"
    file = _file(args)
    if kind in ("Read", "Write", "Edit") and file:
        key = {"Read": "agents.tool_reads", "Write": "agents.tool_writes", "Edit": "agents.tool_edits"}[kind]
        return t(key, file=relative(file, cwd)), "", ICONS[kind]
    if kind == "MultiEdit" and file:
        return t("agents.tool_file_n_edits", file=relative(file, cwd), n=len(args.get("edits") or [])), "", "type"
    if kind in ("Grep", "Glob"):
        pattern = _text(args.get("pattern") or args.get("query") or args.get("glob") or file, 120)
        return t("agents.tool_searches", pattern=pattern if kind == "Glob" else _sought(pattern)), relative(file, cwd) if file and file != pattern else "", "folder"
    if kind == "WebSearch":
        return _text(args.get("query"), 120) or t("agents.tool_searches_the_web"), "", "globe"
    if kind == "WebFetch":
        url = str(args.get("url") or "")
        return urlparse(url).hostname or url[:80] or name, url[:160], "globe"
    if kind == "TodoWrite":
        todos = [x for x in args.get("todos") or args.get("plan") or [] if isinstance(x, dict)]
        done = sum(x.get("status") == "completed" for x in todos)
        doing = next((x.get("activeForm") or x.get("content") or x.get("description") or x.get("step") for x in todos
                      if x.get("status") == "in_progress"), "")
        return t("agents.tool_todos", done=done, n=len(todos)), _text(doing, 120), "check"
    if kind in ("Task", "Agent"):
        who, what = _text(args.get("subagent_type") or args.get("agent_type"), 60), _text(args.get("description"), 120)
        return (f"{who}: {what}" if who and what else who or what or name), "", "bot"
    if kind == "Skill":
        return f"Skill: {_text(args.get('skill') or args.get('name') or args.get('command'), 80)}", "", "puzzle"
    hint = file or next((args[k] for k in ("command", "cmd", "url", "pattern", "query", "description", "prompt", "input")
                         if args.get(k)), "")
    return name, relative(file, cwd) if file else _text(hint), ICONS.get(kind, "")


def line(tool, raw=None, cwd="", spoken=True):
    found = describe(tool, raw, cwd, spoken)
    return found[0][:90] if found else ""
