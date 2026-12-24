import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from typing import NamedTuple

from .approval_hook import split

MAX_DIFF = 60_000
PATCH_FILE = re.compile(r"\*\*\* (Add|Update|Delete) File: (.+)")


MAX_FILE = 1_000_000
MAX_WATCHED = 20
NEW_FILE = 10
MAX_COMPARE = 4_000_000
MAX_COMMAND = 20_000
MAX_NAME = 300
SKIPPED = re.compile(r"(^|/)(node_modules|\.git|__pycache__|\.venv)/|(^|/)([^/]*[.-]lock(b|file|\.json|\.yaml)?|go\.sum|npm-shrinkwrap\.json)$"
                     r"|\.(min\.(js|css)|map)$", re.I)
SHELLS = {"bash", "shell", "powershell", "pwsh", "cmd", "exec", "exec_command", "local_shell", "terminal", "run_command",
          "run_shell_command", "run_terminal_cmd", "execute_command", "execute_bash", "launch-process", "local_shell_call"}
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*(?:\"|\Z)")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")
SPACES = re.compile(r"[\s'\"`;|&<>()=,]+")
BLOCK_START, BLOCK_MIDDLE, BLOCK_END = re.compile(r"[<-]{5,} ?SEARCH"), re.compile(r"={5,}\s*$"), re.compile(r"[>+]{5,} ?REPLACE")
# These bring back or rearrange lines that were already written, so none of them is new work.
# A new branch without a start point, a list and an unstaged file leave every line where it was.
GIT_STAYS = (r"(?!(?:stash\s+(?:list|show)|worktree\s+list|reset\s+--soft)\b|restore\s+--staged\s+[^\s-]"
             r"|(?:checkout\s+-b|switch\s+(?:-c|--create))\s+[^\s;&|]+(?:[ \t]+\d?>\S+)*[ \t]*(?:[\n;&|]|\Z))")
GIT_MOVES = re.compile(r"\bgit\b(?>\s+-[cC]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*+\s+" + GIT_STAYS +
                       r"(?:checkout|switch|merge|pull|rebase|reset|stash|restore|cherry-pick|revert|clone|am|worktree)\b(?!-)[^\n;&|]*"
                       r"|\bgh\s+(?:pr\s+(?:checkout|merge)|repo\s+(?:sync|clone))\b[^\n;&|]*")
WRAPPER = re.compile(r"\b(?:sh|bash|zsh|pwsh|powershell|cmd)(?:\.exe)?(?:\s+[\w/-]+){0,6}?\s+(?:-l?c|-command|//?c)\s*\Z", re.I)
WRITES = re.compile(r"(?:(?<![0-9&=<>-])>{1,2}|&>{1,2})(?![>&=]|\s*(?:/dev/|\$null\b|nul\b))\s*[^\s|;&)]"
                    r"|\btee\b|\bgit\s+apply\b|(?:^|[\s;&|])patch\s+-"
                    r"|\b(?:Set|Add)-Content\b|\bOut-File\b|\bNew-Item\b(?:(?!\bNew-Item\b)[^\n|;])*-Value\b", re.I)
WRITES_IN_CODE = re.compile(r"write_text|write_bytes|writeFile|appendFile|WriteAll(?:Text|Lines)|\bopen\((?:(?!\bopen\()[^)\n])*,\s*(?:mode\s*=\s*)?['\"][wax]")
PARTS = re.compile(r"[\n;&|]+")
IN_PLACE = re.compile(r"\b(?:sed|perl)\b(?:(?!\b(?:sed|perl)\b).)*\s-[a-z]*i|(?<!\S)--(?:write|fix)(?![\w-])"
                      r"|\b(?:ruff|cargo|dotnet|deno|go)\s+(?:format|fmt)\b|\bgofmt\s+-\w*w|(?:^|\s(?:-m|run|uvx))\s*black\s", re.I)
DRY_RUN = re.compile(r"(?<!\S)--(?:check|diff|dry-run|verify-no-changes)(?![\w-])")
MANY = re.compile(r"[*?]|\$[\w{(]")
FILE_COMMANDS = re.compile(r"(?:^|[\s;&|(])(?:rm|cp|Remove-Item|Copy-Item)\s", re.I)
PATHS = re.compile(r"(?:[A-Za-z]:)?[\w.~/\\@+-]*[\w-]\.\w{1,10}\b")
FILE_KEYS = ("file_path", "filePath", "absolute_path", "path", "notebook_path", "target_file", "filename", "file")
OLD_KEYS = ("old_string", "oldString", "old_str", "oldStr", "old_text", "oldText")
NEW_KEYS = ("new_string", "newString", "new_str", "newStr", "new_text", "newText")
CONTENT_KEYS = ("content", "file_text", "contents", "text", "file_content")
PATCH_KEYS = ("patch", "input", "patchText", "patch_text")


class Change(NamedTuple):
    """One file changed by a tool. added is None when nothing says how many lines."""
    file: str
    lines: list
    added: int | None
    removed: int | None


def change(file, lines):
    return Change(file, lines, *summary(lines)[:2])


def _text(args, *keys):
    return next((args[key] for key in keys if isinstance(args.get(key), str)), None)


def compare(file, old, new):
    old, new = split(old), split(new)
    head = 0
    while head < min(len(old), len(new)) and old[head] == new[head]:
        head += 1
    tail = 0
    while tail < min(len(old), len(new)) - head and old[-1 - tail] == new[-1 - tail]:
        tail += 1
    if (len(old) - head - tail) * (len(new) - head - tail) > MAX_COMPARE:
        # shortcut: a line that only moved counts as unchanged here, use a real diff if files this large become common.
        gone, come = Counter(old[head:len(old) - tail]), Counter(new[head:len(new) - tail])
        minus, plus = gone - come, come - gone
        return Change(file, ["-" + line for line in minus] + ["+" + line for line in plus], plus.total(), minus.total())
    import difflib

    return change(file, list(difflib.unified_diff(old, new, lineterm="", n=2))[2:])


def is_shell(tool, args):
    return str(tool or "").lower() in SHELLS or isinstance(args, dict) and "command" in args and not _text(args, *FILE_KEYS)


def command_of(args):
    value = next((args[k] for k in ("command", "cmd", "commandLine", "input") if args.get(k)), "") if isinstance(args, dict) else args
    return "\n".join(map(str, value)) if isinstance(value, list) else str(value or "")


def digest(tool, args):
    return hashlib.sha256(json.dumps([str(tool), args], sort_keys=True, default=str).encode("utf-8", "replace")).hexdigest()[:24]


def _bare(command):
    """A command without its quoted texts and the bodies of its here-documents, in one pass whatever the text holds."""
    lines = command.split("\n")
    last = {line.strip(): i for i, line in enumerate(lines)}
    kept, closing = [], None
    for i, line in enumerate(lines):
        if closing is None:
            kept.append(line)
            closing = next((tag for _, tag in HEREDOC.findall(line[:MAX_COMMAND]) if last.get(tag, -1) > i), None)
        elif line.strip() == closing:
            closing = None
    text = "\n".join(kept)[:MAX_COMMAND]

    def quoted(match):
        # The quoted argument of bash -c or powershell -Command is itself the command.
        inside = WRAPPER.search(text, max(0, match.start() - 200), match.start())
        return " " + QUOTED.sub(" q ", match[0][1:-1].replace('\\"', '"')) + " " if inside else " q "

    return QUOTED.sub(quoted, text)


def _in_place(bare):
    return [part for part in PARTS.split(bare) if IN_PLACE.search(part) and not DRY_RUN.search(part)]


def may_write(command):
    bare = _bare(command)
    return bool(WRITES.search(GIT_MOVES.sub(" ", bare)) or _in_place(bare) or WRITES_IN_CODE.search(command[:MAX_COMMAND]))


def writes_more(command):
    """Whether it rewrites files it does not name, next to the ones it does."""
    return any(MANY.search(part) for part in _in_place(_bare(command)))


def moves(command):
    return bool(GIT_MOVES.search(_bare(command)))


def targets(tool, args, cwd):
    if not isinstance(args, dict):
        return []
    if is_shell(tool, args):
        command = command_of(args)
        words = SPACES.split(command[:MAX_COMMAND]) if may_write(command) or FILE_COMMANDS.search(_bare(command)) else []
        names = [name for word in words if len(word) <= MAX_NAME for name in PATHS.findall(word)]
    elif patch := patch_text(_text(args, *PATCH_KEYS)):
        names = [c.file for c in from_patch(patch)]
    elif _text(args, *NEW_KEYS, *CONTENT_KEYS, "diff", "new_source") is not None or isinstance(args.get("edits"), list) or "delete" in str(tool).lower():
        names = [_text(args, *FILE_KEYS)]
    else:
        names = []
    base = cwd if isinstance(cwd, str) else ""
    paths = dict.fromkeys(os.path.normpath(os.path.join(base, os.path.expanduser(name))) for name in names if name)
    return [p for p in paths if os.path.isabs(p) and not p.startswith(("\\", "//")) and not skipped(p)][:MAX_WATCHED]


def skipped(file):
    return bool(SKIPPED.search(str(file).replace("\\", "/")))


def names_skipped(args):
    return isinstance(args, dict) and skipped(_text(args, *FILE_KEYS) or "")


def snapshot(paths):
    """The text of each file, None for one that does not exist. A binary or very large file is left out."""
    found = {}
    for path in paths:
        try:
            if os.path.getsize(path) > MAX_FILE or not os.path.isfile(path):
                continue
            with open(path, "rb") as file:
                raw = file.read(MAX_FILE + 1)
        except FileNotFoundError:
            found[path] = None
            continue
        except (OSError, ValueError):
            continue
        if b"\0" not in raw[:8000]:
            found[path] = raw.decode("utf-8", "replace")
    return found


def born(path):
    """When a file was created, 0 when the system does not say."""
    try:
        found = os.stat(path)
    except (OSError, ValueError):
        return 0
    return getattr(found, "st_birthtime", found.st_ctime if sys.platform == "win32" else 0)


def written_over(paths):
    return any(time.time() - born(path) > NEW_FILE for path in paths)


def since(before):
    after = snapshot(before)
    return [compare(path, old or "", after[path] or "") if path in after else Change(path, [], None, None)
            for path, old in before.items() if path not in after or after[path] != old]


def _blocks(text):
    found, sides, side = [], None, 0
    for line in text.replace("\r\n", "\n").split("\n"):
        if BLOCK_START.match(line):
            sides, side = ([], []), 0
        elif sides and side == 0 and BLOCK_MIDDLE.match(line):
            side = 1
        elif sides and side and BLOCK_END.match(line):
            found.append(tuple("".join(part) for part in sides))
            sides = None
        elif sides:
            sides[side].append(line + "\n")
    return found


def reported(response):
    """The changes the relay read in a tool's own answer, or None when it said nothing."""
    if not isinstance(response, dict) or not isinstance(response.get("changes"), list):
        return None
    found = [Change(str(c.get("file") or ""), [line for line in c.get("lines") or [] if isinstance(line, str)], c["added"], c["removed"])
             for c in response["changes"][:500] if isinstance(c, dict) and type(c.get("added")) is int and type(c.get("removed")) is int]
    unknown = response.get("unknown")
    return found + [Change("", [], None, None)] * min(200, unknown if type(unknown) is int else 0)


def from_tool(tool_input, tool=""):
    """What a call asked for. Used when neither the tool nor the file itself says what changed."""
    args = tool_input if isinstance(tool_input, dict) else {}
    patch = patch_text(_text(args, *PATCH_KEYS))
    if patch:
        return from_patch(patch)
    file = _text(args, *FILE_KEYS)
    if not file:
        return []
    pairs = [(_text(e, *OLD_KEYS) or "", _text(e, *NEW_KEYS) or "") for e in args.get("edits") or [] if isinstance(e, dict)]
    old, new = _text(args, *OLD_KEYS), _text(args, *NEW_KEYS)
    if old is not None or new is not None:
        pairs.append((old or "", new or ""))
    pairs += _blocks(_text(args, "diff") or "")
    content = _text(args, *CONTENT_KEYS)
    if not pairs and content is not None:
        lines = ["+" + line for line in split(content)]
        created = "create" in str(tool).lower() or args.get("command") == "create"
        return [change(file, lines) if created else Change(file, lines, None, None)]
    if not pairs:
        return []
    # A piece taken out of a line leaves the rest of that line.
    parts = [compare(file, a, b or ("\n" if a and not a.endswith("\n") else "")) for a, b in pairs]
    lines = [line for part in parts for line in part.lines]
    several = [args, *(e for e in args.get("edits") or [] if isinstance(e, dict))]
    repeated = any(e.get(k) not in (None, False, 1) for e in several for k in ("replace_all", "replaceAll", "allow_multiple", "expected_replacements"))
    return [Change(file, lines, None, None) if repeated else
            Change(file, lines, sum(p.added for p in parts), sum(p.removed for p in parts))]


def from_codex(changes):
    found = []
    for file, item in changes.items() if isinstance(changes, dict) else ():
        kind = item.get("type") if isinstance(item, dict) else None
        if kind not in ("add", "delete", "update"):
            continue
        if isinstance(item.get("content"), str):
            lines = [("-" if kind == "delete" else "+") + line for line in split(item["content"])]
        else:
            lines = split(item.get("unified_diff") if isinstance(item.get("unified_diff"), str) else "")
            lines = lines[next((i for i, line in enumerate(lines) if line.startswith("@@")), len(lines)):]
        found.append(change(str(file), lines))
    return found


def patch_text(value):
    if not isinstance(value, str) or "*** Begin Patch" not in value:
        return None
    start = value.index("*** Begin Patch")
    end = value.find("*** End Patch", start)
    end = len(value) if end < 0 else end + len("*** End Patch")
    if "\n" in value[start:start + 40]:
        return value[start:end]
    quote = value.rfind('"', 0, start)
    try:
        return json.loads(value[quote:end] + '"')
    except ValueError:
        return value[start:end].replace("\\n", "\n")


def from_patch(text):
    files = []
    for line in split(text):
        match = PATCH_FILE.match(line)
        if match:
            files.append((match.group(2).strip(), []))
        elif files and not line.startswith("*** "):
            files[-1][1].append(line)
    return [change(file, lines) if lines else Change(file, [], None, None) for file, lines in files]


def summary(lines):
    added = sum(line.startswith("+") for line in lines)
    removed = sum(line.startswith("-") for line in lines)
    text = "\n".join(lines)
    return added, removed, text[:MAX_DIFF], len(text) > MAX_DIFF
