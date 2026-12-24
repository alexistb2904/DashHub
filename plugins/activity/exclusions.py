from fnmatch import fnmatchcase
from itertools import islice
import re

RULE_LIMIT = 1024
KINDS = ("ai", "lines", "away", "files")
OLD_LISTS = {"exclude_apps": "app", "exclude_projects": "project", "exclude_categories": "category"}
TYPED = re.compile(r"(app|project|category|site|agent|kind):(.+)", re.S | re.I)
SEPARATOR = re.compile(r"\s+(?:-|–|—|\||•|·)\s+")


def entries(value):
    """The saved choices as {value, label}. A name typed by hand has no prefix and is tried on everything."""
    if isinstance(value, str):
        value = value.splitlines()
    found = {}
    for item in islice(value, RULE_LIMIT) if isinstance(value, (list, tuple)) else ():
        item = item if isinstance(item, dict) else {"value": item, "label": item}
        key = item.get("value")
        if isinstance(key, str) and key.strip():
            key = key.strip()[:140]
            found[key.casefold()] = {**item, "value": key, "label": str(item.get("label") or key)[:128]}
    return list(found.values())


def merged(config):
    old = [{"value": f"{kind}:{e['value']}", "label": e["label"]} for key, kind in OLD_LISTS.items() for e in entries(config.get(key))]
    return entries([*entries(config.get("exclude")), *old])


def match(patterns, *values):
    names = [value.casefold() for value in values if value]
    # A name picked from the list can hold brackets, which a pattern would read as a set of letters.
    return any(name == pattern or fnmatchcase(name, pattern) for pattern in patterns for name in names)


class Exclusions:
    def __init__(self, config):
        self.rules = {kind: [] for kind in ("app", "project", "category", "site", "agent", "kind", "any")}
        for entry in merged(config):
            typed = TYPED.fullmatch(entry["value"])
            kind, name = (typed[1].lower(), typed[2]) if typed else ("any", entry["value"])
            self.rules[kind].append(name.strip().casefold())
            if kind == "app":
                # A shortcut can start a launcher, and the app then runs under the name shown in the list.
                self.rules[kind].append(entry["label"].strip().casefold())
        self.titles = bool(self.rules["any"] or self.rules["site"])

    def _hit(self, kind, *values):
        return match([*self.rules[kind], *self.rules["any"]], *values)

    def app(self, *names):
        # The history keeps what follows the last slash of a name, and that is what a row of the page excludes.
        return self._hit("app", *names, *(re.split(r"[/\\]", name)[-1] for name in names if name))

    def project(self, *names):
        return self._hit("project", *names)

    def category(self, name):
        return self._hit("category", name)

    def agent(self, *names):
        return self._hit("agent", *names)

    def kind(self, name):
        return name in self.rules["kind"]

    def title(self, title, browser):
        title = re.sub(r"^\(\d+\+?\)\s*", "", (title or "")[:512])
        return bool(title and (match(self.rules["any"], title, *SEPARATOR.split(title)) or browser and any(
            re.search(rf"(?<!\w){re.escape(site)}(?!\w)", title, re.I) for site in self.rules["site"])))
