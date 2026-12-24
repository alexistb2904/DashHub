"""Whether an installed extension reads the state of the others.

One that might keeps every extension polling and every reading computed. Only code whose accesses can all be followed
answers no, the least doubt answers yes.
"""
import re

CODE = (".py", ".js", ".mjs")
COMMENT = re.compile(r"(?m)^\s*(?://|#(?!\w)).*$")
HOST = re.compile(r"(\.)?\bhost\b(?:\.(\w+))?")
HOST_OWN = {"clients", "data", "deck", "http", "kick", "notify", "publish", "run", "set_state", "set_var", "settings", "watched"}
HOST_KEY = re.compile(r"""\s*(?:\[\s*|\.get\(\s*)(f?)(["'])([^"']*)\2""")
TAKEN = re.compile(r"\b(?:super\(\)|Plugin)\.__init__\((?:self,\s*)?(?:(\w+)\s*,|\*)")
GETATTR = re.compile(r"""getattr\(\s*((?:\w+\.)*host)\s*,\s*["'](\w+)["']""")
API_NAMES = re.compile(r"\{([^{}]*)\}\s*=\s*window\.DashHub\b(?!\s*[.?\[])")
API_WHOLE = re.compile(r"""(?:\w\.|[=(,:?&|\[]\s*)DashHub\b(?!\.(?!state\b|live\b|widgetFor\b)\w)|\[\s*["']DashHub\b""")
PAGE_STATE = re.compile(r"(?<![\w$\-.])state\b(?!\s*:)|\.\.\.state\b")
PAGE_KEY = re.compile(r"""(?:\.value|\.peek\(\))(?:(?:\?\.|\.)(\w+)|(?:\?\.)?\[\s*(["'])(\w+)\2\s*\])""")
FILES = r"(?!(?:py|m?js|json|css|svg|png|jpe?g|webp|html|gz|zip|txt|md)\b)"


def code_of(folder):
    """The code at the top of the folder and in the folders it names. Tests and build scripts next to it do not run."""
    code = {f: f.read_text("utf-8") for f in folder.iterdir() if f.suffix in CODE and not f.name.startswith("test_")}
    text = "\n".join(code.values())
    for sub in folder.iterdir():
        if sub.is_dir() and re.search(rf"\b{re.escape(sub.name)}\b", text):
            code.update((f, f.read_text("utf-8")) for f in sub.rglob("*") if f.suffix in CODE)
    return {f: COMMENT.sub("", text) for f, text in code.items()}


def only_itself(pid, others, code):
    def foreign(key):
        return key != pid and not key.startswith(f"{pid}_") and any(key == o or key.startswith(f"{o}_") for o in others)

    ids = "|".join(map(re.escape, others)) or "(?!)"
    paths = re.compile(rf"""["'`{{](?:{ids})(?:_\w+)?\.{FILES}\w""")
    return bool(code) and not any("/api/events" in text or paths.search(text) or
                                  (_server_reads if file.suffix == ".py" else _page_reads)(pid, foreign, text) for file, text in code.items())


def _server_reads(pid, foreign, text):
    if "clients.add" in text:
        return True
    text = GETATTR.sub(r"\1.\2 ", text)
    taken = set(TAKEN.findall(text))
    if taken - {"host"}:
        return True
    for use in HOST.finditer(re.sub(r"__init__\((?:self,\s*)?host\b", "", text)):
        dotted, name = use.groups()
        if name == "state":
            key = HOST_KEY.match(use.string, use.end())
            if not key or foreign(name := key[3].replace("{self.id}", pid) if key[1] else key[3]) or "{" in name:
                return True
        elif (dotted or taken) and name not in HOST_OWN:
            return True
    return False


def _page_reads(pid, foreign, text):
    named = API_NAMES.findall(text)
    text = API_NAMES.sub("", text)
    if API_WHOLE.search(text) or any(re.search(r"\.\.\.|\bstate\s*:|\blive\b(?!\s*:\s*state\b)|\bwidgetFor\b", names) for names in named):
        return True
    if not any(re.search(r"\bstate\b", names) for names in named):
        return False
    keys = [PAGE_KEY.match(text, use.end()) for use in PAGE_STATE.finditer(text)]
    return any(not key or foreign(key[1] or key[3]) for key in keys)
