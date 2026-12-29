import argparse
import base64
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "server"))

from dashhub.core import i18n, paths
from dashhub.platform.xdg import clean_env

LOCALES = Path(__file__).parent / "locales"
BRIDGES = Path(__file__).parent / "bridges"
SCRIPT = "approval_hook.py"
AGENTS = ("claude", "codex", "copilot", "gemini", "cursor", "muse", "antigravity", "opencode", "amp", "hermes",
          "grok", "qwen", "workbuddy", "zcode", "kiro", "kimi", "vibe", "cline", "commandcode", "droid", "auggie", "pi")
LOCK = Lock()
CLAUDE_EVENTS = (
    "SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
    "PermissionRequest", "PermissionDenied", "Notification", "SubagentStart", "SubagentStop", "Stop", "StopFailure",
    "SessionEnd", "Elicitation", "ElicitationResult", "PreCompact", "PostCompact",
)
GEMINI_EVENTS = {"SessionStart": "SessionStart", "SessionEnd": "SessionEnd", "BeforeTool": "PreToolUse",
                 "AfterTool": "PostToolUse", "BeforeAgent": "UserPromptSubmit", "AfterAgent": "Stop",
                 "PreCompress": "PreCompact", "Notification": "Notification"}
CURSOR_EVENTS = {"sessionStart": "SessionStart", "sessionEnd": "SessionEnd", "beforeSubmitPrompt": "UserPromptSubmit",
                 "preToolUse": "PreToolUse", "postToolUse": "PostToolUse", "postToolUseFailure": "PostToolUseFailure",
                 "stop": "Stop"}
# Asked before every command Cursor runs, even the ones it would run by itself: the server answers at once unless
# "Answer Cursor's commands from the Hub" is on, and an empty answer lets Cursor go on as it would without the hook.
CURSOR_ASKS = ("beforeShellExecution", "beforeMCPExecution")
APPROVAL_WAIT = 60
REPLY_WAIT = 315
ANSWER_WAIT = 3610
# The hook before a tool holds an agent's question until it is answered on the Hub. Kimi and Command Code allow no more.
QUESTION_TIMEOUT = 600
HOLDING = {"codex", "copilot", "cursor", "muse", "antigravity", "grok", "kimi", "vibe", "commandcode", "droid", "auggie"}
# Codex waits for its hooks at each call, so this one only runs for its question tool.
CODEX_QUESTION = "^.*request_user_input.*$"
COPILOT_EVENTS = {"sessionStart": "SessionStart", "userPromptSubmitted": "UserPromptSubmit", "preToolUse": "PreToolUse",
                  "permissionRequest": "PermissionRequest", "postToolUse": "PostToolUse", "agentStop": "Stop",
                  "sessionEnd": "SessionEnd", "notification": "Notification"}
MUSE_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PermissionRequest", "PostToolUse", "Stop", "SessionEnd")
MATCHER = {"gemini", "muse"}
FLAT = {"cursor"}
FILES = {"copilot", "opencode", "amp", "hermes", "grok", "kiro", "cline", "pi"}
TOML = {"kimi", "vibe"}
KEY = "dashhub"
TOOL_EVENTS = ("SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Notification", "Stop")
LIKE_CLAUDE = {
    "qwen": (*TOOL_EVENTS, "PostToolUseFailure", "PermissionRequest", "SubagentStart", "SubagentStop", "PreCompact"),
    "workbuddy": (*TOOL_EVENTS, "PostToolUseFailure", "PermissionRequest", "StopFailure", "SubagentStart", "SubagentStop", "PreCompact"),
    "commandcode": ("SessionStart", "PreToolUse", "PostToolUse", "Stop"),
    "droid": (*TOOL_EVENTS, "SubagentStop", "PreCompact"),
    "auggie": ("SessionStart", "SessionEnd", "PreToolUse", "PostToolUse", "Notification", "Stop"),
}
AUGGIE_EVENTS = {"PromptSubmit": "UserPromptSubmit"}
ZCODE_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PermissionRequest", "PostToolUse", "PostToolUseFailure", "Stop")
GROK_EVENTS = (*TOOL_EVENTS, "PostToolUseFailure", "StopFailure", "SubagentStart", "SubagentStop", "PreCompact", "PostCompact")
KIRO_EVENTS = ("SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PermissionRequest", "PostToolUse", "Stop")
KIMI_EVENTS = (*TOOL_EVENTS, "PostToolUseFailure", "PermissionRequest", "PermissionResult", "StopFailure", "SubagentStart",
               "SubagentStop", "PreCompact", "PostCompact", "Interrupt")
VIBE_EVENTS = {"session_start": "SessionStart", "session_end": "SessionEnd", "pre_agent": "UserPromptSubmit", "pre_tool": "PreToolUse",
               "post_tool": "PostToolUse", "post_agent": "Stop", "notification": "Notification"}
CLINE_EVENTS = {"TaskStart": "SessionStart", "TaskResume": "SessionStart", "TaskCancel": "Interrupt", "TaskComplete": "Stop",
                "PreToolUse": "PreToolUse", "PostToolUse": "PostToolUse", "UserPromptSubmit": "UserPromptSubmit", "PreCompact": "PreCompact"}
APPROVAL_TIMEOUT = 610
BEGIN, END = "# >>> dashhub hooks (managed by DashHub, edits here are replaced)", "# <<< dashhub hooks"


def t(text, **values):
    return i18n.t(text, LOCALES, **values)


def config_path(agent):
    home = Path.home()
    grok = Path(os.environ.get("GROK_HOME") or home / ".grok")
    return {
        "claude": Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "settings.json",
        "codex": Path(os.environ.get("CODEX_HOME") or home / ".codex") / "hooks.json",
        "copilot": home / ".copilot" / "hooks" / "dashhub.json",
        "gemini": home / ".gemini" / "settings.json",
        "cursor": home / ".cursor" / "hooks.json",
        "muse": home / ".config" / "muse" / "settings.json",
        "antigravity": home / ".gemini" / "config" / "hooks.json",
        "opencode": home / ".config" / "opencode" / "plugins" / "dashhub.js",
        "amp": home / ".config" / "amp" / "plugins" / "dashhub.ts",
        "hermes": home / ".hermes" / "plugins" / "dashhub" / "__init__.py",
        "grok": grok / "hooks" / "dashhub.json",
        "qwen": home / ".qwen" / "settings.json",
        "workbuddy": home / ".codebuddy" / "settings.json",
        "zcode": home / ".zcode" / "cli" / "config.json",
        "kiro": home / ".kiro" / "hooks" / "dashhub.json",
        "kimi": Path(os.environ.get("KIMI_CODE_HOME") or home / ".kimi-code") / "config.toml",
        "vibe": Path(os.environ.get("VIBE_HOME") or home / ".vibe") / "hooks.toml",
        "cline": cline_folders()[0] / ("PreToolUse.ps1" if sys.platform == "win32" else "PreToolUse"),
        "commandcode": home / ".commandcode" / "settings.json",
        "droid": home / ".factory" / "settings.json",
        "auggie": home / ".augment" / "settings.json",
        "pi": home / ".pi" / "agent" / "extensions" / "dashhub.ts",
    }[agent]


def cline_folders():
    home = Path.home()
    folders = [home / "Documents" / "Cline" / "Hooks"]
    if (home / ".cline").is_dir():
        folders.append(home / ".cline" / "hooks")
    return folders


HOMES = {"copilot": ".copilot", "antigravity": ".gemini/antigravity", "opencode": ".config/opencode", "amp": ".config/amp",
         "hermes": ".hermes", "grok": ".grok", "kiro": ".kiro", "zcode": ".zcode", "cline": "Documents/Cline", "pi": ".pi"}


# Skill and MCP installers write these into every agent's folder, so they do not show the agent is on this PC.
SHARED = {"skills", "skill", "mcp-config.json", "mcp.json", "mcp_config.json"}


def used(folder):
    try:
        return any(entry.name not in SHARED for entry in folder.iterdir())
    except OSError:
        return False


def found(agent):
    if agent == "gemini":
        # ~/.gemini is also Antigravity's folder, so only the command or the CLI's own settings tell Gemini CLI is here.
        return bool(shutil.which("gemini", path=clean_env().get("PATH"))) or config_path("gemini").is_file()
    if agent == "cline" and used(Path.home() / ".cline"):
        return True
    return used(Path.home() / HOMES[agent] if agent in HOMES else config_path(agent).parent)


def light_python():
    if not getattr(sys, "frozen", False) or not sys.platform.startswith("linux"):
        return None
    found = shutil.which("python3")
    return os.path.abspath(found) if found else None


def staged(script):
    return paths.DATA / "hooks" / script


def stage_scripts():
    folder = paths.DATA / "hooks"
    folder.mkdir(parents=True, exist_ok=True)
    for script in (SCRIPT, "statusline.py"):
        source = Path(__file__).with_name(script).read_bytes()
        target = folder / script
        if not target.exists() or target.read_bytes() != source:
            write(target, source.decode("utf-8"))


def relay(port, agent):
    python = light_python()
    if python:
        return [python, "-I", staged(SCRIPT).as_posix(), agent, str(port)]
    if getattr(sys, "frozen", False):
        return [sys.executable, "--script", f"agents/{SCRIPT}", agent, str(port)]
    return [sys.executable, "-I", Path(__file__).with_name(SCRIPT).resolve().as_posix(), agent, str(port)]


def powershell(text):
    return "'" + text.replace("'", "''") + "'"


def command(shell, script, args):
    exe = Path(sys.executable)
    windows = sys.platform == "win32"
    python = light_python()
    if python:
        return f"{shlex.quote(python)} -I {shlex.quote(staged(script).as_posix())} {args}"
    if getattr(sys, "frozen", False):
        executable = (f'"{exe}"' if windows and shell == "cmd" else f"& {powershell(str(exe))}" if windows and shell == "ps"
                      else shlex.quote(exe.as_posix()))
        return f"{executable} --script agents/{script} {args}"
    file = Path(__file__).with_name(script).resolve().as_posix()
    if windows and shell == "cmd":
        return f'python -I "{file}" {args}'
    if windows and shell == "ps":
        return f"& {powershell(str(exe))} -I {powershell(file)} {args}"
    return f"{shlex.quote(exe.as_posix())} -I {shlex.quote(file)} {args}"


def holding(agent, event):
    return f"{event} --hold" if event == "PreToolUse" and agent in HOLDING else event


def runner(agent, port, make=None):
    build = make or (lambda shell, script, args: command(shell, script, args))
    return lambda shell, args: build(shell, SCRIPT, f"{agent} {port} {holding(agent, args)}".strip())


def desired_hooks(agent, port, make=None):
    run = runner(agent, port, make)
    if agent in LIKE_CLAUDE:
        unit = 1000 if agent == "auggie" else 1
        names = {event: next((k for k, v in AUGGIE_EVENTS.items() if v == event), event) if agent == "auggie" else event
                 for event in LIKE_CLAUDE[agent]}
        return {names[event]: {"type": "command", "command": run("cmd", event),
                               "timeout": (APPROVAL_TIMEOUT if event == "PermissionRequest" else QUESTION_TIMEOUT
                                           if event == "PreToolUse" and agent in HOLDING else 10) * unit}
                for event in LIKE_CLAUDE[agent]}
    if agent == "zcode":
        return {event: {"type": "command", "command": run("cmd", event),
                        "timeoutMs": (APPROVAL_TIMEOUT if event == "PermissionRequest" else 10) * 1000} for event in ZCODE_EVENTS}
    if agent == "claude":
        hooks = dict.fromkeys(CLAUDE_EVENTS, {"type": "command", "command": run("sh", ""), "async": True, "timeout": 5})
        # Stop gets a second, synchronous entry beside the async one: it waits for a reply typed on the Hub. With
        # "Reply to Claude Code" off the server answers at once, so turning the option on needs no new install.
        reply = {"type": "command", "command": run("sh", "reply"), "timeout": REPLY_WAIT}
        # The third one carries the answer to a question the app shows once the turn is over: it holds nothing up and wakes Claude.
        answer = {"type": "command", "command": run("sh", "answer"), "async": True, "asyncRewake": True, "timeout": ANSWER_WAIT}
        hooks = {**hooks, "PermissionRequest": {"type": "command", "command": run("sh", ""), "timeout": ANSWER_WAIT},
                 "Elicitation": {"type": "command", "command": run("sh", "--hold"), "timeout": QUESTION_TIMEOUT},
                 "Stop": [hooks["Stop"], reply, answer]}
        if UNBLOCK and not make:
            hooks["PreToolUse"] = [hooks["PreToolUse"], {"type": "command", "command": run("sh", "unblock"), "timeout": 10,
                                                          "onFailure": "continue"}]
        return hooks
    if agent == "codex":
        return {"PermissionRequest": {"type": "command", "command": run("cmd", ""), "timeout": 55},
                "PreToolUse": {"type": "command", "command": run("cmd", "PreToolUse"), "timeout": QUESTION_TIMEOUT}}
    if agent == "gemini":
        return {event: {"type": "command", "command": run("ps", name), "timeout": 5000} for event, name in GEMINI_EVENTS.items()}
    if agent == "muse":
        return {event: {"type": "command", "command": run("cmd", event),
                        "timeout": 55000 if event == "PermissionRequest" else QUESTION_TIMEOUT * 1000 if event == "PreToolUse" else 5000} for event in MUSE_EVENTS}
    if agent == "cursor":
        hooks = {event: {"command": run("cmd", name), **({"timeout": QUESTION_TIMEOUT} if name == "PreToolUse" else {})}
                 for event, name in CURSOR_EVENTS.items()}
        return {**hooks, **{event: {"command": run("cmd", event), "timeout": APPROVAL_WAIT} for event in CURSOR_ASKS}}
    return {}


def toml_text(value):
    return json.dumps(value, ensure_ascii=False)


def toml_block(agent, port):
    run = runner(agent, port)
    rows = [BEGIN]
    if agent == "kimi":
        for event in KIMI_EVENTS:
            rows += ["[[hooks]]", f"event = {toml_text(event)}", f"command = {toml_text(run('cmd', event))}",
                     f"timeout = {QUESTION_TIMEOUT if event == 'PreToolUse' else 10}", ""]
    else:
        for kind, event in VIBE_EVENTS.items():
            rows += ["[[hooks]]", f"name = {toml_text('dashhub-' + kind)}", f"type = {toml_text(kind)}",
                     f"command = {toml_text(run('cmd', event))}", f"timeout = {QUESTION_TIMEOUT if event == 'PreToolUse' else 10}.0", ""]
    return "\n".join(rows[:-1] + [END]) + "\n"


def toml_parts(path):
    try:
        text = path.read_text("utf-8")
    except FileNotFoundError:
        return "", None
    start = text.find(BEGIN)
    if start < 0:
        return text, None
    end = text.find(END, start)
    if end < 0:
        raise ValueError(t("agents.unexpected_hook_format_for_event", event=BEGIN))
    end += len(END)
    if text[end:end + 1] == "\n":
        end += 1
    return text[:start] + text[end:], text[start:end]


def change_toml(agent, port, remove, dry_run):
    path = config_path(agent)
    rest, _ = toml_parts(path)
    if dry_run:
        return
    if remove:
        if path.exists():
            write(path, rest.rstrip("\n") + "\n" if rest.strip() else "")
        return
    spacer = "" if not rest or rest.endswith("\n\n") else "\n" if rest.endswith("\n") else "\n\n"
    write(path, rest + spacer + toml_block(agent, port))


def entries(expected):
    return expected if isinstance(expected, list) else [expected]


def desired_key(port):
    handler = lambda name, wait=10: {"type": "command", "command": command("cmd", SCRIPT, f"antigravity {port} {holding('antigravity', name)}"), "timeout": wait}
    return {
        "PreToolUse": [{"matcher": "*", "hooks": [handler("PreToolUse", QUESTION_TIMEOUT)]}],
        "PostToolUse": [{"matcher": "*", "hooks": [handler("PostToolUse")]}],
        "PreInvocation": [handler("UserPromptSubmit")],
        "Stop": [handler("Stop")],
    }


def cline_script(port, event):
    if sys.platform == "win32":
        return f"[Console]::In.ReadToEnd() | {command('ps', SCRIPT, f'cline {port} {event}')}\n"
    return f"#!/bin/sh\nexec {command('sh', SCRIPT, f'cline {port} {event}')}\n"


def kiro_hooks(port):
    run = runner("kiro", port)
    tools = {"PreToolUse", "PostToolUse", "PermissionRequest"}
    return {"version": "v1", "hooks": [
        {"name": f"DashHub {event}", "description": "Sends this session to DashHub", "trigger": event,
         **({"matcher": "*"} if event in tools else {}), "action": {"type": "command", "command": run("cmd", event)},
         "timeout": APPROVAL_TIMEOUT if event == "PermissionRequest" else 10, "enabled": True}
        for event in KIRO_EVENTS]}


def desired_files(agent, port):
    path = config_path(agent)
    if agent == "grok":
        run = runner("grok", port)
        hooks = {event: [{"hooks": [{"type": "command", "command": run("cmd", event),
                                       "timeout": QUESTION_TIMEOUT if event == "PreToolUse" else 10}]}] for event in GROK_EVENTS}
        return {path: json.dumps({"hooks": hooks}, indent=2, ensure_ascii=False) + "\n"}
    if agent == "kiro":
        return {path: json.dumps(kiro_hooks(port), indent=2, ensure_ascii=False) + "\n"}
    if agent == "cline":
        suffix = ".ps1" if sys.platform == "win32" else ""
        return {folder / f"{event}{suffix}": cline_script(port, event) for folder in cline_folders() for event in CLINE_EVENTS}
    if agent == "copilot":
        def handler(event, name):
            entry = {"type": "command", "bash": command("sh", SCRIPT, f"copilot {port} {holding(agent, name)}")}
            if sys.platform == "win32":
                entry["powershell"] = command("ps", SCRIPT, f"copilot {port} {holding(agent, name)}")
            return {**entry, "timeoutSec": 55 if name == "PermissionRequest" else QUESTION_TIMEOUT if name == "PreToolUse" else 10}
        hooks = {event: [handler(event, name)] for event, name in COPILOT_EVENTS.items()}
        return {path: json.dumps({"version": 1, "hooks": hooks}, indent=2, ensure_ascii=False) + "\n"}
    source = {"opencode": "opencode.js", "amp": "amp.ts", "hermes": "hermes.py", "pi": "pi.ts"}[agent]
    files = {path: (BRIDGES / source).read_text("utf-8").replace("{RELAY}", json.dumps(relay(port, agent)))}
    if agent == "hermes":
        files[path.with_name("plugin.yaml")] = 'name: dashhub\nversion: "1.0"\ndescription: Sends Hermes sessions to DashHub\n'
    return files


def desired_statusline(port, original=None):
    """Our status line. The user's own one, if any, rides along base64-encoded so ours can run it and uninstall can put it back."""
    chained = f" {base64.urlsafe_b64encode(json.dumps(original).encode()).decode()}" if original else ""
    return {"type": "command", "command": command("sh", "statusline.py", f"{port}{chained}")}


def chained_statusline(line):
    value = line.get("command", "") if isinstance(line, dict) else ""
    words = str(value).split()
    at = next((i for i, w in enumerate(words) if "statusline.py" in w), len(words))
    try:
        original = json.loads(base64.urlsafe_b64decode(words[at + 2])) if len(words) > at + 2 else None
    except ValueError:
        return None
    return original if isinstance(original, dict) and original.get("command") else None


def owned_command(entry, script):
    value = entry.get("command", "") if isinstance(entry, dict) else ""
    value = value.replace("\\", "/") if isinstance(value, str) else ""
    return f"--script agents/{script} " in value or f"/plugins/agents/{script}" in value or f"/hooks/{script} " in value


def owned_hook(entry):
    value = entry.get("command", "") if isinstance(entry, dict) else ""
    return owned_command(entry, SCRIPT) or (
        isinstance(value, str) and value.startswith(("curl ", "curl.exe "))
        and "http://127.0.0.1:" in value and value.endswith("/p/agents/claude")
    )


def read_settings(path):
    try:
        source = path.read_text("utf-8-sig").strip()
    except FileNotFoundError:
        return {}
    settings = json.loads(source) if source else {}
    if not isinstance(settings, dict):
        raise ValueError(t("agents.the_settings_file_must_contain_a"))
    return settings


def groups_for(settings, event, flat=False):
    hooks = settings.get("hooks", {})
    groups = hooks.get(event, []) if isinstance(hooks, dict) else None
    if not isinstance(groups, list) or any(
        not isinstance(group, dict) or (not flat and (not isinstance(group.get("hooks"), list)
                                                      or any(not isinstance(h, dict) for h in group["hooks"])))
        for group in groups
    ):
        raise ValueError(t("agents.unexpected_hook_format_for_event", event=event))
    return groups


def statusline_state(settings):
    line = settings.get("statusLine")
    if not line:
        return "none"
    return "dashhub" if owned_command(line, "statusline.py") else "external"


def own_key(settings):
    group = settings.get(KEY)
    if group is not None and SCRIPT not in json.dumps(group):
        raise ValueError(t("agents.antigravity_already_has_a_hook_group", key=KEY))
    return group


def foreign(file, text):
    if text is not None and SCRIPT not in text:
        raise ValueError(t("agents.a_hook_of_yours_has_this_name", file=str(file)))


def hook_view(agent, settings):
    if agent != "zcode":
        return settings
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get("events", {}), dict):
        raise ValueError(t("agents.the_hooks_field_must_contain_a"))
    return {"hooks": hooks.get("events", {})}


def inspect(agent, port, path=None, make=None):
    path = path or config_path(agent)
    if agent in FILES:
        files = desired_files(agent, port)
        texts = {file: file.read_text("utf-8") if file.exists() else None for file in files}
        if agent == "cline":
            for file, text in texts.items():
                foreign(file, text)
        installed = any(text is not None for text in texts.values()) if agent == "cline" else texts[path] is not None
        current = all(text == files[file] for file, text in texts.items())
        return {"state": "installed" if current else "outdated" if installed else "absent", "statusline": "none"}
    if agent in TOML:
        _, block = toml_parts(path)
        state = "absent" if block is None else "installed" if block == toml_block(agent, port) else "outdated"
        return {"state": state, "statusline": "none"}
    settings = hook_view(agent, read_settings(path))
    if agent == "antigravity":
        group = own_key(settings)
        state = "absent" if group is None else "installed" if group == desired_key(port) else "outdated"
        return {"state": state, "statusline": "none"}
    installed, current = False, True
    for event, expected in desired_hooks(agent, port, make).items():
        if agent in FLAT:
            owned = [({}, hook) for hook in groups_for(settings, event, True) if owned_hook(hook)]
        else:
            owned = [(group, hook) for group in groups_for(settings, event)
                     for hook in group["hooks"] if owned_hook(hook)]
        installed |= bool(owned)
        current &= [hook for _, hook in owned] == entries(expected) and all(
            group.get("matcher", "") in ((CODEX_QUESTION,) if agent == "codex" and event == "PreToolUse" else ("", "*")) for group, _ in owned)
    line = statusline_state(settings) if agent == "claude" and not make else "none"
    if line == "dashhub":
        current &= settings["statusLine"] == desired_statusline(port, chained_statusline(settings["statusLine"]))
    return {"state": "installed" if current else "outdated" if installed else "absent", "statusline": line}


def hook_status(port):
    result = {}
    with LOCK:
        for agent in AGENTS:
            path = config_path(agent)
            try:
                status = inspect(agent, port)
            except (OSError, ValueError) as error:
                status = {"state": "error", "statusline": "none", "error": str(error)}
            result[agent] = {**status, "path": str(path), "found": status["state"] != "absent" or found(agent)}
    return result


def matcher_of(agent, event):
    return CODEX_QUESTION if agent == "codex" and event == "PreToolUse" else "*" if agent in MATCHER else ""


def update_hooks(settings, agent, desired, remove):
    existing = settings.get("hooks", {})
    if not isinstance(existing, dict):
        raise ValueError(t("agents.the_hooks_field_must_contain_a"))
    hooks = existing.copy()
    flat = agent in FLAT
    for event, expected in desired.items():
        groups = []
        for group in groups_for(settings, event, flat):
            if flat:
                if not owned_hook(group):
                    groups.append(group)
                continue
            foreign = [handler for handler in group["hooks"] if not owned_hook(handler)]
            if foreign:
                groups.append({**group, "hooks": foreign})
        if not remove:
            if flat:
                groups.extend(entries(expected))
            else:
                matcher = matcher_of(agent, event)
                groups.append({**({"matcher": matcher} if matcher else {}), "hooks": entries(expected)})
        if groups:
            hooks[event] = groups
        else:
            hooks.pop(event, None)
    if hooks:
        settings["hooks"] = hooks
    else:
        settings.pop("hooks", None)


def unchanged(path, text):
    return path.is_file() and path.read_bytes() == text.replace("\n", os.linesep).encode("utf-8")


def save(path, settings):
    text = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
    if unchanged(path, text):
        return
    if path.exists():
        shutil.copy2(path, path.with_name(f"{path.name}.avant-dashhub-{time.time_ns()}"))
    write(path, text)
    prune_backups(path)


def prune_backups(path):
    pattern = re.compile(re.escape(path.name) + r"\.avant-dashhub-([0-9]+)")
    with suppress(OSError):
        found = [(int(match[1]), file) for file in path.parent.iterdir() if (match := pattern.fullmatch(file.name))]
        # The oldest backup is the user's file before DashHub touched it.
        for _, file in sorted(found)[1:-RECENT_BACKUPS]:
            with suppress(OSError):
                file.unlink()


def write(path, text):
    if unchanged(path, text):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False, mode="w", encoding="utf-8")
    temporary = Path(file.name)
    try:
        with file:
            file.write(text)
        if path.exists():
            shutil.copymode(path, temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def change_files(agent, port, remove, dry_run):
    files = desired_files(agent, port)
    if agent == "cline":
        for file in files:
            foreign(file, file.read_text("utf-8") if file.exists() else None)
    for file, text in files.items():
        if dry_run:
            continue
        if not remove:
            write(file, text)
            if agent == "cline" and sys.platform != "win32":
                file.chmod(0o755)
        elif file.exists():
            file.unlink()
    folder = config_path(agent).parent
    if remove and not dry_run and agent == "hermes" and folder.exists() and not any(folder.iterdir()):
        folder.rmdir()


def refresh(port):
    stage_scripts()
    stale = [agent for agent, status in hook_status(port).items() if status["state"] == "outdated"]
    return change_hooks(stale, port) if stale else {}


def claude_homes():
    main = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    found = [main]
    try:
        extra = sorted(Path.home().glob(".claude-*"))
    except OSError:
        extra = []
    for folder in extra + [Path(p).expanduser() for p in EXTRA_HOMES.get("claude", ())]:
        try:
            account = folder.is_dir() and ((folder / ".credentials.json").is_file() or (folder / "projects").is_dir())
        except OSError:
            account = False
        if account and folder.resolve() not in {f.resolve() for f in found}:
            found.append(folder)
    return found


def codex_homes():
    main = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    found = [main]
    try:
        extra = sorted(Path.home().glob(".codex-*"))
    except OSError:
        extra = []
    for folder in extra + [Path(p).expanduser() for p in EXTRA_HOMES.get("codex", ())]:
        try:
            account = (folder / "auth.json").is_file()
        except OSError:
            account = False
        if account and folder.resolve() not in {f.resolve() for f in found}:
            found.append(folder)
    return found


EXTRA_HOMES = {}
UNBLOCK = False


def sync_unblock(port):
    """Claude Code reads its hooks again when its settings change, so the one that lets an allowed call through is only there
    while an Allow waits to be used: it would slow down every tool call. No backup is kept, or these would push out the useful ones."""
    with LOCK:
        for home in claude_homes():
            path = (home / "settings.json").resolve()
            try:
                settings = read_settings(path)
                if any(owned_hook(hook) for group in groups_for(settings, "PreToolUse") for hook in group["hooks"]):
                    update_hooks(settings, "claude", desired_hooks("claude", port), False)
                    write(path, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
            except (OSError, ValueError) as error:
                print(f"agents: unblock hook: {error!r}", flush=True)


RECENT_BACKUPS = 5


def change_settings(agent, port, path, *, make=None, remove=False, statusline=None, dry_run=False):
    settings = read_settings(path)
    before = json.loads(json.dumps(settings))
    if agent == "antigravity":
        own_key(settings)
        if remove:
            settings.pop(KEY, None)
        else:
            settings[KEY] = desired_key(port)
    elif agent == "zcode":
        view = hook_view(agent, settings)
        update_hooks(view, agent, desired_hooks(agent, port, make), remove)
        hooks = settings.get("hooks") if isinstance(settings.get("hooks"), dict) else {}
        events = view.get("hooks")
        hooks = {**hooks, **({"events": events} if events else {})}
        if not events:
            hooks.pop("events", None)
        if not remove:
            hooks["enabled"] = True
        if hooks:
            settings["hooks"] = hooks
        else:
            settings.pop("hooks", None)
    else:
        if agent == "muse" and not settings and not remove:
            settings["schema_version"] = 1
        update_hooks(settings, agent, desired_hooks(agent, port, make), remove)
        if agent == "cursor" and not remove:
            settings.setdefault("version", 1)
    if agent == "claude" and not make:
        line = statusline_state(settings)
        original = chained_statusline(settings["statusLine"]) if line == "dashhub" else None
        if line == "dashhub" and (remove or statusline is False):
            if original:
                settings["statusLine"] = original
            else:
                settings.pop("statusLine", None)
        elif not remove and line == "dashhub":
            settings["statusLine"] = desired_statusline(port, original)
        elif not remove and statusline and line in ("none", "external"):
            settings["statusLine"] = desired_statusline(port, settings["statusLine"] if line == "external" else None)
    if settings != before and not dry_run:
        save(path, settings)


def change_hooks(agents, port, *, remove=False, statusline=None, dry_run=False):
    errors = {}
    if not remove and not dry_run and light_python():
        stage_scripts()
    with LOCK:
        for agent in agents:
            try:
                if agent in FILES:
                    change_files(agent, port, remove, dry_run)
                    continue
                if agent in TOML:
                    change_toml(agent, port, remove, dry_run)
                    continue
                path = config_path(agent).resolve()
                change_settings(agent, port, path, remove=remove, statusline=statusline, dry_run=dry_run)
                if agent == "claude":
                    for home in claude_homes()[1:]:
                        try:
                            change_settings(agent, port, (home / "settings.json").resolve(), remove=remove, statusline=statusline,
                                            dry_run=dry_run)
                        except (OSError, ValueError) as error:
                            errors[agent] = f"{home}: {error}"
            except (OSError, ValueError, RuntimeError) as error:
                errors[agent] = str(error)
    return errors


WSL_AGENTS = {"claude": (".claude", "settings.json"), "codex": (".codex", "hooks.json")}
WSL_NAME = re.compile(r"[A-Za-z0-9._-]{1,60}")


def wsl_output(args, run=subprocess.run):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    done = run(["wsl.exe", *args], capture_output=True, timeout=15, creationflags=flags, stdin=subprocess.DEVNULL)
    raw = done.stdout or b""
    if done.returncode:
        return ""
    return raw.decode("utf-16-le", "replace") if b"\x00" in raw else raw.decode("utf-8", "replace")


def wsl_distros(run=subprocess.run):
    """The WSL distributions running now. A stopped one is left alone: reading its files would start it."""
    if sys.platform != "win32":
        return []
    try:
        text = wsl_output(["--list", "--running", "--quiet"], run)
    except (OSError, subprocess.SubprocessError):
        return []
    return [name for line in text.splitlines() if WSL_NAME.fullmatch(name := line.strip().strip("\ufeff"))]


def wsl_root(distro):
    return Path(f"\\\\wsl.localhost\\{distro}")


def wsl_homes(distro, root=None):
    root = root or wsl_root(distro)
    try:
        homes = [h for h in sorted((root / "home").iterdir()) if h.is_dir()] + [root / "root"]
    except OSError:
        return []
    return [h for h in homes if any((h / folder).is_dir() for folder, _ in WSL_AGENTS.values())]


def wsl_mount(root):
    try:
        text = (root / "etc" / "wsl.conf").read_text("utf-8", "replace")
    except OSError:
        return "/mnt/"
    section = ""
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("["):
            section = line.strip("[]").strip().lower()
        elif section == "automount" and line.replace(" ", "").startswith("root="):
            value = line.split("=", 1)[1].strip().strip("\"'")
            return value.rstrip("/") + "/" if value.startswith("/") else "/mnt/"
    return "/mnt/"


def linux_path(path, mount="/mnt/"):
    text = str(path).replace("\\", "/")
    if len(text) > 1 and text[1] == ":":
        return f"{mount}{text[0].lower()}{text[2:]}"
    return text


def wsl_make(distro, mount="/mnt/"):
    """Hooks inside WSL start this PC's DashHub through Windows interop, so they reach it on 127.0.0.1 whatever the network mode."""
    machine = shlex.quote(f"--machine=wsl:{distro}")

    def build(shell, script, args):
        if getattr(sys, "frozen", False):
            return f"{shlex.quote(linux_path(sys.executable, mount))} --script agents/{script} {args} {machine}"
        file = Path(__file__).with_name(script).resolve().as_posix()
        return f"{shlex.quote(linux_path(sys.executable, mount))} -I {shlex.quote(file)} {args} {machine}"
    return build


def wsl_status(port, run=subprocess.run):
    out = []
    for distro in wsl_distros(run):
        root = wsl_root(distro)
        make = wsl_make(distro, wsl_mount(root))
        for home in wsl_homes(distro, root):
            agents = {}
            for agent, (folder, name) in WSL_AGENTS.items():
                if not (home / folder).is_dir():
                    continue
                try:
                    agents[agent] = inspect(agent, port, home / folder / name, make)
                except (OSError, ValueError) as error:
                    agents[agent] = {"state": "error", "statusline": "none", "error": str(error)}
            out.append({"distro": distro, "home": "/" + home.relative_to(root).as_posix(), "agents": agents})
    return out


def wsl_change(distro, port, remove=False, run=subprocess.run):
    if distro not in wsl_distros(run):
        return {distro: t("agents.wsl_not_running", name=distro)}
    errors = {}
    root = wsl_root(distro)
    make = wsl_make(distro, wsl_mount(root))
    with LOCK:
        for home in wsl_homes(distro, root):
            for agent, (folder, name) in WSL_AGENTS.items():
                if not (home / folder).is_dir():
                    continue
                try:
                    change_settings(agent, port, home / folder / name, make=make, remove=remove)
                except (OSError, ValueError) as error:
                    errors[agent] = str(error)
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=(*AGENTS, "all"), default="all")
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--statusline", action="store_true", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    local = paths.raw_settings()
    i18n.set_language(local["language"])
    agents = AGENTS if args.agent == "all" else (args.agent,)
    errors = change_hooks(agents, local["port"], remove=args.remove, statusline=args.statusline, dry_run=args.dry_run)
    print(json.dumps({"hooks": hook_status(local["port"]), "errors": errors}, ensure_ascii=False, indent=2))
    sys.exit(bool(errors))
