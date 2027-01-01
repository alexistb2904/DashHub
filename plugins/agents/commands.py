import re
from functools import lru_cache
from urllib.parse import urlparse

HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?(?:^[ \t]*\2[ \t]*$|\Z)", re.S | re.M)
SPLIT = re.compile(r"""((?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^"'\\;&|\n]|(?<=[<>])&|&(?=>))+)|(&&|\|\||[;&|\n]|["'\\])""")
WORD = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|[^\s"'])+""")
ASSIGN = re.compile(r"^(?:\$env:)?\$?\w+\+?=")
WRITTEN = re.compile(r"(?<![\d&=<>-])>{1,2}\s*(\"[^\"]+\"|'[^']+'|[^\s&|;<>]+)")
REDIRECT = re.compile(r"(?<![\w$])(?:\d|&)?>{1,2}\s*(?:&\d|\S+)|<\s*\S+")
TEST = re.compile(r"\b(?:pytest|vitest|jest|mocha|unittest|phpunit|rspec|playwright test|node --test|(?:npm|pnpm|yarn|bun)(?: run| -\S+ \S+)* test|"
                  r"(?:cargo|go|dotnet|mvn|deno|swift|\S*gradlew?) test)\b|(?:^|[\s/\\])(?:run_)?tests?(?:_[\w-]+)?\.(?:py|m?js|sh|ps1|ts)\b", re.I)
CHECK = {"eslint", "prettier", "ruff", "tsc", "mypy", "black", "biome", "pyright", "shellcheck", "stylelint", "clippy"}
BUILD = {"make", "cmake", "ninja", "msbuild", "gradle", "gradlew", "mvn", "vite", "webpack", "xcodebuild"}
READ = {"cat", "type", "gc", "get-content", "head", "tail", "sed", "less", "more", "nl", "bat", "wc", "awk", "jq", "strings", "file"}
SCRIPTED = {"sed", "awk", "jq"}
SEARCH = {"grep", "rg", "egrep", "fgrep", "findstr", "select-string", "sls", "ag"}
LISTING = {"ls", "dir", "tree", "find", "fd", "get-childitem", "gci", "du", "stat", "test-path"}
DELETE = {"rm", "del", "rmdir", "remove-item"}
ARRANGE = {"mkdir", "mv", "cp", "touch", "ln", "chmod", "copy-item", "move-item", "new-item", "tar", "unzip", "zip", "robocopy", "rsync"}
RUNTIMES = {"python", "python3", "py", "node", "deno", "bun", "ruby", "perl", "bash", "sh", "zsh", "pwsh", "powershell", "php", "tsx"}
PACKAGES = {"npm", "pnpm", "yarn", "bun", "pip", "pip3", "uv", "cargo", "brew", "apt", "apt-get", "winget", "choco", "gem", "composer", "poetry", "dotnet", "go", "docker"}
QUIET = {"cd", "pushd", "popd", "set-location", "echo", "printf", "write-output", "write-host", "export", "set", "true", "false", "exit", "date", "pwd", "read", "fi",
         "for", "case", "esac", "in", "break", "continue", "return", "local", "function", "test", "done", "source", ".", "unset", "trap", "{", "}", "(", ")", "[", "[[", "sort", "uniq", "cut", "tr", "tee", "select-object", "foreach-object"}
WAIT = {"sleep", "start-sleep", "wait"}
SHELLS = {"bash", "sh", "zsh", "fish", "pwsh", "powershell", "iex", "invoke-expression", "eval"}
PREFIX = {"sudo", "time", "nohup", "env", "npx", "bunx", "uvx", "exec", "command", "&", "$", "!", "if", "then", "do", "else", "while"}
DELETES = 10, "write", "agents.cmd_deletes", ""
NUMBER = re.compile(r"^[-+]?[\d,.:]+p?$")
# Past this, reading a command costs more than its sentence is worth.
LONGEST = 4000


def _plain(word):
    return word.strip("\"'")


def _parts(command):
    command = command.replace("\\\n", " ").replace("`\n", " ").replace("$(", " ; ")
    piped = False
    for text, mark in SPLIT.findall(command):
        if text.strip():
            yield re.sub(r"^[({]\s*(?=\w)", "", text.strip()), piped
        if mark:
            piped = mark == "|"


def _words(part):
    inline = "<<" in part
    words = [_plain(word) for word in WORD.findall(REDIRECT.sub(" ", part.replace("<<", " ")))]
    while words and (words[0].lower() in PREFIX or ASSIGN.match(words[0]) or (len(words) > 1 and words[0] == "timeout")):
        first = words.pop(0)
        while words and ((first == "timeout" and NUMBER.match(words[0])) or (first in ("npx", "env") and words[0].startswith("-"))):
            words.pop(0)
    return [word.rstrip(")") for word in words], inline


def _name(path):
    return re.split(r"[\\/]", path.rstrip("\\/"))[-1]


def _runtime(rest, inline):
    for i, word in enumerate(rest):
        if i and rest[i - 1] in ("-X", "-W", "-r", "--import", "-ExecutionPolicy"):
            continue
        if word == "-m" and i + 1 < len(rest):
            return 6, "run", "agents.cmd_runs", rest[i + 1].split(".")[0]
        if word in ("-c", "-e", "-", "-lc", "-Command", "--eval"):
            break
        if not word.startswith("-"):
            return 6, "run", "agents.cmd_runs", _name(word)
    return (6, "run", "agents.cmd_small_script", "") if inline or rest else None


def _packages(name, rest):
    verbs = [word for word in rest if not word.startswith("-")]
    verb, after = (verbs[0], verbs[1:]) if verbs else ("", [])
    if verb in ("install", "add", "i", "ci", "sync", "restore") or (verb == "pip" and "install" in after):
        return 8, "run", "agents.cmd_installs", ""
    if "build" in verbs:
        return 8, "run", "agents.cmd_builds", ""
    if verb in ("run", "exec", "dlx") and after:
        return _program(after[0].lower(), after, False) if verb != "run" or name == "uv" else (6, "run", "agents.cmd_runs", after[0])
    return 6, "run", "agents.cmd_runs", f"{name} {verb}".strip()


def _program(name, words, inline):
    rest = words[1:]
    plain = [word for word in rest if not word.startswith("-")]
    if name in WAIT:
        return 1, "wait", "agents.cmd_waits", ""
    if name in RUNTIMES and not (name in PACKAGES and rest[:1] and rest[0] in ("run", "install", "add", "i", "test", "build")):
        return _runtime(rest, inline)
    if name == "git" and plain:
        verb = next((word for word in plain if word.isalpha()), "")
        if verb == "grep":
            return 4, "search", "agents.tool_searches", next(iter(plain[plain.index("grep") + 1:]), "")
        if verb == "clean":
            return DELETES
        flags = {word for word in rest if word.startswith("-")}
        if flags & {"-D", "-d", "--delete", "--hard", "-f", "--force"} and verb in ("branch", "reset", "checkout", "switch", "tag"):
            return 9, "run", "agents.cmd_git", ""
        if verb in ("diff", "status", "log", "show", "blame", "branch"):
            return 5, "read", "agents.cmd_looks_at_changes", ""
        return (9, "run", "agents.cmd_commits", "") if verb == "commit" else (9, "run", "agents.cmd_pushes", "") if verb == "push" else (5, "run", "agents.cmd_git", "")
    if name in CHECK:
        return 8, "test", "agents.cmd_checks_code", ""
    if name in BUILD:
        return 8, "run", "agents.cmd_builds", ""
    if name in PACKAGES:
        return _packages(name, rest)
    if name in SEARCH:
        return 4, "search", "agents.tool_searches", next(iter(plain), "")
    if name in LISTING and ("-delete" in rest or DELETE & set(rest)) or name == "xargs" and DELETE & set(rest) or name in DELETE:
        return DELETES
    if name in LISTING:
        at = next((i for i, word in enumerate(rest) if word in ("-name", "-iname", "-Filter")), None)
        return (4, "search", "agents.tool_searches", rest[at + 1]) if at is not None and at + 1 < len(rest) else (2, "search", "agents.cmd_lists_files", "")
    if name == "sed" and any(re.match(r"-\w*i", word) for word in rest):
        return 7, "write", "agents.tool_edits", _name(plain[-1]) if plain else ""
    if name in READ:
        files = [_name(word) for word in (plain[1:] if name in SCRIPTED else plain) if not NUMBER.match(word)]
        return (3, "read", "agents.tool_reads", files) if files and not files[0].startswith("$") else None
    if name in ARRANGE:
        return 4, "write", "agents.cmd_arranges", ""
    if name in ("curl", "wget", "invoke-webrequest", "invoke-restmethod", "iwr", "irm"):
        if any(re.match(r"-\w*X|--request|-Method|-d|--data|-F$|--form|-T$|--upload", word, re.I if name[0] == "i" else 0) for word in rest):
            return 6, "run", "agents.cmd_runs", name
        try:
            host = next((urlparse(word).hostname for word in rest if "://" in word), None)
        except ValueError:
            host = None
        return (5, "search", "agents.cmd_opens", host) if host else (5, "run", "agents.cmd_runs", name)
    if re.fullmatch(r"[\w.+-]+", name):
        return 6, "run", "agents.cmd_runs", name
    return None


@lru_cache(256)
def say(command):
    """Returns (act, text key, value). The value of a reading is the list of its files."""
    command, best, files = HEREDOC.sub(lambda m: f"<<{m[3]}\n", command[:20000]), None, []
    if len(command) > LONGEST:
        return None
    for part, piped in _parts(command):
        words, inline = _words(part)
        if not words:
            continue
        name = re.sub(r"\.(exe|cmd|bat|ps1)$", "", _name(words[0]).lower())
        if piped:
            if name in SHELLS or name in RUNTIMES and (len(words) == 1 or words[1] == "-"):
                return None
            if name in DELETE or name == "xargs" and DELETE & set(words):
                best = DELETES
            continue
        written = WRITTEN.search(part) if inline else None
        if written and written[1] != "/dev/null":
            found = 5, "write", "agents.tool_writes", _name(_plain(written[1]))
            best = found if not best or found[0] > best[0] else best
            continue
        if name in QUIET or words[0].startswith(("$", "#", "-")):
            continue
        found = (8, "test", "agents.cmd_tests", "") if TEST.search(" ".join(words[:12])) and name not in SEARCH | READ | LISTING | DELETE | ARRANGE | {"git", "xargs"} \
            else _program(name, words, inline)
        if not found:
            continue
        if found[1] == "read" and isinstance(found[3], list):
            files += [file for file in found[3] if file not in files]
        if not best or found[0] > best[0]:
            best = found
    if not best:
        return None
    _, act, key, value = best
    return act, key, files if isinstance(value, list) else value
