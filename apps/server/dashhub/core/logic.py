"""The conditions and the {templates} of buttons and automations."""
import contextvars
import operator
import re

# What {run.…} and {loop.…} read: a function for each, set for the task of the automation or of the Repeat that runs.
running = contextvars.ContextVar("running", default={})
# Whether the automation that runs must end: a Repeat until asks after each round.
stopping = contextvars.ContextVar("stopping", default=lambda: False)
MATH = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}
APP_SUFFIX = re.compile(r"\.(exe|app)$")

OPS = ["true", "false", "==", "!=", ">", "<", ">=", "<=", "contains"]


def resolve(state, path):
    parts = str(path).split(".")
    live = running.get().get(parts[0])
    node = {parts[0]: live()} if live else state
    for part in parts:
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node


def _number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def test(state, path, op, value=None):
    v = resolve(state, path)
    if isinstance(value, str) and "{" in value:
        value = render(value, state)
    if op == "true":
        return bool(v)
    if op == "false":
        return not v
    if op == "contains":
        return str(value).lower() in str(v if v is not None else "").lower()
    a, b = _number(v), _number(value)
    if op in ("==", "!="):
        texts = str(v).lower(), str(value).lower()
        if path == "system.focus":
            texts = tuple(APP_SUFFIX.sub("", text) for text in texts)
        same = a == b if a is not None and b is not None else texts[0] == texts[1]
        return same == (op == "==")
    if a is None or b is None:
        return False
    return {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}.get(op, False)


def test_all(state, conds, join="and"):
    """Each condition's link ("and" or "or", join when unset) ties it to the one before, and before or.
    A condition with its own conds is a group. An empty group is left out."""
    items = [c for c in conds or [] if isinstance(c, dict) and c.get("conds") != []]
    found, run = False, True
    for i, c in enumerate(items):
        if i and (c.get("link") or join) == "or":
            found, run = found or run, True
        run = run and (test_all(state, c["conds"], c.get("join")) if isinstance(c.get("conds"), list)
                       else test(state, c.get("path", ""), c.get("op", "true"), c.get("value")))
    return bool(items) and (found or run)


def complete(conds):
    """Whether each condition names what it reads. One left blank would never be true."""
    return all(complete(c["conds"]) if isinstance(c.get("conds"), list) else bool(c.get("path")) for c in conds if isinstance(c, dict))


def convert(value):
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d*\.\d+", text):
        return float(text)
    return value


def render(template, state):
    def sub(m):
        v = resolve(state, m.group(1))
        if m.group(2):
            a, b = _number(v), float(m.group(3))
            if a is None or (m.group(2) == "/" and not b):
                return ""
            v = round(MATH[m.group(2)](a, b), 4)
            v = int(v) if v.is_integer() else v
        return "" if v is None else str(v)
    return re.sub(r"\{([\w.|]+)(?:\s*([-+*/])\s*(\d+(?:\.\d+)?))?\}", sub, str(template))


def starts(auto):
    """Every trigger of an automation: its own, then the others that also start it."""
    also = auto.get("also")
    return [t for t in (auto.get("trigger"), *(also if isinstance(also, list) else ())) if isinstance(t, dict)]
