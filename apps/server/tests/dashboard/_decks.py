"""An old deck, and a host with one extension whose actions hold secrets."""
from dashhub.api import Plugin, action, field
from dashhub.builtin.feeds import Feeds
from dashhub.builtin.flow import Flow

OLD = {
    "theme": {"accent": "#6b1a22"},
    "pages": [{"id": "p1", "name": "Home", "icon": "home", "cols": 8, "rows": 5, "widgets": [
        {"type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Mic", "actions": [
            {"do": "flow.if", "path": "discord.mute", "op": "true", "then": [{"do": "discord.mute"}], "else": []}]},
    ]}],
}


class Fake(Plugin):
    id = "ops"
    builtin = False

    @action("request", "x", fields=[field("url", "x"), field("headers", "x"), field("token", "x", kind="secret")])
    def request(self, **_):
        raise AssertionError("an import must never run an action")

    @action("type", "x", fields=[field("text", "x", kind="textarea"), field("speed", "x", kind="number"), field("mode", "x", kind="select")])
    def type(self, **_):
        raise AssertionError("an export must never type anything")

    @action("run", "x", fields=[field("cmd", "x", kind="textarea")])
    def run(self, **_):
        raise AssertionError("an export must never run a command")


class FakeHost:
    def __init__(self):
        self.plugins = {"ops": Fake(self, None)}
        for cls in (Flow, Feeds):
            plugin = cls(self, None)
            plugin.builtin = True
            self.plugins[cls.id] = plugin

    def enabled(self, plugin):
        return True

    def widget_meta(self, wtype):
        return None
