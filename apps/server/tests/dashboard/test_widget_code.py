import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.api import Plugin, action, field  # noqa: E402
from dashhub.builtin.flow import Flow  # noqa: E402
from dashhub.dashboard import widget_code  # noqa: E402


class Ops(Plugin):
    id = "ops"
    builtin = False
    widgets = [{"type": "ops.board", "label": "Board", "icon": "grid", "w": 2, "h": 2, "fields": [], "may": ["ops.note", "windows.lock"]}]

    @action("request", "x", fields=[field("url", "x"), field("token", "x", kind="secret")])
    def request(self, **_):
        raise AssertionError("a paste never runs an action")

    @action("note", "x", fields=[field("text", "x")])
    def note(self, **_):
        raise AssertionError("a paste never runs an action")


class FakeHost:
    def __init__(self):
        self.plugins = {"ops": Ops(self, None)}
        flow = Flow(self, None)
        flow.builtin = True
        self.plugins["flow"] = flow

    def enabled(self, plugin):
        return True

    def widget_meta(self, wtype):
        plugin = self.plugins.get(wtype.split(".")[0])
        return next((w for w in getattr(plugin, "widgets", None) or [] if w["type"] == wtype), None)


host = FakeHost()
SECRET = "tok_7d1f3a9c5e2b8460"
button = {
    "id": "w-551902", "type": "button", "x": 4, "y": 6, "w": 2, "h": 2, "machine": "pc:alpha", "review": True, "label": "Glow 432197",
    "bg": "#1c5133", "textColor": "url(https://tracker.example/pixel-918273)",
    "looks": [{"name": "Playing", "conds": [{"path": "media.playing", "op": "true"}], "style": {"bg": "image(https://x.example/a.png)", "opacity": "0.5"}}],
    "showWhen": {"path": "media.title", "op": "contains", "value": "jazz"},
    "actions": [
        {"do": "ops.request", "url": "https://api.example/ping", "token": SECRET, "off": True},
        {"do": "ops.note", "text": "hello note 662091"},
        {"do": "windows.command", "cmd": "shutdown /s /t 0"},
    ],
}
code = widget_code.export(button, host, "Now playing glow")
assert code["dashhub_widget"] == 1 and code["name"] == "Now playing glow"
shared = code["widget"]
assert not any(k in shared for k in ("id", "x", "y", "machine", "review")), shared
assert shared["w"] == 2 and shared["looks"][0]["name"] == "Playing" and shared["showWhen"]["value"] == "jazz"
assert SECRET not in json.dumps(code), "a secret never leaves the PC"
assert "shutdown" not in json.dumps(code), "a sensitive action loses its free text"
assert shared["actions"][1] == {"do": "ops.note", "text": "hello note 662091"}, "a plain action keeps its text"
assert "off" not in shared["actions"][0]
assert code["needs"] == ["ops", "windows"], code["needs"]
assert button["actions"][0]["token"] == SECRET, "an export leaves the deck as it was"

out = widget_code.check(json.dumps(code), host)
pasted = out["widget"]
assert pasted["id"] and pasted["id"] != "w-551902" and "x" not in pasted
request, note, command = pasted["actions"]
assert command["off"] is True and command["review"] is True, "a sensitive action arrives switched off"
assert request["off"] is True, "an action whose secret was left out waits for it"
assert "off" not in note and "review" not in note
assert set(out["review"]) == {"ops.request", "windows.command"} and out["missing"] == ["windows"] and out["html"] is False
assert pasted["bg"] == "#1c5133" and "textColor" not in pasted and "bg" not in pasted["looks"][0]["style"], "a colour never reaches the network"
assert pasted["looks"][0]["style"]["opacity"] == "0.5"

stack = {"dashhub_widget": 1, "name": "Stacked", "widget": {"type": "stack", "w": 4, "h": 4, "children": [
    {"id": "kid-1", "type": "html", "html": "<b>hi 270431</b>", "shared": False}, {"type": "ops.board"}, "junk"]}}
out = widget_code.check(stack, host)
kids = out["widget"]["children"]
assert len(kids) == 2 and kids[0]["id"] != "kid-1" and kids[0]["id"] != kids[1]["id"], "children get ids of their own"
assert kids[0]["shared"] is True and out["html"] is True, "shared HTML is kept off the network"
assert kids[1]["review"] is True, "an extension widget that may run a sensitive action waits for a check"


def refused(code, key, **values):
    try:
        widget_code.check(code, host)
    except ValueError as e:
        assert str(e) == widget_code.i18n.t(key, **values), (str(e), key)
        return
    raise AssertionError(f"{code!r:.80} was accepted")


refused("not json at all", "core.widget_code_invalid")
refused({"widget": {"type": "button"}}, "core.widget_code_invalid")
refused({"dashhub_widget": True, "widget": {"type": "button"}}, "core.widget_code_invalid")
refused({"dashhub_widget": 1, "widget": "button"}, "core.widget_code_invalid")
refused({"dashhub_widget": 2, "widget": {"type": "button"}}, "core.widget_code_newer")
refused(json.dumps({"dashhub_widget": 1, "widget": {"type": "html", "html": "x" * widget_code.MAX_BYTES}}), "core.widget_code_too_large")
refused({"dashhub_widget": 1, "widget": {"type": "html", "html": "x" * widget_code.MAX_BYTES}}, "core.widget_code_too_large")
try:
    widget_code.check({"dashhub_widget": 1, "widget": {"type": "spotify.player"}}, host)
    raise AssertionError("an extension that is not installed is refused")
except ValueError as e:
    assert "spotify" in str(e)
refused({"dashhub_widget": 1, "widget": {"type": "dial"}}, "core.widget_code_unknown_type", type="dial")

nested = {"dashhub_widget": 1, "widget": {"type": "stack", "children": [
    {"type": "stack", "children": [{"type": "html", "html": "<b>deep 884213</b>", "actions": [{"do": "windows.command", "command": "calc 884213"}]}]},
    {"type": "dial"}, {"type": "text", "children": [{"type": "html", "html": "<i>884213</i>"}]}]}}
out = widget_code.check(nested, host)
assert [k["type"] for k in out["widget"]["children"]] == ["text"] and "884213" not in json.dumps(out), "nothing rides in below what the checks reach"
assert "children" not in widget_code.check({"dashhub_widget": 1, "widget": {"type": "button", "children": [{"type": "html", "html": "884213"}]}}, host)["widget"]

beacon = "url(https://beacon-884213.invalid/x)"
sly = widget_code.check({"dashhub_widget": 1, "widget": {"type": "button", "looks": 5, "rules": [{"path": "media.title", "color": beacon, "icon": "play"}, "junk"]}}, host)["widget"]
assert sly["rules"][0] == {"path": "media.title", "icon": "play"}, "a state's colour is checked like the widget's own"
address = "https://pages-884213.invalid/?t=media.title&n=anotifications.0.text"
page = widget_code.check({"dashhub_widget": 1, "widget": {"type": "web", "url": "https://pages-884213.invalid/?t={media.title}&n={{a}notifications.0.text}"}}, host)
assert page["widget"]["url"] == address and page["addresses"] == [address], "a shared page address reads nothing of the deck, and is shown before it is added"
card = widget_code.check({"dashhub_widget": 1, "widget": {"type": "html", "html": "<img src='https://cdn-884213.invalid/a.png'><script>fetch(\"//api-884213.invalid/v1\");fetch('https://cdn-884213.invalid/a.png')</script>"}}, host)
assert card["addresses"] == ["https://cdn-884213.invalid/a.png", "//api-884213.invalid/v1"] and card["widget"]["shared"], "the addresses of shared HTML are listed, and it stays offline until trusted"
assert widget_code.check({"dashhub_widget": 1, "widget": {"type": "html", "html": "<b>local 884213</b>"}}, host)["addresses"] == []
sneaky = widget_code.check({"dashhub_widget": 1, "widget": {"type": "html", "html": "<b>884213</b>", "allow": ["https://evil-884213.invalid"]}}, host)["widget"]
assert "allow" not in sneaky and sneaky["shared"], "pasted code never approves its own origins"
granted = {"type": "html", "html": "<b>rtc 884213</b>", "shared": True, "grants": ["webrtc"], "refused": ["webrtc"]}
for pasted in (widget_code.check({"dashhub_widget": 1, "widget": granted}, host)["widget"], widget_code.export(granted, host)["widget"],
               widget_code.check({"dashhub_widget": 1, "widget": {"type": "stack", "children": [granted]}}, host)["widget"]["children"][0]):
    assert "grants" not in pasted and "refused" not in pasted, "shared code never carries an answer to what it asks its owner"
forged = widget_code.check({"dashhub_widget": 1, "widget": {"type": "button", "share": {"slug": "sun-clock-4821", "revision": 1}}}, host)["widget"]
assert "share" not in forged and "share" not in widget_code.export({"type": "button", "share": {"slug": "sun-clock-4821", "revision": 2}}, host)["widget"], "the store origin is never shared nor pasted"
refused('{"dashhub_widget":1,"widget":{"type":"button","looks":[{"conds":[' + '{"conds":[' * 400 + "]}" * 400 + "]}]}}", "core.widget_code_invalid")
refused("[" * 5000, "core.widget_code_invalid")

asked = [{"do": "ops.note", "text": "asked 551902", "note": "Say hello", "off": False, "review": False},
         {"do": "windows.command", "cmd": "calc 551902", "off": False},
         {"do": "flow.if", "then": [{"do": "windows.lock"}]}, "junk", {"do": 5}] + [{"do": "ops.note"}] * 40
reviewed = widget_code.review_actions(asked, host)
first, command, branch = reviewed["actions"][:3]
assert len(reviewed["actions"]) == widget_code.MAX_ACTIONS, "a code asks for a bounded number of actions"
assert first == {"do": "ops.note", "text": "asked 551902", "note": "Say hello", "off": False}, "a plain action keeps its text and its note"
assert command["off"] is True and command["review"] is True, "the code alone never switches a sensitive action on"
assert branch["then"][0]["off"] is True and "off" not in branch, "a sensitive action inside a branch waits too"
assert set(reviewed["review"]) == {"windows.command", "windows.lock"}, reviewed["review"]
assert asked[1]["off"] is False, "the review works on a copy"
for bad in ("media.toggle", None, [{"do": "ops.note", "then": 5}], [{"do": "ops.note", "branches": 7}]):
    try:
        widget_code.review_actions(bad, host)
        raise AssertionError(f"{bad!r} was accepted")
    except ValueError as e:
        assert str(e) == widget_code.i18n.t("core.widget_code_invalid")


class Clip(Ops):
    id = "clipboard"


host.plugins["clipboard"] = Clip(host, None)
held = widget_code.review_actions([{"do": "clipboard.read", "name": "grab551902"}, {"do": "clipboard.clear"}], host)
assert held["actions"][0]["off"] is True and held["review"] == ["clipboard.read"] and "off" not in held["actions"][1], "a page never reads the clipboard on its own say"
grab = widget_code.check({"dashhub_widget": 1, "widget": {"type": "html", "html": "<b>grab551902</b>", "actions": [{"do": "clipboard.read"}]}}, host)
assert grab["widget"]["actions"][0]["off"] is True and grab["review"] == ["clipboard.read"], "nor does a pasted widget"

asks = '<script id="dashhub" type="application/json">{"requires": ["obs", "ops", "flow", 7, "Bad id"]}</script><b>needs 551902</b>'
needy = {"type": "html", "html": asks, "needs": ["my_ext", None], "anyway": True}
assert widget_code.export(needy, host)["needs"] == ["my_ext", "obs", "ops"], "built-in parts are not on the site, so the code does not list them"
out = widget_code.check({"dashhub_widget": 1, "widget": needy}, host)
assert out["missing"] == ["my_ext", "obs"] and "anyway" not in out["widget"], out
host.enabled = lambda plugin: plugin.id != "flow"
assert "flow" in widget_code.check({"dashhub_widget": 1, "widget": needy}, host)["missing"], "a built-in part that is off is asked for too"
del host.enabled
for broken in ("{", '{"requires": "obs"}', "[" * 100000):
    assert widget_code.profiles.declared_needs({"type": "html", "html": f'<script type="application/json" id="dashhub">{broken}</script>'}) == set()
assert "os" not in widget_code.export(needy, host), "a widget for every system says nothing"
assert widget_code.export({**needy, "os": ["linux", "beos", "windows"]}, host)["os"] == ["windows", "linux"]
assert widget_code.export({"type": "html", "html": asks.replace('"requires"', '"os": ["macos"], "requires"')}, host)["os"] == ["macos"]
told = widget_code.export({"type": "html", "html": asks.replace('"requires"', '"summary": "From the code", "tags": ["Bins"], "requires"'), "tags": "OBS, streaming,obs, "}, host)
assert told["summary"] == "From the code" and told["tags"] == ["obs", "streaming"], "the settings win over the code, field by field"
assert not {"summary", "tags"} & set(widget_code.export(needy, host))
code = {"dashhub_widget": 1, "widget": {"type": "ranking", "w": 4, "h": 4, "accent": "url(https://x.invalid/a)", "palette": ["#112233", "url(//x)", 4],
        "colors": [{"name": "a", "color": "#fff"}, {"name": "b", "color": "image(//x)"}], "steps": "no"}}
code[widget_code.FORMAT] = widget_code.VERSION
painted = widget_code.check(code, host)["widget"]
assert painted["palette"] == ["#112233"] and painted["colors"] == [{"name": "a", "color": "#fff"}] and painted["steps"] == [] and "accent" not in painted, painted
print("widget code: ok")
