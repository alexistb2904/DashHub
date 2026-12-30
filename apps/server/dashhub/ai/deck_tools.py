"""What an AI may do with the deck: the same tools for the MCP extension and for the assistant of the editor."""
import asyncio
import contextlib
import copy
import json
import re
import zlib
from urllib.parse import quote

import aiohttp

from ..dashboard import deck, tiles
from ..displays import devices
from .html_guide import HTML_GUIDE, html_notes, named, patched
from ..core.logic import OPS
from ..dashboard.widget_code import safe_color

LEVELS = ["read", "use", "full"]
MAX_TEXT = 40_000
MAX_HTML = 1500
FOLDED = "(long code: get_page with this widget gives it)"
PRESSES = {"tap": "actions", "hold": "holdActions", "double": "doubleActions"}
REFUSED = (LookupError, ValueError, TypeError, AttributeError, PermissionError, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError)
SAVED = {"sequence": "sequences", "automation": "automations", "profile": "profiles"}
TRIGGERS = ("time", "interval", "when", "change", "timer", "keys", "click", "start")

COLORS = "palette vivid|classic|soft|ocean|sunset|forest or a list of colours, colors [{name, color}] (a fixed colour for a name)"
STEPS = "steps [{value, color}] (the colour from that value up)"
PAINT = f"{COLORS}, {STEPS}"

# The widgets the web app draws itself (apps/ui/src/widgets/definitions.ts): default width, default height, fields.
CORE = {
    "button": (2, 2, "label, labels (up to 4 live texts [{text, pos auto|top|middle|bottom|top-left|top-right|bottom-left|bottom-right, size s|m|l|xl, color}], the first one is the label), showLabel, "
                     "icon, iconOn, iconSize s|m|l|fill, iconFit cover|contain, bgOn, textColorOn, iconColorOn, actions, holdActions, holdTime (0.3 to 3 seconds), doubleActions, "
                     "holdSlider ({control, direction v|h, ...params of the control}: hold the key, then drag to set a level. Not with holdActions), "
                     "confirm, holdConfirm, doubleConfirm none|tap|pin, cycle (bool: each tap moves to the next rule), "
                     "rules [{name, conds: [{path, op, value}], join and|or, label, label2, label3, label4, icon, color, active, confirm}]"),
    "slider": (2, 6, "control (a control id from list_actions), label, icon, design fill|glass|rail|seg|knob, direction auto|v|h, showValue, swipePages (vertical: sideways swipe changes page, default true)"),
    "clock": (4, 2, "design digital|analog|hour|words|binary, zone (IANA name, empty for local time), label, seconds, date, hours 24|12 (empty follows the general setting)"),
    "worldclock": (4, 4, "zones [IANA names], hours 24|12 (empty follows the general setting)"),
    "timer": (4, 2, "label, mode down|up|date, minutes, until (for date: milliseconds since 1970)"),
    "pomodoro": (4, 2, "work, rest, long (minutes), rounds"),
    "value": (2, 2, "label, icon, text (with {state.path} placeholders), fit"),
    "text": (4, 2, "text (with {state.path} placeholders), size s|m|l, align left|center"),
    "gauge": (4, 2, "label, icon, path (a state path holding a number), min, max, unit, alert (percent of max), design bar|dial|blocks|tank, " + STEPS),
    "graph": (4, 2, "label, icon, path, also [other state paths, same unit], names (of the lines, separated by commas), period empty (live)|1h|6h|24h|7d|30d (the PC keeps the values), "
                    "max (0 fits the values), unit, shape straight|smooth|steps|bars, stroke thin|thick, area, points, stack, grid (the scale), zero (scale from 0), legend last|stats|none, " + PAINT),
    "goal": (4, 2, "label, icon, path, goal, format, unit, " + STEPS),
    "stat": (4, 2, "label, icon, path, format compact|full|percent|duration, unit, compare (path), invert, trend (path of a list), trendKey, "
                   "period 1h|6h|24h|7d|30d (draws the past the PC keeps, instead of trend), paint text|background (what the steps colour), " + STEPS),
    "linechart": (8, 4, "label, icon, path (a state path holding a list), labelKey, valueKey (several separated by commas), names, format, unit, shape straight|smooth|steps|bars, stroke thin|thick, area, points, stack, grid (the scale), zero (scale from 0), legend last|stats|none, " + PAINT),
    "barchart": (6, 4, "label, icon, path (list), labelKey, valueKey (several separated by commas), names, max, stack, grid, format, unit, " + PAINT),
    "piechart": (6, 4, "label, path (list), labelKey, valueKey, max, donut, legend value|both|none, format, unit, " + COLORS),
    "ranking": (4, 4, "label, path (list), labelKey, valueKey, max, share, format, unit, " + PAINT),
    "funnel": (4, 4, "label, path (list), labelKey, valueKey, max, share, format, unit, " + COLORS),
    "heatmap": (8, 3, "label, icon, path (list), labelKey (the date field), valueKey, weeks, format, unit"),
    "table": (6, 4, "label, icon, path (list), columns [{key, title}], max, header, cells fill|bars (empty: coloured text), colors, " + STEPS),
    "timeline": (8, 3, "label, icon, paths [state paths that hold a state: true or false, a name], names, period 1h|6h|24h|7d|30d, " + PAINT),
    "statusgrid": (6, 3, "label, icon, path (list), labelKey, valueKey, max, paint text (empty: the whole cell), format, unit, " + PAINT),
    "rings": (4, 2, "metrics [cpu, ram, gpu, disk], design lines (figures and thin lines, the usual choice)|large (large figures)|ring|card (large rings), " + COLORS),
    "web": (6, 4, "url, zoom, reload (minutes), interactive"),
    "stack": (4, 4, "mode swipe|rotate|first (first: the first child whose showWhen holds), every (seconds, for rotate), "
                    "children [widgets without x, y, w, h, each with its own looks and showWhen]"),
    "gallery": (4, 4, "source photos|folder, photos [names already on the deck], folder, design slideshow|single|grid|carousel, every (seconds), effect fade|slide|zoom, fit cover|contain, shuffle"),
    "video": (4, 3, "source videos|folder, videos, folder, design one|playlist, fit cover|contain, shuffle, sound"),
    "html": (4, 4, "label, html (the page you write), actions (what its dashhub.press(n) runs), transparent (no tile behind it). Call get_html_guide before you write one."),
}
EVERY = ("showWhen {path, op, value} or {conds, join}: the widget is there only while it holds. giveTo left|right|above|below: the neighbour that grows over its place meanwhile. "
         "looks [{name, conds, join, style: {bg, textColor, iconColor, accent, opacity, corners}}]: another style while its conditions hold, the first that holds wins. "
         "bg (#1c3f6e, or transparent), textColor, iconColor, accent (the colour of lines, bars and highlights), textSize s|m|l|xl, opacity 0 (no tile behind it) to 1, corners 0 to 40.")
STYLE = {"bg", "textColor", "iconColor", "accent", "opacity", "corners"}
COLOURS = ("bg", "textColor", "iconColor", "bgOn", "textColorOn", "iconColorOn", "accent", "color")
PALETTES = ("vivid", "classic", "soft", "ocean", "sunset", "forest")
# What the owner decided for the code of a Custom HTML widget. An AI never answers for them.
TRUST = ("shared", "allow", "grants", "refused", "denied", "share")
CONDITION = '{"path": "system.cpu", "op": ">", "value": 80} or {"conds": [...], "join": "and"}. Ops: ' + ", ".join(OPS)

GUIDE = """DashHub turns a spare screen into a touch deck for this PC. This server lets you read that deck, use it and rebuild it.

Deck: a list of pages, each one a grid. A page with cols 8 and rows 5 is 16 units wide and 10 tall. Widgets sit on it with x, y (top left corner, from 0), w and h. A classic key is 2x2. Widgets stay inside the page and never overlap. Leave x and y out and the server finds a free spot.

Widgets: {type, x, y, w, h, ...fields}. list_widget_types gives every type and its fields. The two you will build most:
- button: label, icon, actions (run in order on a tap), and optional rules that change its look while conditions hold (active: true lights the key).
- slider: control (a control id), label, icon.

Actions: {"do": "<extension>.<action>", ...params}. list_actions gives the ids and their params. A param marked options has live values (scenes, devices, apps, pages): read them with get_options, never guess them. A long list, such as the devices of a home, takes a search.

State: what the extensions publish, such as media.title, obs.streaming or vars.<name>. Read it with get_state (it refreshes while a screen shows the deck). Texts take {path} placeholders, gauges and rule conditions take a path. Condition ops: OPS.

Conditions: {"conds": [{path, op, value}], "join": "and" or "or"}. Actions nest: {"do": "flow.if", "branches": [{"conds": [...], "then": [...]}], "else": [...]}, {"do": "flow.repeat", "times": 3, "actions": [...]}, {"do": "flow.delay", "ms": 500}.

A living page. The deck is a screen that follows its owner, not a sheet of keys. For each large area of a page, ask whether its content is useful all day. If not, make it change:
- stack with mode first: several widgets in one place, the first whose showWhen holds is on the screen. The controls of a call during a call, the player while music plays, the list of what is down when something is, else a clock or the weather. Its last child has no showWhen, so the place is never empty. mode swipe when the owner chooses, rotate only for things to glance at.
- showWhen on any widget: it is there only while it is useful. A neighbour that shares a whole edge with it (same y and h, or same x and w) grows over its place.
- looks on any widget but a stack: the tile changes colour when that means something. Red while the GPU is hot, amber while an answer is waited for, black at night.
- rules on a button: label, icon and color follow the state, so the key says what is on and what the next tap does. The first rule that holds wins: put the most urgent first.
- labels on a button, text on a value: live texts such as {media.title}, with one operation if needed: {vars.price * 1.2}.
- one key, several jobs: a tap, a long press (holdActions), a double tap, or holdSlider to drag a level. flow.if lets one key start or stop. confirm asks before what can't be taken back.
- charts, rings and gauges for numbers. graph and stat with a period, and timeline, draw what the PC kept. flow.append builds a list in vars.<name> (per run, per day or per name) for the other charts. Prefer the widgets of the extensions when they do it.
Limits: keys pressed without looking (mic, volume, mute) never move and never sit in a stack that swipes. One to three areas that change are enough on a page. Leave colours to the theme, except bg on the one or two main keys and dark tints in looks: #2a1618 red, #2a2212 amber, #000000 night. A simple request, such as one more key, stays simple.

{"type": "stack", "x": 0, "y": 0, "w": 9, "h": 6, "mode": "first", "children": [
 {"type": "discord.voice", "design": "faces", "showWhen": {"path": "discord.channel", "op": "true"}},
 {"type": "media.player", "design": "ambient", "showWhen": {"path": "media.playing", "op": "true"}},
 {"type": "rings", "metrics": ["cpu", "gpu"], "design": "large", "looks": [{"name": "Hot", "conds": [{"path": "system.gpu_temp", "op": ">=", "value": 85}], "style": {"bg": "#2a1618"}}]}]}
{"type": "button", "label": "Mic", "icon": "mic", "actions": [{"do": "discord.mute"}], "holdSlider": {"control": "discord.input", "direction": "h"},
 "rules": [{"name": "Muted", "conds": [{"path": "discord.mute", "op": "true"}], "label": "Muted", "icon": "mic-off", "active": true}]}

Custom widget: when the owner asks for a custom or HTML widget, or for a look, a drawing, a game or a view no widget has, make one of type html, never an imitation out of keys and texts. Call get_html_guide once before you write it. A short request still deserves a finished design: choose the idea, the style and the extras yourself. To change one, read it with get_page and its id, then send update_widget with edits.

Desktop: get_deck may also list the monitors of this PC, under desktop. Widgets placed there show on its own desktop, over the wallpaper and behind the windows. add_widgets, update_widget and get_page take the id of a monitor's page as any page, but x, y, w and h are pixels there: a classic key is 120x120, a player about 440x184, and the size of the page is the room there is. When the owner says desktop, wallpaper or monitor, use these pages. When they name a corner, put the widget 16 pixels from its edges. Few widgets, on a side, leave the icons free. opacity 0 suits a clock or a text alone on the wallpaper. Nothing grows over the place of a hidden widget there. front true keeps a widget above the other windows, for what has to stay in view. There, through true lets clicks pass to the window under it, and clickWhen, a condition as showWhen, makes it clickable only while it holds. windows_desktops.<monitor> says of each monitor: visible (some of the desktop shows), windows (how many are open there), focused (the active window is on it) and app.

Style: the name and the colours of the theme (in get_deck) say what the owner likes. Let them guide the whole page, unless the owner asks for something else. A minimal theme calls for few large tiles, empty space, short labels or none and no colour of your own. A terminal one calls for digits, charts and compact tiles, a glass one for covers, photos and ambient designs. A name that says nothing of a style, such as a first name, gives only its colours. When mode is light, the tints in looks are pale: #f7dcdc red, #f6e7c6 amber. With hours, sun or system the screens go from light to dark: change iconColor there rather than bg.

Common paths, when their extension is on: media.playing, discord.channel (in a call), discord.mute, meetings.in_call, obs.streaming, obs.recording, games.playing, system.focus (the app in front), system.cpu, system.gpu_temp, windows.muted, windows.mic_muted, clock.minute (minutes since midnight), clock.weekday, reminders.due_count, weather.is_day, vars.<name>. A wrong path gives no error, it only stays false: check yours with get_state.

Sequence: a named list of actions that several buttons share, run with {"do": "flow.call", "sequence": "<id>"}. Automation: actions that run by themselves on a trigger. Profile: a set of pages a screen switches to, by itself or by hand. get_logic shows them all.

Icons: names such as play, mic, volume, video, home, music. Reuse the ones list_actions and list_widget_types return.

How to work: get_deck first. To build or redo a page, call get_examples and read the one or two closest to the request: pages made by hand, with their stacks, states and looks. Take their ideas and adapt them, don't copy them as they are. Then list_actions and get_options for what the request needs, then add_widgets with several widgets at once to build a page. To redo a page, read it with get_page, then call add_widgets once with replace. For a page about one extension (a home, a stream), read its widgets with list_widget_types and its real devices with get_options, group them by room or use, and prefer its own widgets to plain buttons. Every change shows on the screens right away, and undo reverts your last change. An extension that is off has no actions: list_extensions shows it and configure_extension turns it on. Labels come in the language DashHub is set to: write your own labels in the user's language.""".replace("OPS", ", ".join(OPS))


def tool(level, name, description, properties=None, required=(), **hints):
    return level, {"name": name, "description": description, "annotations": {"readOnlyHint": level == "read", **hints},
                   "inputSchema": {"type": "object", "properties": properties or {}, "required": list(required)}}


def text(description):
    return {"type": "string", "description": description}


PAGE, WIDGET = text("A page id or its exact name."), text("A widget id from get_deck.")
A_WIDGET = {"type": "object", "description": "type plus its fields, and showWhen, looks or bg as any widget. Optional x, y, w, h."}
CONDS = {"type": "object", "description": '{"conds": [{"path": "system.cpu", "op": ">", "value": "80"}], "join": "and"}'}
TRIGGER = {"type": "object", "description": "kind plus its fields. time: at (HH:MM), days ([1-7], 1 is Monday, empty for every day). interval: every (minutes). "
           "when: conds, join, hold (seconds they stay true). change: path. timer: timer (a timer widget id). start: when DashHub starts. "
           "keys: keys (ctrl+f1), count, hold. click: button (left, right, middle, back, forward), keys, count, hold."}
ACTIONS = {"type": "array", "items": {"type": "object"}, "description": 'Actions such as {"do": "media.toggle"}, run in order.'}

TOOLS = [
    tool("read", "get_deck", "The whole deck at a glance: pages, the widgets on each (id, type, label, place, what they run), variables, "
         "sequences and automations. Start here."),
    tool("read", "get_page", "Every widget of one page with all its fields.", {"page": PAGE, "widget": text("Only this widget, in full, with its long code.")}, ["page"]),
    tool("read", "get_logic", "Every sequence, automation and profile with all its fields, as stored."),
    tool("read", "get_state", "Live state the deck shows, such as what is playing or whether the mic is muted. Without a path, lists the top-level keys.",
         {"path": text("A dotted path such as media.title or obs.streaming.")}),
    tool("read", "list_actions", "The actions a button can run and the controls a slider can drive. With search or extension: their ids and params. "
         "Without arguments: every id with its name, a long list.",
         {"search": text("Words to look for in ids and names."), "extension": text("An extension id such as obs or media.")}),
    tool("read", "list_widget_types", "The widget types a page can hold. With an extension id: that extension's widgets with every field, "
         "plus its ready-made widgets you can pass to add_widgets as they are.", {"extension": text("An extension id.")}),
    tool("read", "get_examples", "Ready-made pages designed by hand for this PC. With search: the ids of the closest ones and what each is for. With an id: its widgets, as add_widgets takes them. "
         "Read one before you build a page.", {"search": text("Words such as music or stream. One that matches is enough."), "id": text("An id from the list.")}),
    tool("read", "get_html_guide", "How to write a beautiful Custom HTML widget. Read it before you write one."),
    tool("read", "get_options", "The values a param accepts right now (scenes, devices, apps, entities), for params marked options.",
         {"of": text("An action id, a control id, a widget type or an extension id (for its settings)."), "field": text("The param key."),
          "values": {"type": "object", "description": "Other params already chosen, when the list depends on them."},
          "search": text("Words to look for in the values, their names and their groups.")}, ["of", "field"]),
    tool("read", "list_extensions", "Every extension by name, on or off, with its status line when something is wrong. With search: what each one does too.",
         {"search": text("Words to look for in names and descriptions.")}),
    tool("read", "get_extension", "One extension in detail: its settings and their current values. Secrets come back empty.",
         {"id": text("An extension id.")}, ["id"]),
    tool("use", "press_button", "Press a key of the deck as a finger would. Runs what the owner set on it.",
         {"id": WIDGET, "gesture": {"type": "string", "enum": list(PRESSES), "description": "tap by default."}}, ["id"]),
    tool("use", "set_slider", "Move a slider of the deck.", {"id": WIDGET, "percent": {"type": "number", "minimum": 0, "maximum": 100}}, ["id", "percent"]),
    tool("use", "set_variable", "Set a deck variable. Widgets and automations read it as vars.<name>.",
         {"name": text("The variable name."), "value": {"type": ["string", "number", "boolean"]}}, ["name", "value"]),
    tool("use", "show_message", "Show a banner on the DashHub screens.",
         {"title": text("Short title."), "body": text("Optional second line."), "sticky": {"type": "boolean", "description": "Stays until dismissed."},
          "page": text("A page id or name: tapping the banner opens it.")}, ["title"]),
    tool("full", "run_actions", "Run actions right now without a button, such as switching an OBS scene or muting the mic.",
         {"actions": ACTIONS}, ["actions"], destructiveHint=True),
    tool("full", "add_widgets", "Add one or several widgets to a page, all or nothing. Returns their ids and places.",
         {"page": PAGE, "widgets": {"type": "array", "items": A_WIDGET},
          "replace": {"type": "boolean", "description": "Clear the page first, to redo it in one go. A widget sent with the id it had keeps it."}},
         ["page", "widgets"], destructiveHint=False),
    tool("full", "update_widget", "Change fields of a widget, also one inside a stack, move it, resize it or send it to another page. A field set to null is removed.",
         {"id": WIDGET, "changes": {"type": "object", "description": "Only the fields to change."}, "page": text("Move it to this page."),
          "edits": {"type": "array", "description": "Passages to replace in the code of an html widget, each find there exactly once.",
                    "items": {"type": "object", "properties": {"find": {"type": "string"}, "replace": {"type": "string"}}, "required": ["find", "replace"]}}},
         ["id"], destructiveHint=False),
    tool("full", "remove_widget", "Remove a widget from the deck.", {"id": WIDGET}, ["id"], destructiveHint=True),
    tool("full", "add_page", "Add an empty page at the end of the deck. Returns its id.",
         {"name": text("The page name."), "icon": text("An icon name. grid by default.")}, ["name"], destructiveHint=False),
    tool("full", "update_page", "Rename a page, change its icon or move it in the list.",
         {"page": PAGE, "name": text("New name."), "icon": text("New icon."), "position": {"type": "integer", "description": "1 is the first page."}},
         ["page"], destructiveHint=False),
    tool("full", "remove_page", "Remove a page and everything on it.", {"page": PAGE}, ["page"], destructiveHint=True),
    tool("full", "save_sequence", "Create a sequence, or change one when id is given.",
         {"id": text("The sequence to change. Leave it out to create one."), "name": text("Its name."), "actions": ACTIONS}, destructiveHint=False),
    tool("full", "save_automation", "Create an automation, or change one when id is given. It runs by itself from then on, unless enabled is false.",
         {"id": text("The automation to change. Leave it out to create one."), "name": text("Its name."), "trigger": TRIGGER, "actions": ACTIONS,
          "enabled": {"type": "boolean"}, "only": {**CONDS, "description": "Conditions checked when the trigger fires, such as " + CONDS["description"]},
          "cooldown": {"type": "number", "description": "Seconds between two runs."}, "also": {"type": "array", "items": TRIGGER, "description": "Other triggers."}},
         destructiveHint=False),
    tool("full", "save_profile", "Create a profile, or change one when id is given.",
         {"id": text("The profile to change. Leave it out to create one."), "name": text("Its name."), "icon": text("An icon name."),
          "pages": {"type": "array", "items": PAGE, "description": "The pages it shows, by id or name."}, "defaultPage": text("The page it opens on, by id or name."),
          "trigger": {"type": "string", "enum": ["manual", "foreground", "fullscreen", "launch", "hours", "state"],
                      "description": "When screens switch to it: by hand, while one of apps is in front, in front and full screen, when one starts, between two hours, or while conditions hold."},
          "apps": {"type": "array", "items": {"type": "string"}, "description": "Program names such as obs64.exe."},
          "from": text("HH:MM, for hours."), "to": text("HH:MM, for hours."),
          "days": {"type": "array", "items": {"type": "integer"}, "description": "1 is Monday, empty for every day."}, "when": {**CONDS, "description": "For state: " + CONDS["description"]}},
         destructiveHint=False),
    tool("full", "remove_saved", "Remove a sequence, an automation or a profile.",
         {"kind": {"type": "string", "enum": list(SAVED)}, "id": text("Its id from get_logic.")}, ["kind", "id"], destructiveHint=True),
    tool("full", "configure_extension", "Turn an extension on or off, or change its settings.",
         {"id": text("An extension id."), "enabled": {"type": "boolean"},
          "settings": {"type": "object", "description": "Setting keys from get_extension and their new values."}}, ["id"], destructiveHint=True),
    tool("full", "undo", "Revert your last change to the deck. Call it again to go further back.", destructiveHint=True),
]


def brief(f):
    out = {k: f[k] for k in ("key", "label", "kind", "default", "help") if f.get(k) not in (None, "")}
    if f.get("choices"):
        out["choices"] = [c[0] for c in f["choices"]]
    if f.get("url"):
        out["options"] = "get_options"
    if f.get("fields"):
        out["fields"] = [brief(x) for x in f["fields"]]
    return out


def dig(fields, key):
    for f in fields:
        found = f if f["key"] == key else dig(f.get("fields") or [], key)
        if found:
            return found


def room(page):
    """What a page holds: units of its grid, or pixels on a monitor."""
    return (page["monitor"]["w"], page["monitor"]["h"]) if page.get("monitor") else (page["cols"] * 2, page["rows"] * 2)


def clash(page, box):
    return any(box["x"] < o["x"] + o["w"] and o["x"] < box["x"] + box["w"] and box["y"] < o["y"] + o["h"] and o["y"] < box["y"] + box["h"]
               for o in page["widgets"])


def fits(page, box):
    (wide, high), least = room(page), deck.DESKTOP_LEAST if page.get("monitor") else 1
    # On a monitor the owner may lay a widget over another one.
    return (box["x"] >= 0 and box["y"] >= 0 and box["w"] >= least and box["h"] >= least and box["x"] + box["w"] <= wide
            and box["y"] + box["h"] <= high and (bool(page.get("monitor")) or not clash(page, box)))


def free(page, w, h):
    (wide, high), step = room(page), 16 if page.get("monitor") else 1
    first = step if step > 1 else 0
    return next(({"x": x, "y": y} for y in range(first, high - h - first + 1, step) for x in range(first, wide - w - first + 1, step)
                 if not clash(page, {"x": x, "y": y, "w": w, "h": h})), None)


def well_formed(cond):
    if not isinstance(cond, dict):
        return False
    if "conds" in cond:
        return isinstance(cond["conds"], list) and bool(cond["conds"]) and all(map(well_formed, cond["conds"]))
    op = cond.get("op", "true")
    return isinstance(cond.get("path"), str) and bool(cond["path"]) and op in OPS and (op in ("true", "false") or cond.get("value") is not None)


def read_paths(node):
    """The state paths a widget reads, in its conditions, its texts and its charts."""
    if isinstance(node, list):
        for item in node:
            yield from read_paths(item)
    elif isinstance(node, dict):
        if isinstance(node.get("path"), str) and ("op" in node or node.get("type") in CORE):
            yield node["path"]
        if node.get("type") == "html":
            yield from named(str(node.get("html") or ""))
        for key, value in node.items():
            if key in ("showWhen", "clickWhen", "conds", "looks", "rules"):
                yield from (c["path"] for c in (value if isinstance(value, list) else [value]) if isinstance(c, dict) and isinstance(c.get("path"), str))
            if isinstance(value, str) and key != "html":
                yield from re.findall(r"\{([a-z]\w*(?:\.[\w-]+)+)", value)
            else:
                yield from read_paths(value)


def beside(a, b):
    """Whether two widgets share a whole edge: only then does one grow over the place of the other."""
    return ((a["y"], a["h"]) == (b["y"], b["h"]) and (a["x"] + a["w"] == b["x"] or b["x"] + b["w"] == a["x"])
            or (a["x"], a["w"]) == (b["x"], b["w"]) and (a["y"] + a["h"] == b["y"] or b["y"] + b["h"] == a["y"]))


def theme_of(cfg):
    """The theme of the screens, by the name the owner knows it by."""
    theme = cfg.get("theme") or {}
    look = theme["look"] if isinstance(theme.get("look"), dict) else {}
    return {"name": str(look.get("name") or "DashHub")[:40], "mode": theme.get("mode") or "dark", "accent": theme.get("accent"),
            **{k: look[k] for k in ("dark", "light", "font", "radius") if k in look}}


def where(cfg, wid):
    """A widget with its page and the list that holds it: the page's own, or the children of a stack."""
    for page in tiles.pages(cfg):
        for around in (page["widgets"], *(w["children"] for w in page["widgets"] if w.get("children"))):
            for widget in around:
                if widget["id"] == wid:
                    return page, widget, around
    raise LookupError(f"No widget has the id {wid}. Call get_deck for the current ones.")


def fold(widget):
    out = {**widget, "html": FOLDED} if len(str(widget.get("html") or "")) > MAX_HTML else widget
    return {**out, "children": [fold(child) for child in widget["children"]]} if widget.get("children") else out


def folded(page):
    """A page as an AI reads it: without the arrangement of each screen, nor the long code of its Custom HTML widgets."""
    return {**{k: v for k, v in page.items() if k != "layouts"}, "widgets": [fold(w) for w in page["widgets"]]}


@contextlib.contextmanager
def aimed(host, widget):
    """A key pinned to another PC runs there, as when a finger presses it."""
    pinned = host.pinned_of(widget, devices.acting.get())
    marks = [(var, var.set(value)) for var, value in ((devices.pinned, pinned), (devices.aim, pinned or host.auto_of(devices.acting.get())))]
    try:
        yield
    finally:
        for var, mark in marks:
            var.reset(mark)


def page_of(cfg, ref, desktop=False):
    """`desktop` when a page of the PC's own desktop will do. Its monitor names it too: the editor may show it before it is saved."""
    ref, pages = str(ref or "").strip(), list(tiles.pages(cfg)) if desktop else cfg["pages"]
    found = ([p for p in pages if ref and ref in (p["id"], (p.get("monitor") or {}).get("id"))]
             or [p for p in pages if p["name"].lower() == ref.lower()])
    if not found:
        raise LookupError(f"No page {ref!r}. Pages: " + ", ".join(f"{p['name']} ({p['id']})" for p in pages))
    return found[0]


class DeckTools:
    """Its owner gives host, http, notify() and _level(), and starts with undone = [] and saved = None."""
    max_options = 300
    max_text = MAX_TEXT
    refusal = "The owner did not allow this. They can change it in DashHub, under Extensions, AI assistants."

    async def _call(self, name, arguments):
        try:
            level = next((level for level, spec in TOOLS if spec["name"] == name), None)
            if level is None:
                raise LookupError(f"Unknown tool {name}")
            if LEVELS.index(level) > self._level():
                raise PermissionError(self.refusal)
            out = await getattr(self, f"tool_{name}")(**arguments)
            out = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, separators=(",", ":"))
            return {"content": [{"type": "text", "text": out if len(out) <= self.max_text else out[:self.max_text] + " (cut: ask for less at once)"}]}
        except REFUSED as e:
            return {"content": [{"type": "text", "text": str(e) or type(e).__name__}], "isError": True}

    def _deck(self):
        """A copy of the deck, with a page for each monitor of the desktop while it is on."""
        cfg = copy.deepcopy(self.host.deck)
        if (mine := getattr(self.host, "desktop", None)) and mine.options["on"]:
            mine.seat(cfg)
        return cfg

    def _catalog(self):
        return [p for p in self.host.manifest(admin=True)["plugins"] if p["enabled"]]

    def _extension(self, pid):
        found = next((p for p in self.host.manifest(admin=True)["plugins"] if p["id"] == pid), None)
        if not found:
            raise LookupError(f"No extension has the id {pid}. Call list_extensions.")
        return found

    async def tool_get_deck(self):
        cfg, mine = self._deck(), getattr(self.host, "desktop", None)

        def short(w):
            out = {"id": w["id"], "type": w["type"], "at": [w.get(k) for k in ("x", "y", "w", "h")]}
            for key in ("label", "name", "control", "showWhen"):
                if w.get(key):
                    out[key] = w[key]
            if w.get("actions"):
                out["runs"] = [a.get("do") for a in deck.walk(w["actions"])]
            if w.get("children"):
                out["children"] = [short(c) for c in w["children"]]
            return out

        return {"access": LEVELS[self._level()], "theme": theme_of(cfg),
                "pages": [{"id": p["id"], "name": p["name"], "icon": p["icon"], "size": [p["cols"] * 2, p["rows"] * 2],
                           "widgets": [short(w) for w in p["widgets"]]} for p in cfg["pages"]],
                **({"desktop": [{"id": p["id"], "name": p["name"], "pixels": room(p), "widgets": [short(w) for w in p["widgets"]]} for p in cfg.get("desktop", {}).get("pages", [])]
                    if mine.options["on"] else "Off. The owner turns it on in Settings, Desktop widgets."} if mine else {}),
                "variables": self.host.state.get("vars") or {},
                "sequences": [{"id": s["id"], "name": s.get("name")} for s in cfg.get("sequences") or []],
                "automations": [{"id": a["id"], "name": a.get("name"), "enabled": a.get("enabled")} for a in cfg.get("automations") or []],
                "profiles": [{"id": p["id"], "name": p.get("name"), "pages": p.get("pages")} for p in cfg.get("profiles") or []]}

    async def tool_get_page(self, page, widget=None):
        return where(self.host.deck, widget)[1] if widget else folded(page_of(self._deck(), page, desktop=True))

    async def tool_get_logic(self):
        return {key: self.host.deck.get(key) or [] for key in SAVED.values()}

    async def tool_get_state(self, path=""):
        path = str(path or "").strip()
        top = path.partition(".")[0]
        plugin = self.host.plugins.get(top)
        if plugin and not self.host.usage.wants(plugin):
            # An extension no widget uses is not polled: wake it and give it a moment to answer.
            before = self.host.state.get(top)
            self.host.usage.touch(top)
            for _ in range(15):
                await asyncio.sleep(0.1)
                if self.host.state.get(top) is not before:
                    break
        node = self.host.visible(self.host.state, "view")
        if not path:
            return sorted(node)
        for part in path.split("."):
            try:
                node = node[int(part)] if isinstance(node, list) else node[part]
            except (KeyError, IndexError, ValueError, TypeError):
                raise LookupError(f"Nothing at {path}. Call get_state without a path for the top-level keys.") from None
        return node

    async def tool_list_actions(self, search="", extension=""):
        words, found = str(search or "").lower().split(), {}
        for p in self._catalog():
            for kind in ("actions", "controls"):
                for a in p[kind]:
                    about = f"{a['id']} {a['label']} {p['name']}".lower()
                    if a.get("hidden") or (extension and p["id"] != extension) or not all(word in about for word in words):
                        continue
                    found.setdefault(p["id"], []).append(
                        {"id": a["id"], "name": a["label"], "for": "slider" if kind == "controls" else "button", "params": [brief(f) for f in a["fields"] if f.get("kind") != "hidden"]}
                        if words or extension else f"{a['id']}: {a['label']}" + (" (slider control)" if kind == "controls" else ""))
        if not found:
            raise LookupError("Nothing matches. list_extensions shows which extensions are on.")
        return found

    async def tool_list_widget_types(self, extension=""):
        if not extension:
            return {"every_widget": EVERY, "core": {kind: {"size": [w, h], "fields": fields} for kind, (w, h, fields) in CORE.items()},
                    "extensions": {p["id"]: [f"{w['type']}: {w['label']}" for w in p["widgets"]] for p in self._catalog() if p["widgets"]}}
        p = self._extension(extension)
        return {"widgets": [{"type": w["type"], "name": w["label"], "size": [w.get("w", 4), w.get("h", 2)], "fields": [brief(f) for f in w["fields"]]}
                            for w in p["widgets"]],
                "ready_made": [x["widget"] for x in p["presets"] if not x.get("hidden") and isinstance(x.get("widget"), dict)]}

    async def tool_get_examples(self, id="", search=""):
        from ..dashboard import catalogue

        ctx = catalogue.Context(self.host)
        pages = {t.id: t for t in catalogue.TEMPLATES if catalogue.offered(t, ctx)}
        if not id:
            words = str(search or "").lower().split()
            about = {t.id: f"{ctx.label(t.name)}: {ctx.label(t.hint)}" for t in pages.values()}
            found = {tid: said for tid, said in about.items() if words and any(word in f"{tid} {said}".lower() for word in words)}
            return found or {t.id: ctx.label(t.name) for t in pages.values()}
        if id not in pages:
            raise LookupError(f"No example is called {id}. Call get_examples without an id for the list.")
        page, needs = catalogue.build(pages[id], ctx)

        def on(widget):
            plugin = self.host.plugins.get(widget.get("requires"))
            return not plugin or self.host.enabled(plugin)

        def plain(widget):
            out = {k: v for k, v in widget.items() if k not in ("id", "requires", "apps")}
            if kids := widget.get("children"):
                out["children"] = [plain(child) for child in kids if on(child) or child is kids[-1]]
            return out

        return {"name": page["name"], "icon": page["icon"], "widgets": [plain(w) for w in page["widgets"]],
                "extensions_to_turn_on": [need["id"] for need in needs if not need["enabled"]]}

    async def tool_get_html_guide(self):
        return HTML_GUIDE

    async def tool_get_options(self, of, field, values=None, search=""):
        catalog = self._catalog()
        metas = [x["fields"] for p in catalog for kind in ("actions", "controls", "widgets") for x in p[kind] if of in (x.get("id"), x.get("type"))]
        metas += [p["settings"] for p in catalog if p["id"] == of]
        found = next(filter(None, (dig(fields, field) for fields in metas)), None)
        if not found:
            raise LookupError(f"{of} has no param {field}. list_actions and list_widget_types give the params.")
        if found.get("choices"):
            return [{"value": c[0], "label": c[1]} for c in found["choices"]]
        if not found.get("url"):
            raise LookupError(f"{field} has no list of values: it takes a {found['kind']}.")
        url = re.sub(r"\{(\w+)\}", lambda m: quote(str((values or {}).get(m[1], "")), safe=""), found["url"])
        async with self.http.get(f"http://127.0.0.1:{self.host.settings['port']}{url}") as answer:
            if answer.status != 200:
                raise LookupError(f"No list right now (the extension answered {answer.status}). Its status in list_extensions may say why.")
            words = str(search or "").lower().split()
            listed = [o for o in await answer.json() if not words
                      or all(word in " ".join(str(o.get(k) or "") for k in ("value", "label", "group")).lower() for word in words)]
        if len(listed) > self.max_options:
            return {"values": listed[:self.max_options], "more": f"{len(listed) - self.max_options} others: use search to narrow the list."}
        return listed

    async def tool_list_extensions(self, search=""):
        words, out = str(search or "").lower().split(), {"on": {}, "off": {}}
        for p in self.host.manifest(admin=True)["plugins"]:
            about = f"{p['name']}: {p['description']}"
            if all(word in f"{p['id']} {about}".lower() for word in words):
                out["on" if p["enabled"] else "off"][p["id"]] = (about if words else p["name"]) + (f" (status: {p['status']})" if p["status"] else "")
        if not any(out.values()):
            raise LookupError("Nothing matches. Call list_extensions without a search for every name.")
        return out

    async def tool_get_extension(self, id):
        p = self._extension(id)
        return {"id": p["id"], "name": p["name"], "does": p["description"], "on": p["enabled"], "status": p["status"],
                "settings": [brief(f) for f in p.get("settings") or []], "values": p.get("config") or {}, "secrets_set": p.get("secrets_set") or []}

    def _ran(self, out, done):
        if out["errors"]:
            raise RuntimeError(" / ".join(out["errors"]))
        return done + (" Steps that only run on a screen (page change, sound on the screen) were skipped." if out.get("client") else "")

    async def tool_press_button(self, id, gesture="tap"):
        widget = deck.find(self.host.deck, id)
        if not widget:
            raise LookupError(f"No widget has the id {id}. Call get_deck for the current ones.")
        key = PRESSES.get(gesture, "actions")
        key = key if widget.get(key) else "actions"
        if not widget.get(key) or widget.get("review"):
            raise LookupError("This widget runs nothing on a press.")
        if widget.get({"holdActions": "holdConfirm", "doubleActions": "doubleConfirm"}.get(key, "confirm")) == "pin":
            raise PermissionError("This key asks for the owner's PIN: only they can press it.")
        if gesture == "tap" and widget.get("cycle"):
            self.host.advance(widget)
        with aimed(self.host, widget):
            return self._ran(await self.host.run(widget[key]), f"Pressed {widget.get('label') or id}.")

    async def tool_set_slider(self, id, percent):
        widget = where(self.host.deck, id)[1]
        if widget.get("control") not in self.host.controls or widget.get("review"):
            raise LookupError("This widget is not a working slider.")
        with aimed(self.host, widget):
            await self.host.set_control(deck.with_others(self.host.deck, id, widget), float(percent) / 100)
        return f"Set to {round(float(percent))} %."

    async def tool_set_variable(self, name, value):
        name = str(name).strip()
        if not re.fullmatch(r"\w{1,40}", name) or not isinstance(value, (str, int, float, bool)):
            raise ValueError("A variable has a name of letters, digits and underscores, and a text, number or true/false value.")
        self.host.set_var(name, value)
        return f"vars.{name} is now {value!r}."

    async def tool_show_message(self, title, body="", sticky=False, page=None):
        title = str(title or "").strip()
        if not title:
            raise ValueError("A message needs a title.")
        self.notify(title[:120], str(body or "")[:500], sticky=bool(sticky), page=page_of(self.host.deck, page)["id"] if page else None)
        return "Shown."

    def _exists(self, kind, name):
        # A server only starts an extension once a page uses it: until then its actions are in the list, not in the registry.
        return name in getattr(self.host, kind) or any(name == x["id"] for p in self._catalog() for x in p[kind])

    def _known(self, actions):
        if not isinstance(actions, list) or not all(isinstance(a, dict) for a in actions):
            raise ValueError('Actions are a list of objects such as {"do": "media.toggle"}.')
        for a in deck.walk(actions):
            if not self._exists("actions", a.get("do")):
                raise LookupError(f"No action is called {a.get('do')}. Call list_actions. Its extension may be off: see list_extensions.")

    async def tool_run_actions(self, actions):
        self._known(actions)
        return self._ran(await self.host.run(actions), "Done.")

    def _save(self, cfg):
        # Twenty live decks weigh megabytes, their compressed text a few hundred kB.
        steps = [*(self.undone[-19:] if self.host.deck is self.saved else []), zlib.compress(json.dumps(self.host.deck).encode())]
        self.host.set_deck(cfg)
        self.undone = steps
        self.saved = self.host.deck

    def _sizes(self, widgets):
        sizes = {k: v[:2] for k, v in CORE.items()}
        if any(w.get("type") not in sizes for w in tiles.of({"widgets": widgets})):
            sizes.update({w["type"]: (w.get("w", 4), w.get("h", 2)) for p in self._catalog() for w in p["widgets"]})
        return sizes

    def _living(self, widget, before):
        """What makes a widget change with the state. A mistake there shows nowhere: the condition only stays false."""
        def new(key):
            return widget[key] if widget.get(key) and widget[key] != before.get(key) else None

        if (shown := new("showWhen")) and not well_formed(shown):
            raise ValueError("showWhen is a condition: " + CONDITION)
        if (clicks := new("clickWhen")) and not well_formed(clicks):
            raise ValueError("clickWhen is a condition: " + CONDITION)
        if new("giveTo") and widget["giveTo"] not in ("left", "right", "above", "below"):
            raise ValueError("giveTo is left, right, above or below.")
        looks, rules = new("looks") or [], new("rules") or []
        if not isinstance(looks, list) or not all(well_formed(x) and "conds" in x and isinstance(x.get("style"), dict) and x["style"] and not set(x["style"]) - STYLE for x in looks):
            raise ValueError('looks are a list of {"name": "Hot", "conds": [{"path": "system.gpu_temp", "op": ">=", "value": 85}], "style": {"bg": "#2a1618"}}. '
                             f"A style takes {', '.join(sorted(STYLE))}.")
        if not isinstance(rules, list) or not all(isinstance(x, dict) and (widget.get("cycle") or well_formed(x)) for x in rules):
            raise ValueError('rules are a list of {"name": "Muted", "conds": [{"path": "discord.mute", "op": "true"}], "icon": "mic-off", "active": true}. Ops: ' + ", ".join(OPS))
        for part in (widget, *(x["style"] for x in looks), *rules):
            for key in COLOURS:
                value = part.get(key)
                if value and value != before.get(key) and not safe_color(value):
                    raise ValueError(f"{key} is a colour such as #1c3f6e.")
        if isinstance(palette := new("palette"), list) and not all(map(safe_color, palette)):
            raise ValueError("palette is one of " + ", ".join(PALETTES) + ", or a list of colours.")
        for key, shape in (("colors", '{"name": "Steam", "color": "#5794f2"}'), ("steps", '{"value": 80, "color": "#eb6263"}')):
            rows = new(key) or []
            if not isinstance(rows, list) or not all(isinstance(x, dict) and safe_color(x.get("color")) for x in rows):
                raise ValueError(f"{key} is a list of {shape}.")

    def _checked(self, widget, sizes, old, inside=False):
        """The widget as the deck keeps it, or an error that says what to fix. `old` holds the widgets it may come from, by id."""
        if not isinstance(widget, dict):
            raise ValueError("A widget is an object with a type and its fields.")
        kind, wid = widget.get("type"), widget.get("id")
        before = old.pop(wid, None) if isinstance(wid, str) else None
        if kind not in sizes and not before:
            raise LookupError(f"No widget type is called {kind}. Call list_widget_types. Its extension may be off: see list_extensions.")
        if inside and kind == tiles.STACK:
            raise ValueError("A stack can't hold another stack.")
        widget = {**widget, "id": wid if before else deck.new_id()}
        before = before or {}
        # Only what changes is checked: a key of an extension that is off can still be renamed or moved.
        new = {k for k, v in widget.items() if v != before.get(k)}
        for key in new & set(PRESSES.values()):
            self._known(widget[key])
        held = widget.get("holdSlider") if "holdSlider" in new else None
        moved = kind == "slider" and (not before or "control" in new)
        for control in ([widget.get("control")] if moved else []) + ([held.get("control") if isinstance(held, dict) else held] if held else []):
            if not self._exists("controls", control):
                raise LookupError(f"No control is called {control}. list_actions marks the ones a slider can drive.")
        self._living(widget, before)
        if kind == "html":
            if widget.get("html") == FOLDED:
                if "html" not in before:
                    raise ValueError("Send the code of this widget in full, or the id it has now.")
                widget["html"] = before["html"]
            same = "html" in before and before["html"] == widget.get("html")
            kept = before if same else {"shared": True, **({"denied": before["denied"]} if "denied" in before else {})}
            widget = {**{k: v for k, v in widget.items() if k not in TRUST}, **{k: kept[k] for k in TRUST if k in kept}}
        if kind == tiles.STACK:
            kids = widget.get("children")
            if not isinstance(kids, list) or not kids:
                raise ValueError("A stack needs children: a list of widgets without x, y, w and h.")
            widget["children"] = [self._checked(child, sizes, old, inside=True) for child in kids]
        owner = widget.get("control") if kind == "slider" else next((a.get("do") for a in widget.get("actions") or []), "") if kind == "button" else kind
        owner = self.host.plugins.get(str(owner).split(".")[0])
        return {**widget, **({"requires": owner.id} if owner and not owner.builtin and "requires" not in widget else {})}

    def _notes(self, page, widgets):
        """What works but may not do what was meant."""
        notes, state = [], self.host.visible(self.host.state, "view")

        def missing(path):
            node, parts = state, path.split(".")
            for i, part in enumerate(parts):
                if not isinstance(node, dict):
                    return node is not None and not isinstance(node, list)
                if part not in node:
                    # An extension nothing used so far has not published yet.
                    return i > 0 or part.split("_")[0] not in self.host.plugins
                node = node[part]
            return False

        paths = sorted({p for p in read_paths(widgets) if p.split(".")[0] not in ("vars", "run", "loop", "flow", "states") and missing(p)})
        if paths:
            notes.append(f"Nothing is at {', '.join(paths[:10])} right now. Check the spelling with get_state, unless the value only exists at times.")
        for w in tiles.of({"widgets": widgets}):
            if w["type"] == "html":
                notes += html_notes(w)
        for w in widgets:
            name = w.get("label") or w["type"]
            if w["type"] == tiles.STACK and w.get("mode") == "first" and w["children"][-1].get("showWhen"):
                notes.append(f"The last child of the stack at x {w['x']}, y {w['y']} has a showWhen: its place stays empty when no condition holds.")
            if page.get("monitor"):
                if clash({"widgets": [o for o in page["widgets"] if o is not w]}, w):
                    notes.append(f"{name} at x {w['x']}, y {w['y']} lies over another widget.")
            elif w.get("showWhen") and not any(beside(w, o) for o in page["widgets"] if o is not w):
                notes.append(f"No neighbour shares a whole edge with {name} at x {w['x']}, y {w['y']}: it leaves a hole while it is hidden.")
        return notes

    def _ready(self, widget, page, sizes, old):
        widget = self._checked(widget, sizes, old)
        kind = widget["type"]
        pixels = (lambda units: units * 64 - 8) if page.get("monitor") else int
        w, h = (int(widget.get(key, pixels(default))) for key, default in zip("wh", sizes.get(kind, (2, 2))))
        spot = {"x": int(widget["x"]), "y": int(widget["y"])} if "x" in widget and "y" in widget else free(page, w, h)
        size = "{}x{}".format(*room(page)) + (" pixels" if page.get("monitor") else "")
        if not spot:
            raise ValueError(f"No room left for a {w}x{h} widget on {page['name']} ({size}). Make it smaller, remove something or add a page.")
        if not fits(page, {**spot, "w": w, "h": h}):
            hint = free(page, w, h)
            raise ValueError(f"A {w}x{h} widget at x {spot['x']}, y {spot['y']} overlaps another one or leaves the page ({size}). "
                             + (f"x {hint['x']}, y {hint['y']} is free." if hint else "Nothing that size fits on this page."))
        return {**widget, **spot, "w": w, "h": h}

    async def tool_add_widgets(self, page, widgets, replace=False):
        if not isinstance(widgets, list) or not widgets:
            raise ValueError("widgets is a list with at least one widget.")
        cfg = self._deck()
        target, added, sizes, old, arranged = page_of(cfg, page, desktop=True), [], self._sizes(widgets), {}, False
        if replace:
            # The dials of a Stream Deck are always there, with their settings.
            widgets = [w for w in widgets if not (isinstance(w, dict) and w.get("type") == "dial")]
            old = {w["id"]: w for w in tiles.of(target)}
            target["widgets"] = [w for w in target["widgets"] if w["type"] == "dial"]
            arranged = bool(target.pop("layouts", None))
        for widget in widgets:
            added.append(self._ready(widget, target, sizes, old))
            target["widgets"].append(added[-1])
        self._save(cfg)
        placed, notes = [{k: w[k] for k in ("id", "type", "label", "x", "y", "w", "h") if k in w} for w in added], self._notes(target, added)
        if arranged:
            notes.append("Some screens had their own arrangement of this page. It is gone with the old page: tell the owner.")
        return {"added": placed, "check": notes} if notes else placed

    async def tool_update_widget(self, id, changes=None, page=None, edits=None):
        cfg = self._deck()
        home, widget, around = where(cfg, id)
        changes = {} if changes is None and (edits or page) else changes
        if not isinstance(changes, dict) or changes.get("type") not in (None, widget["type"]):
            raise ValueError("changes holds the fields to change. A widget keeps its type: remove it and add another one instead.")
        if edits:
            if widget["type"] != "html" or "html" in changes:
                raise ValueError("edits replace passages in the code of an html widget. Send them without html in changes.")
            changes = {**changes, "html": patched(str(widget.get("html") or ""), edits)}
        target = page_of(cfg, page, desktop=True) if page else home
        merged = {k: v for k, v in {**widget, **changes, "id": id}.items() if v is not None}
        if target is not home and not {"x", "y"} <= set(changes):
            merged.pop("x", None)
            merged.pop("y", None)
        if bool(target.get("monitor")) != bool(home.get("monitor")):
            # Units on one side, pixels on the other.
            merged = {k: v for k, v in merged.items() if k not in ("w", "h") or k in changes}
        sizes, old = self._sizes([merged]), {w["id"]: w for w in tiles.of({"widgets": [widget]})}
        if around is not home["widgets"]:
            if page or {"x", "y", "w", "h"} & set(changes):
                raise ValueError("This widget is inside a stack, which gives it its place. Move or resize the stack.")
            done = around[around.index(widget)] = self._checked(merged, sizes, old, inside=True)
            notes = self._notes(home, [w for w in home["widgets"] if w.get("children") is around])
        else:
            # Widgets overlap on a monitor: one that stays on its page stays under the same ones.
            at = around.index(widget) if target is home else len(target["widgets"])
            around.remove(widget)
            done = self._ready(merged, target, sizes, old)
            target["widgets"].insert(at, done)
            notes = self._notes(target, [done])
            if target.get("layouts") and {"x", "y", "w", "h"} & set(changes):
                notes.append("Some screens have their own arrangement of this page: this widget does not move there.")
        self._save(cfg)
        done = fold(done)
        return {**done, "check": notes} if notes else done

    async def tool_remove_widget(self, id):
        cfg = copy.deepcopy(self.host.deck)
        page, widget, around = where(cfg, id)
        around.remove(widget)
        self._save(cfg)
        return f"Removed from {page['name']}."

    async def tool_add_page(self, name, icon="grid"):
        cfg = copy.deepcopy(self.host.deck)
        cfg["pages"].append({"id": deck.new_id(), "name": str(name).strip()[:60] or "Page", "icon": str(icon or "grid"), "cols": 8, "rows": 5, "widgets": []})
        self._save(cfg)
        return {"id": cfg["pages"][-1]["id"], "name": cfg["pages"][-1]["name"], "size": [16, 10]}

    async def tool_update_page(self, page, name=None, icon=None, position=None):
        cfg = copy.deepcopy(self.host.deck)
        target = page_of(cfg, page)
        target.update({k: str(v).strip()[:60] for k, v in (("name", name), ("icon", icon)) if v})
        if position is not None:
            cfg["pages"].remove(target)
            cfg["pages"].insert(max(0, int(position) - 1), target)
        self._save(cfg)
        return [f"{p['name']} ({p['id']})" for p in cfg["pages"]]

    async def tool_remove_page(self, page):
        cfg = copy.deepcopy(self.host.deck)
        target = page_of(cfg, page)
        if len(cfg["pages"]) == 1:
            raise ValueError("A deck keeps at least one page.")
        cfg["pages"].remove(target)
        self._save(cfg)
        return f"Removed {target['name']} and its {len(target['widgets'])} widgets."

    def _conds(self, node):
        conds = node.get("conds") if isinstance(node, dict) else None
        if not isinstance(conds, list) or not conds or not all(isinstance(c, dict) and c.get("path") and c.get("op") in OPS for c in conds):
            raise ValueError('Conditions look like {"conds": [{"path": "system.cpu", "op": ">", "value": "80"}], "join": "and"}. Ops: ' + ", ".join(OPS))

    def _trigger(self, trigger):
        kind = trigger.get("kind") if isinstance(trigger, dict) else None
        if kind not in TRIGGERS:
            raise ValueError(f"A trigger has a kind among {', '.join(TRIGGERS)}.")
        days = trigger.get("days") or []
        if not isinstance(days, list) or not all(type(d) is int and 1 <= d <= 7 for d in days):
            raise ValueError("days is a list of numbers, 1 for Monday to 7 for Sunday.")
        if kind == "time" and not deck.HOUR.fullmatch(str(trigger.get("at"))):
            raise ValueError("A time trigger needs at, such as 18:05.")
        if kind == "interval" and not 1 <= float(trigger.get("every") or 0) <= 1440:
            raise ValueError("An interval trigger needs every, from 1 to 1440 minutes.")
        if kind == "when":
            self._conds(trigger)
        needed = {"change": "path", "keys": "keys", "click": "button"}.get(kind)
        if needed and not (isinstance(trigger.get(needed), str) and trigger[needed].strip()):
            raise ValueError(f"A {kind} trigger needs {needed}.")

    def _store(self, kind, id, fields, needed):
        cfg = copy.deepcopy(self.host.deck)
        items = cfg.setdefault(SAVED[kind], [])
        item = next((i for i in items if i["id"] == id), None) if id else {"id": deck.new_id()}
        if item is None:
            raise LookupError(f"No {kind} has the id {id}. Call get_logic for the current ones.")
        item.update({k: v for k, v in fields.items() if v is not None})
        for key in [k for k, v in fields.items() if v == {}]:
            del item[key]
        missing = [k for k in needed if not item.get(k)]
        if missing:
            raise ValueError(f"A new {kind} needs {' and '.join(missing)}.")
        if not id:
            items.append(item)
        self._save(cfg)
        return next(i for i in self.host.deck[SAVED[kind]] if i["id"] == item["id"])

    async def tool_save_sequence(self, id=None, name=None, actions=None):
        if actions is not None:
            self._known(actions)
        return self._store("sequence", id, {"name": name and str(name).strip()[:60], "actions": actions}, ("name", "actions"))

    async def tool_save_automation(self, id=None, name=None, trigger=None, actions=None, enabled=None, only=None, cooldown=None, also=None):
        if actions is not None:
            self._known(actions)
        if also is not None and not isinstance(also, list):
            raise ValueError("also is a list of triggers.")
        for start in [*([trigger] if trigger is not None else []), *(also or [])]:
            self._trigger(start)
        if only is not None:
            only = only if isinstance(only, dict) and only.get("conds") else {}
        if only:
            self._conds(only)
        return self._store("automation", id, {"name": name and str(name).strip()[:60], "trigger": trigger, "actions": actions, "only": only, "also": also,
                                              "enabled": None if enabled is None else bool(enabled),
                                              "cooldown": None if cooldown is None else max(0, float(cooldown))}, ("name", "trigger", "actions"))

    async def tool_save_profile(self, id=None, **fields):
        spec = next(spec for _, spec in TOOLS if spec["name"] == "save_profile")["inputSchema"]["properties"]
        if unknown := set(fields) - set(spec):
            raise ValueError(f"Unknown fields: {', '.join(sorted(unknown))}.")
        if fields.get("trigger") not in (None, *spec["trigger"]["enum"]):
            raise ValueError(f"trigger is one of {', '.join(spec['trigger']['enum'])}.")
        if fields.get("pages") is not None:
            fields["pages"] = [page_of(self.host.deck, p)["id"] for p in fields["pages"]]
        if fields.get("defaultPage"):
            fields["defaultPage"] = page_of(self.host.deck, fields["defaultPage"])["id"]
        if fields.get("when"):
            self._conds(fields["when"])
        return self._store("profile", id, {"trigger": None if id else "manual", **{k: v for k, v in fields.items() if v is not None}}, ("name", "pages"))

    async def tool_remove_saved(self, kind, id):
        if kind not in SAVED:
            raise ValueError(f"kind is one of {', '.join(SAVED)}.")
        cfg = copy.deepcopy(self.host.deck)
        found = next((i for i in cfg.get(SAVED[kind]) or [] if i["id"] == id), None)
        if not found:
            raise LookupError(f"No {kind} has the id {id}. Call get_logic for the current ones.")
        cfg[SAVED[kind]].remove(found)
        self._save(cfg)
        return f"Removed {found.get('name') or id}."

    async def tool_undo(self):
        if not self.undone or self.host.deck is not self.saved:
            self.undone.clear()
            raise LookupError("Nothing to undo: your changes are not the latest ones on this deck.")
        self.host.set_deck(json.loads(zlib.decompress(self.undone.pop())))
        self.saved = self.host.deck
        return f"Undone. {len(self.undone)} more to undo."

    async def tool_configure_extension(self, id, enabled=None, settings=None):
        plugin = self.host.plugins.get(id)
        if not plugin:
            raise LookupError(f"No extension has the id {id}. Call list_extensions.")
        if plugin.id == "mcp":
            raise PermissionError("Only the owner changes this extension, in DashHub.")
        if settings:
            unknown = set(settings) - {f["key"] for f in plugin.settings} if isinstance(settings, dict) else {"settings"}
            if unknown:
                raise ValueError(f"Unknown settings: {', '.join(sorted(unknown))}. get_extension gives the keys.")
            await self.host.set_config(id, settings)
        if enabled is not None:
            if plugin.id.startswith("pc-"):
                raise ValueError("This is a linked PC, not an extension: unlink it in DashHub instead.")
            await self.host.set_enabled(id, bool(enabled))
        on = self.host.enabled(plugin)
        return {"on": on, "status": plugin.status() if on else None}
