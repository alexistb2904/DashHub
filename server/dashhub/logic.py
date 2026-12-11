import re

OPS = ["true", "false", "==", "!=", ">", "<", ">=", "<=", "contains"]


def resolve(state, path):
    node = state
    for part in str(path).split("."):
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
    if op == "true":
        return bool(v)
    if op == "false":
        return not v
    if op == "contains":
        return str(value).lower() in str(v if v is not None else "").lower()
    a, b = _number(v), _number(value)
    if op in ("==", "!="):
        same = a == b if a is not None and b is not None else str(v).lower() == str(value).lower()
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
        return "" if v is None else str(v)
    return re.sub(r"\{([\w.|]+)\}", sub, str(template))
