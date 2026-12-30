"""The ready-made pages and profiles people add from the editor. The first deck is made by starters.py."""
import copy
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from . import deck, starters, tiles
from ..core import i18n, logic
from ..platform.focus import app_name
from ..core.paths import bundled
from .starters import state, when

COLS, ROWS = 16, 10

BUILTIN = {"flow", "windows", "keyboard", "mouse", "sound", "system", "timer", "history", "api", "brightness"}

# Swapped in, in this order, for a widget whose extension is not installed. A kind already on the page is skipped.
FALLBACKS = (
    ("clock", {"date": False}),
    ("rings", {"metrics": ["cpu", "ram"], "design": "lines"}),
    ("graph", {"path": "system.cpu", "label": "core.cpu", "max": 100, "unit": "%"}),
    ("timer", {"mode": "down", "minutes": 25}),
    ("value", {"label": "core.uptime", "icon": "clock", "text": "{system.uptime}"}),
)


def tile(kind, x, y, w, h, **props):
    return (kind, x, y, w, h, props)


def opt(primary, alternative):
    return ("opt", primary, alternative)


def first_of(*slots):
    return slots[0] if len(slots) == 1 else opt(slots[0], first_of(*slots[1:]))


def each(box, *kinds):
    return [tile(kind, *box) for kind in kinds]


def key(x, y, w, h, action, label, icon, *, active=None, icon_on=None, label_on=None, **args):
    props = {"label": label, "icon": icon, "iconSize": "l", "actions": [{"do": action, **args}]}
    if active:
        props["rules"] = [{"name": label, "conds": [{"path": active, "op": "true"}], "active": True,
                           **({"icon": icon_on} if icon_on else {}), **({"label": label_on} if label_on else {})}]
    return tile("button", x, y, w, h, **props)


# Only keys every layout can send: no punctuation, which Windows can't press by name, and no digit, which needs Shift on AZERTY.
# Unless `mac` says otherwise, ctrl is cmd on macOS.
def hot(keys, mac=None):
    return {"do": "keyboard.hotkey", "keys": (mac or keys.replace("ctrl", "cmd")) if sys.platform == "darwin" else keys}


def press(x, y, w, h, label, icon, keys, mac=None, hold=False, **props):
    shortcut = [hot(keys, mac)]
    return tile("button", x, y, w, h, label=label, icon=icon, iconSize="l",
                actions=[] if hold else shortcut, **({"holdActions": shortcut} if hold else {}), **props)


def slider(x, y, w, h, control, label, icon, **props):
    return tile("slider", x, y, w, h, control=control, label=label, icon=icon, **props)


def volume(x, y, w, h, **props):
    return slider(x, y, w, h, "windows.volume", "core.pc_sound", "volume", **props)


def brightness(x, y, w, h, **props):
    return slider(x, y, w, h, "brightness.level", "core.brightness_short", "sun", display="all", **props)


def report(x, y, w, h, name, kind="activity.summary"):
    return tile(kind, x, y, w, h, report=name)


def pc_mic(x, y, w, h):
    return key(x, y, w, h, "windows.mic_mute", "core.mic", "mic", active="windows.mic_muted", icon_on="mic-off")


def pc_mute(x, y, w, h):
    return key(x, y, w, h, "windows.mute", "core.pc_sound", "volume", active="windows.muted", icon_on="volume-off")


def plain_mic(x, y, w, h):
    return opt(key(x, y, w, h, "discord.mute", "core.mic", "mic", active="discord.mute", icon_on="mic-off"), pc_mic(x, y, w, h))


def record(x, y, w, h, studio="obs"):
    return key(x, y, w, h, f"{studio}.record", "core.starter_start_record", "record", mode="toggle",
               active=f"{studio}.recording", icon_on="stop", label_on="core.starter_stop_record")


def go_live(x, y, w, h, studio="obs"):
    return key(x, y, w, h, f"{studio}.stream", "core.starter_start_live", "broadcast", mode="toggle",
               active=f"{studio}.streaming", icon_on="stop", label_on="core.starter_stop_live")


def music(x, y, w, h, design, **props):
    spotify = {"controls": ["shuffle", "repeat", "like"], **props} if w >= 6 and design not in ("bar", "minimal") else props
    return opt(tile("spotify.player", x, y, w, h, design=design, **spotify), tile("media.player", x, y, w, h, design=design, **props))


def stat(x, y, w, h, text, label, icon):
    return tile("value", x, y, w, h, text=text, label=label, icon=icon)


# Colours of a page: the tint of a whole tile (looks), then the fill of its one main key (bg).
# White text on Discord's own #5865f2 is too light for the deck, which then writes in black: this is the shade of a pressed button there.
RED, AMBER, NIGHT = "#2a1618", "#2a2212", "#000000"
LIVE, DISCORD, GAME, WORK, CREATE = "#b3202c", "#4752c4", "#1f7a4d", "#1f5fa8", "#7a3fb0"


def either(*conds):
    return {"join": "or", "conds": list(conds)}


def look(name, *conds, join="and", **style):
    return {"name": name, "join": join, "conds": list(conds), "style": style}


def _hinted(label, hint):
    return {"labels": [{"text": label}, {"text": hint, "pos": "bottom", "size": "s"}]} if hint else {}


def button(x, y, w, h, label, icon, *actions, hint=None, hold=(), rules=(), **props):
    return tile("button", x, y, w, h, label=label, icon=icon, iconSize="l", actions=list(actions),
                **({"holdActions": list(hold)} if hold else {}), **({"rules": list(rules)} if rules else {}), **_hinted(label, hint), **props)


def held(slot, *actions, hint=None, **props):
    """The same button with a second job on a long press."""
    if slot[0] == "opt":
        return opt(held(slot[1], *actions, hint=hint, **props), held(slot[2], *actions, hint=hint, **props))
    return (*slot[:5], {**slot[5], "holdActions": list(actions), **_hinted(slot[5]["label"], hint), **props})


def kid(kind, show=None, /, **props):
    """A widget of a stack, which gives it its place. `show` is the condition that brings it up."""
    return tile(kind, 0, 0, 0, 0, **props, **({"showWhen": show} if show else {}))


def stack(x, y, w, h, *kids, mode="first", **props):
    return tile("stack", x, y, w, h, mode=mode, children=list(kids), **props)


def sound_key(x, y, w, h):
    return button(x, y, w, h, "core.pc_sound", "volume", {"do": "windows.mute"}, rules=[state("core.pc_sound", when("windows.muted"), icon="volume-off")],
                  holdSlider={"control": "windows.volume", "direction": "h"})


# A Discord key works while Discord is connected. Before that, and once it is closed, the same tile is a key of the PC.
def _with_discord(x, y, w, h, props, other):
    return stack(x, y, w, h, kid("button", when("discord.status", "==", "ready"), **props), kid(other[0], **other[5]))


def discord_mic(x, y, w, h, hold="level"):
    more = {"hold": [{"do": "discord.deafen"}]} if hold == "deafen" else {"holdSlider": {"control": "discord.input", "direction": "h"}}
    return _with_discord(x, y, w, h, button(x, y, w, h, "core.mic", "mic", {"do": "discord.mute"}, **more, rules=[
        state("discord.deafened", when("discord.deaf"), icon="headphones-off"), state("discord.mic_muted", when("discord.mute"), icon="mic-off")])[5], pc_mic(x, y, w, h))


def discord_deafen(x, y, w, h, other=None):
    return _with_discord(x, y, w, h, button(
        x, y, w, h, "core.headset", "headphones", {"do": "discord.deafen"}, holdSlider={"control": "discord.output", "direction": "h"},
        rules=[state("discord.deafened", when("discord.deaf"), icon="headphones-off")])[5], other or sound_key(x, y, w, h))


# A tap starts and only a long press stops, so a slip of the thumb never ends a stream or a recording.
def _studio_key(x, y, w, h, label, icon, action, running, time, **props):
    start = {"do": "flow.if", "branches": [{"join": "and", "conds": [when(running)], "then": []}], "else": [{"do": action, "mode": "start"}]}
    return button(x, y, w, h, label, icon, start, hold=[{"do": action, "mode": "stop"}],
                  # Nothing to confirm while it runs: the tap does nothing then.
                  rules=[state("core.hold_to_stop", when(running), icon="stop", color=LIVE, label2=time, confirm="none")],
                  labels=[{"text": label}, {"text": "", "pos": "bottom", "size": "l" if h > 3 else "m"}], **props)


def rec_key(x, y, w, h, studio="obs", **props):
    return _studio_key(x, y, w, h, "core.starter_start_record", "record", f"{studio}.record", f"{studio}.recording", f"{{{studio}_time.record}}", **props)


def live_key(x, y, w, h, studio="obs", **props):
    return _studio_key(x, y, w, h, "core.starter_start_live", "broadcast", f"{studio}.stream", f"{studio}.streaming", f"{{{studio}_time.stream}}",
                       confirm="tap", **props)


def replay_key(x, y, w, h, studio="obs"):
    """Saves the replay of the studio, or starts its buffer."""
    replay = [{"join": "and", "conds": [when(f"{studio}.replay")], "then": [{"do": f"{studio}.save_replay"}]}]
    return button(x, y, w, h, "core.starter_replay_buffer", "repeat", {"do": "flow.if", "branches": replay, "else": [{"do": f"{studio}.replay", "mode": "start"}]},
                  hold=[{"do": f"{studio}.replay", "mode": "stop"}],
                  rules=[state("core.starter_save_replay", when(f"{studio}.replay"), icon="download", color=GAME)])


def clip_key(x, y, w, h, studio="obs", other=None):
    """Saves a clip with the Clips extension when it is on, else the replay of the studio. Without either it is the key of the Xbox Game Bar, or a screenshot."""
    own = button(x, y, w, h, "clips.short_save", "download", {"do": "clips.save", "seconds": ""}, hold=[{"do": "clips.record", "mode": "toggle"}])
    bar = button(x, y, w, h, "core.save_last_30_s", "download", hot("win+alt+g"), hold=[hot("win+alt+r")]) if sys.platform == "win32" else \
        button(x, y, w, h, "core.screenshot", "camera", {"do": "windows.capture"})
    return opt(own, opt(replay_key(x, y, w, h, studio), other or bar))


# macOS can't set the volume of one app.
def app_mixer(x, y, w, h):
    return music(x, y, w, h, "classic") if sys.platform == "darwin" else tile("windows.mixer", x, y, w, h)


def screenshot(x, y, w, h):
    return button(x, y, w, h, "core.screenshot", "camera", {"do": "windows.capture"}, hold=[{"do": "windows.explorer"}])


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    hint: str
    icon: str
    slots: tuple = ()
    kit: object = None
    primary: str = None  # extension the page is about; it is offered only when that one is installed


def kit_page(id, name, hint, icon, build, primary=None):
    return Template(id, name, hint, icon, kit=build, primary=primary)


# ---- The day, the office and the evening ----

EVENING = [look("core.tpl_nightstand", when("clock.minute", ">=", 1320), when("clock.minute", "<", 420), join="or", bg=NIGHT, textColor="#c9743a")]
IN_CALL = when("meetings.in_call")
RAIN_SOON = either(*(when(f"weather.soon.{i}.mm", ">=", 0.1) for i in range(8)))
MAC = sys.platform == "darwin"


def branch(*actions, cond):
    return {**(cond if "conds" in cond else {"join": "and", "conds": [cond]}), "then": list(actions)}


def app_is(name):
    return when("presentation.app", "==", name)


# Only PowerPoint and Keynote say that a show runs. With Google Slides and PDFs the hold always ends it.
SHOW, BLIND = when("presentation.slide"), either(app_is("google"), app_is("pdf"))
KEYNOTE = [branch(hot("alt+cmd+p", "alt+cmd+p"), cond=app_is("keynote"))] if MAC else []
# Adobe only lists Ctrl+L for Windows.
PDF = [] if MAC else [branch(hot("ctrl+l"), cond=app_is("pdf"))]
START = {"do": "flow.if", "branches": [branch(cond=SHOW), branch(hot("ctrl+f5", "cmd+shift+enter"), cond=app_is("google")), *PDF, *KEYNOTE],
         "else": [hot("f5", "cmd+shift+enter")]}
END = {"do": "flow.if", "branches": [branch(hot("esc"), cond=either(SHOW, *BLIND["conds"])), *KEYNOTE], "else": [hot("shift+f5", "cmd+enter")]}
LASER = {"do": "flow.if", "branches": [branch(hot("l"), cond=app_is("google")), branch(cond=either(app_is("pdf"), app_is("keynote")))], "else": [hot("ctrl+l")]}
SCREEN_OFF = {"hold": [{"do": "windows.sleep"}], "hint": "core.hold_to_sleep", "holdTime": 1}


DAY_PAGES = (
    kit_page("home", "core.tpl_home", "core.tpl_home_hint", "home", lambda k: k.home()),
    kit_page("my_apps", "core.tpl_my_apps", "core.tpl_my_apps_hint", "app", lambda k: k.my_apps()),
    # At most six large tiles each: the pages of the simple profiles.
    kit_page("calm_home", "core.tpl_calm_home", "core.tpl_calm_home_hint", "home", lambda k: k.calm_home()),
    kit_page("calm_apps", "core.tpl_my_apps", "core.tpl_my_apps_hint", "app", lambda k: k.calm_apps()),
    kit_page("calm_day", "core.tpl_calm_day", "core.tpl_calm_day_hint", "calendar", lambda k: k.calm_day()),
    kit_page("calm_agents", "core.tpl_agents", "core.tpl_calm_agents_hint", "bot", lambda k: k.calm_agents(), primary="agents"),
    kit_page("calm_controls", "core.tpl_calm_controls", "core.tpl_calm_controls_hint", "sliders", lambda k: k.calm_controls()),
    kit_page("calm_music", "core.tpl_calm_music", "core.tpl_calm_music_hint", "music", lambda k: k.calm_music()),
    Template("calm_lyrics", "core.tpl_calm_lyrics", "core.tpl_calm_lyrics_hint", "type", (
        tile("media.lyrics", 0, 0, 16, 8, style="fill", textSize="xl"), music(0, 8, 16, 2, "bar"))),
    kit_page("calm_focus", "core.tpl_calm_focus", "core.tpl_calm_focus_hint", "timer", lambda k: k.calm_focus()),
    Template("calm_play", "core.tpl_calm_play", "core.tpl_calm_play_hint", "gamepad", (
        tile("games.library", 0, 0, 16, 6, count=8, layout="shelf"),
        discord_mic(0, 6, 4, 4), discord_deafen(4, 6, 4, 4), clip_key(8, 6, 4, 4), volume(12, 6, 4, 4, design="rail", direction="v"),
    ), primary="games"),
    Template("morning", "core.tpl_morning", "core.tpl_morning_hint", "sun", (
        tile("clock", 0, 0, 6, 4), tile("weather.hours", 6, 0, 10, 4),
        opt(tile("calendar.agenda", 0, 4, 5, 6), stack(0, 4, 5, 6, kid("weather.days", when("weather.city")), kid("notes.list"))),
        tile("reminders.list", 5, 4, 6, 6), music(11, 4, 5, 6, "cover"),
    )),
    Template("at_a_glance", "core.tpl_at_a_glance", "core.tpl_at_a_glance_hint", "monitor", (
        tile("clock", 0, 0, 8, 4), stack(8, 0, 8, 4, kid("weather.now", when("weather.city"), textSize="l"), kid("calendar.next", textSize="l"), kid("reminders.list"),
                                         mode="rotate", every=12),
        tile("notifications.list", 0, 4, 8, 6),
        stack(8, 4, 8, 6, kid("meetings.controls", IN_CALL), kid("spotify.player", when("spotify.playing"), design="ambient"),
              kid("media.player", when("media.playing"), design="ambient"),
              kid("rings", metrics=["cpu", "ram", "gpu", "disk"], design="large")),
    )),
    Template("agenda", "core.tpl_agenda", "core.tpl_agenda_hint", "calendar", (
        tile("calendar.agenda", 0, 0, 9, 10, textSize="l"), tile("calendar.month", 9, 0, 7, 6), tile("reminders.list", 9, 6, 7, 4),
    )),
    Template("weather", "core.tpl_weather", "core.tpl_weather_hint", "cloud-sun", (
        tile("weather.now", 0, 0, 6, 4, textSize="l"), tile("weather.hours", 6, 0, 10, 4), tile("weather.days", 0, 4, 5, 6), tile("weather.details", 5, 4, 5, 6),
        tile("weather.sun", 10, 4, 6, 4), stack(10, 8, 6, 2, kid("weather.rain", RAIN_SOON), kid("weather.air")),
    )),
    Template("inbox", "core.tpl_inbox", "core.tpl_inbox_hint", "send", (
        tile("mail.unread", 0, 0, 6, 4), first_of(*each((0, 4, 6, 6), "slack.mentions", "calendar.agenda", "reminders.list")),
        tile("notifications.list", 6, 0, 10, 10, textSize="l"),
    )),
    Template("tasks", "core.tpl_tasks", "core.tpl_tasks_hint", "todoist", (
        tile("todoist.tasks", 0, 0, 8, 10),
        tile("todoist.next", 8, 0, 8, 3),
        tile("calendar.next", 8, 3, 8, 3),
        tile("pomodoro", 8, 6, 8, 4),
    )),
    Template("meetings", "core.tpl_meetings", "core.tpl_meetings_hint", "group", (
        stack(0, 0, 10, 6, kid("meetings.controls", IN_CALL, app="auto"), kid("calendar.agenda"), kid("reminders.list")), tile("clock", 10, 0, 6, 3, date=False),
        stack(10, 3, 6, 7, kid("notes.list", IN_CALL, show="note", list="core.list_meeting", textSize="l"), kid("slack.mentions"), kid("notifications.list")),
        button(0, 6, 5, 4, "core.pc_microphone", "mic", {"do": "windows.mic_mute"}, hold=[{"do": "windows.settings", "page": "sound"}], hint="core.hold_sound_settings",
               rules=[state("discord.mic_muted", when("windows.mic_muted"), icon="mic-off", color=LIVE)]),
        volume(5, 6, 5, 4),
    ), primary="meetings"),
    Template("present", "core.tpl_present", "core.tpl_present_hint", "tv", (
        tile("presentation.remote", 0, 0, 16, 7, minutes=20, textSize="l"),
        button(0, 7, 5, 3, "core.sc_start_show", "play", START, hold=[END], hint="core.hold_this_slide", bg="#b83b1d", rules=[
            state("core.hold_to_stop", SHOW, icon="stop", color="#3a1c14", label2="{presentation.slide} / {presentation.slides}"),
            state("core.sc_start_show", *BLIND["conds"], join="or", color="#b83b1d", label2="core.hold_to_stop")]),
        button(5, 7, 3, 3, "core.sc_laser_pointer", "target", LASER), volume(8, 7, 5, 3), tile("clock", 13, 7, 3, 3, date=False),
    ), primary="presentation"),
    Template("team", "core.tpl_team", "core.tpl_team_hint", "list", (
        tile("trello.board", 0, 0, 10, 10, textSize="l"), opt(tile("calendar.next", 10, 0, 6, 3), tile("clock", 10, 0, 6, 3)),
        opt(tile("slack.mentions", 10, 3, 6, 7), tile("notifications.list", 10, 3, 6, 7)),
    )),
    Template("time_zones", "core.tpl_time_zones", "core.tpl_time_zones_hint", "globe", (
        tile("worldclock", 0, 0, 9, 10, zones=["America/Los_Angeles", "America/New_York", "Europe/London", "Asia/Dubai", "Asia/Tokyo", "Australia/Sydney"]),
        tile("clock", 9, 0, 7, 4), opt(tile("calendar.agenda", 9, 4, 7, 6), tile("reminders.list", 9, 4, 7, 6)),
    )),
    Template("news", "core.tpl_news", "core.tpl_news_hint", "note", (
        tile("rss.list", 0, 0, 10, 10, textSize="l"),
        stack(10, 0, 6, 4, kid("calendar.next", when("calendar.next")), kid("reminders.list")),
        tile("clock", 10, 4, 6, 3), tile("weather.now", 10, 7, 6, 3),
    ), primary="rss"),
    Template("study", "core.tpl_study", "core.tpl_study_hint", "note", (
        tile("pomodoro", 0, 0, 9, 6, work=45, rest=10, textSize="l"), tile("notes.list", 9, 0, 7, 6, list="core.list_to_learn"),
        opt(tile("calendar.next", 9, 6, 7, 4), tile("reminders.list", 9, 6, 7, 4)), music(0, 6, 9, 4, "classic"),
    )),
    Template("focus", "core.tpl_focus", "core.tpl_focus_hint", "timer", (
        tile("pomodoro", 0, 0, 10, 6, textSize="l"), stack(10, 0, 6, 4, kid("reminders.list", when("reminders.due_count", ">", 0), add=False), kid("clock")),
        volume(0, 6, 3, 4), music(3, 6, 7, 4, "classic"), tile("notes.list", 10, 4, 6, 6, list="core.list_for_later"),
    )),
    Template("habits", "core.tpl_habits", "core.tpl_habits_hint", "fire", (
        stack(0, 0, 11, 6, kid("habits.calendar", when("habits.list.0")), kid("clock", textSize="l")), tile("habits.today", 11, 0, 5, 6),
        *(opt(tile("habits.habit", x, 6, 4, 4), alt) for x, alt in
          ((0, tile("pomodoro", 0, 6, 4, 4)), (4, tile("timer", 4, 6, 4, 4, mode="down", minutes=10)), (8, tile("timer", 8, 6, 4, 4, mode="up")),
           (12, music(12, 6, 4, 4, "cover")))),
    )),
    Template("screen_time", "core.tpl_screen_time", "core.tpl_screen_time_hint", "pie-chart", (
        report(0, 0, 6, 3, "screen"), report(6, 0, 6, 3, "current_activity", "activity.current"),
        tile("activity.summary", 12, 0, 4, 3, report="daily_goal", goalMinutes=300),
        report(0, 3, 8, 4, "categories"), report(8, 3, 8, 4, "applications"),
        report(0, 7, 16, 3, "timeline", "activity.timeline"),
    )),
    Template("big_clock", "core.tpl_big_clock", "core.tpl_big_clock_hint", "clock", (
        tile("clock", 0, 0, 10, 10, design="analog"),
        stack(10, 0, 6, 10, kid("reminders.list", when("reminders.due_count", ">", 0)), kid("media.player", when("media.playing"), design="cover"),
              kid("weather.days")),
    )),
    Template("nightstand", "core.tpl_nightstand", "core.tpl_nightstand_hint", "moon", (
        tile("clock", 0, 0, 11, 6, textSize="xl", looks=EVENING), tile("weather.now", 11, 0, 5, 3, looks=EVENING), tile("weather.moon", 11, 3, 5, 3, looks=EVENING),
        opt(tile("calendar.next", 0, 6, 11, 4, textSize="l", looks=EVENING), tile("reminders.list", 0, 6, 11, 4, looks=EVENING)),
        button(11, 6, 5, 4, "core.screen_off", "moon", {"do": "windows.screen_off"}, looks=EVENING, **SCREEN_OFF),
    )),
    Template("wind_down", "core.tpl_wind_down", "core.tpl_wind_down_hint", "moon", (
        tile("clock", 0, 0, 8, 6, design="words"), stack(8, 0, 8, 3, kid("weather.sun", when("weather.is_day")), kid("weather.moon")), music(8, 3, 8, 3, "classic"),
        brightness(0, 6, 6, 4, design="glass", direction="h"), volume(6, 6, 6, 4, design="glass", direction="h"),
        button(12, 6, 4, 4, "core.screen_off", "moon", {"do": "windows.screen_off"}, **SCREEN_OFF),
    )),
)


# ---- Games, Discord and the PC ----

IN_VOICE, LIVE_GAME = when("discord.channel"), when("gamestate.live")
CS2 = {"join": "and", "conds": [LIVE_GAME, when("gamestate.game", "==", "cs2")]}
BOMB = look("core.game_bomb_planted", when("gamestate.bomb", "==", "planted"), bg=RED)
LOW_HEALTH = look("gamestate.health", when("gamestate.health_percent", "<=", 25), when("gamestate.alive"), bg="#6b1a22")
HOT_GPU = look("core.gpu_temperature", when("system.gpu_temp", ">=", 85), bg=RED)
PING, LOSS = ({"target": "1.1.1.1", "label": f"network.{name}"} for name in ("ping", "packet_loss"))
# macOS has no volume per app, so the player takes that place there.
MIXER = kid("media.player", design="classic") if sys.platform == "darwin" else kid("windows.mixer")


# On the pages that already have a screenshot key, off Windows.
def way_out(x, y, w, h):
    return None if sys.platform == "win32" else key(x, y, w, h, "windows.desktop", "core.desktop", "monitor")


def game_clip(x, y, w, h):
    """The clip key, with the second job of the Game Bar written on it."""
    bar = button(x, y, w, h, "core.save_last_30_s", "download", hot("win+alt+g"), hold=[hot("win+alt+r")], hint="core.hold_record")
    return clip_key(x, y, w, h, other=way_out(x, y, w, h) or bar)


# Without OBS the page records with the Xbox Game Bar, which only Windows has.
def bar_record(x, y, w, h):
    return button(x, y, w, h, "obs.recording", "record", hot("win+alt+r")) if sys.platform == "win32" else rec_key(x, y, w, h)


def in_call(x, y, w, h, *otherwise, **voice):
    """Who is talking while you are in a call, something else the rest of the time."""
    return stack(x, y, w, h, kid("discord.voice", IN_VOICE, **{"design": "faces", "names": True, **voice}), *otherwise)


def score(first, second, *conds):
    return kid("value", {"join": "and", "conds": [*CS2["conds"], *conds]}, text=f"{{gamestate.score_{first}}} : {{gamestate.score_{second}}}",
               label="core.game_score", icon="flag", looks=[BOMB])


def leave_key(x, y, w, h):
    return button(x, y, w, h, "core.sc_open_discord", "discord", {"do": "windows.open", "target": "discord://-/channels/@me"}, hold=[{"do": "discord.leave"}],
                  rules=[state("core.hold_to_leave", IN_VOICE, icon="phone-off", active=False)])


# Discord only hears these with its window in front. When it is closed, no key is sent anywhere.
def in_discord(keys):
    return [{"do": "windows.window_focus", "process": "discord", "again": "", "then": [hot(keys)]}]


def sound_settings(x, y, w, h):
    return held(pc_mute(x, y, w, h), {"do": "windows.settings", "page": "sound"}, hint="core.hold_sound_settings")


def ping(x, y, w, h):
    return tile("network.latency", x, y, w, h, **PING)


def loss(x, y, w, h):
    return tile("network.loss", x, y, w, h, **LOSS)


def lock_key(x, y, w, h):
    return held(key(x, y, w, h, "windows.lock", "core.lock", "lock"), {"do": "windows.sleep"}, hint="core.hold_to_sleep", holdTime=1)


GAME_PAGES = (
    Template("game_hud", "core.tpl_game_hud", "core.tpl_game_hud_hint", "gamepad", (
        tile("rings", 0, 0, 8, 4, metrics=["cpu", "gpu", "vram", "ram"], design="large", looks=[HOT_GPU]),
        in_call(8, 0, 8, 5, kid("gamestate.hud", LIVE_GAME, looks=[LOW_HEALTH]), kid("games.continue")),
        discord_mic(0, 4, 4, 3), discord_deafen(4, 4, 4, 3, other=screenshot(4, 4, 4, 3)), game_clip(0, 7, 4, 3), volume(4, 7, 4, 3, direction="h"), app_mixer(8, 5, 8, 5),
    )),
    Template("game_library", "core.tpl_game_library", "core.tpl_game_library_hint", "steam", (
        tile("games.library", 0, 0, 10, 10, count=24), tile("games.continue", 10, 0, 6, 5),
        opt(tile("steam.friends", 10, 5, 6, 5), tile("games.random", 10, 5, 6, 5)),
    )),
    Template("discord_voice", "core.tpl_discord_voice", "core.tpl_discord_voice_hint", "discord", (
        in_call(0, 0, 11, 6, kid("discord.lobby")), music(11, 0, 5, 6, "cover"),
        button(0, 6, 4, 4, "core.mic", "mic", {"do": "discord.mute"}, hold=[{"do": "discord.ptt"}], hint="core.hold_push_to_talk", bg=DISCORD,
               rules=[state("core.no_talk_key", when("discord.ptt_nokey"), icon="alert", color=LIVE, label2="core.hold_voice_activity"),
                      state("discord.deafened", when("discord.deaf"), icon="headphones-off"), state("discord.mic_muted", when("discord.mute"), icon="mic-off"),
                      state("discord.push_to_talk", when("discord.ptt"), icon="keyboard", label2="core.hold_voice_activity", active=False)]),
        discord_deafen(4, 6, 4, 4), leave_key(8, 6, 4, 4),
        slider(12, 6, 4, 2, "discord.output", "core.discord", "headphones", direction="h"), slider(12, 8, 4, 2, "discord.input", "core.mic", "mic", direction="h"),
    ), primary="discord"),
    Template("party", "core.tpl_party", "core.tpl_party_hint", "group", (
        in_call(0, 0, 9, 6, kid("games.library", shuffle=True, count=12)),
        stack(9, 0, 7, 5, kid("discord.soundboard", IN_VOICE), kid("games.random")),
        discord_mic(0, 6, 3, 4), discord_deafen(3, 6, 3, 4),
        opt(leave_key(6, 6, 3, 4), key(6, 6, 3, 4, "windows.capture", "core.screenshot", "camera")),
        music(9, 5, 7, 5, "classic"),
    ), primary="discord"),
    Template("discord_call", "core.tpl_discord_call", "core.tpl_discord_call_hint", "video", (
        in_call(0, 0, 8, 6, kid("discord.lobby")), stack(8, 0, 8, 6, kid("discord.soundboard", IN_VOICE), kid("soundboard.board")),
        key(0, 6, 4, 4, "discord.screenshare", "discord.share_screen", "monitor", active="discord.sharing"),
        key(4, 6, 4, 4, "discord.camera", "discord.camera", "webcam", active="discord.camera"),
        discord_mic(8, 6, 4, 4), discord_deafen(12, 6, 4, 4),
    ), primary="discord"),
    Template("soundboard", "soundboard.board", "core.tpl_soundboard_hint", "megaphone", (
        tile("soundboard.board", 0, 0, 16, 6),
        key(0, 6, 4, 4, "soundboard.stop", "soundboard.stop_sounds", "stop", active="soundboard.busy"),
        discord_mic(4, 6, 4, 4), music(8, 6, 8, 4, "classic"),
    ), primary="soundboard"),
    Template("match", "core.tpl_match", "core.tpl_match_hint", "target", (
        stack(0, 0, 8, 4, kid("gamestate.hud", LIVE_GAME, textSize="l", looks=[LOW_HEALTH]), kid("games.continue")),
        stack(0, 4, 4, 2, score("t", "ct", when("gamestate.team", "==", "T")), score("ct", "t"),
              kid("value", LIVE_GAME, text="{gamestate.level}", label="core.game_level", icon="star"), kid("network.latency", **PING)),
        stack(4, 4, 4, 2, kid("value", CS2, text="{gamestate.round_kills}", label="core.game_round_kills", icon="target"),
              kid("value", LIVE_GAME, text="{gamestate.last_hits}", label="core.game_last_hits", icon="target"), kid("gamestate.hud")),
        in_call(8, 0, 8, 6, MIXER), discord_mic(0, 6, 4, 4), discord_deafen(4, 6, 4, 4), game_clip(8, 6, 8, 4),
    )),
    Template("clips", "core.tpl_clips", "core.tpl_clips_hint", "scissors", (
        game_clip(0, 0, 8, 6), opt(rec_key(8, 0, 4, 4), bar_record(8, 0, 4, 4)), key(12, 0, 4, 4, "windows.capture", "core.screenshot", "camera"),
        opt(tile("obs.events", 8, 4, 8, 6), app_mixer(8, 4, 8, 6)), discord_mic(0, 6, 4, 4), discord_deafen(4, 6, 4, 4),
    )),
    Template("performance", "core.tpl_performance", "core.tpl_performance_hint", "speed", (
        tile("rings", 0, 0, 12, 4, metrics=["cpu", "gpu", "ram", "vram"], design="large"),
        stack(12, 0, 4, 2, kid("value", when("system.gpu_temp", ">", 0), text="{system.gpu_temp} °C", label="core.gpu", icon="thermometer",
                               looks=[HOT_GPU]),
              kid("network.loss", **LOSS)),
        stack(12, 2, 4, 2, kid("value", when("system.cpu_temp", ">", 0), text="{system.cpu_temp} °C", label="core.cpu", icon="thermometer",
                               looks=[look("core.cpu_temperature", when("system.cpu_temp", ">=", 90), bg=RED)]),
              kid("value", text="{system.processes}", label="core.processes", icon="app")),
        tile("system.top", 0, 4, 6, 6, rows=5), tile("graph", 6, 4, 6, 3, path="system.gpu", label="core.gpu", max=100, unit="%"),
        tile("graph", 6, 7, 6, 3, path="system.cpu", label="core.cpu", max=100, unit="%"),
        ping(12, 4, 4, 2), stat(12, 6, 4, 2, "{system.uptime}", "core.uptime", "clock"),
        key(12, 8, 4, 2, "windows.task_manager", "core.task_manager_2", "cpu"),
    )),
    Template("gaming_stats", "core.tpl_gaming_stats", "core.tpl_gaming_stats_hint", "trophy", (
        tile("activity.summary", 0, 0, 6, 4, report="gaming_limit", goalMinutes=120), report(6, 0, 10, 2, "current_game", "activity.current"),
        report(6, 2, 5, 2, "gaming_longest"), report(11, 2, 5, 2, "gaming_sessions"),
        tile("activity.summary", 0, 4, 8, 6, report="games", period="week"), report(8, 4, 8, 6, "gaming_history"),
    )),
    Template("what_to_play", "core.tpl_what_to_play", "core.tpl_what_to_play_hint", "gift", (
        tile("games.free", 0, 0, 6, 5), tile("games.random", 6, 0, 5, 5), tile("games.discover", 11, 0, 5, 5), tile("games.steam_store", 0, 5, 16, 5, list="specials"),
    )),
    Template("couch", "core.tpl_couch", "core.tpl_couch_hint", "sofa", (
        tile("games.continue", 0, 0, 10, 6), volume(10, 0, 3, 6, design="glass", direction="v"), tile("battery.list", 13, 0, 3, 6, design="drawing"),
        tile("games.library", 0, 6, 10, 4, layout="shelf"),
        button(10, 6, 3, 4, "Big Picture", "steam", {"do": "windows.open", "target": "steam://open/bigpicture"}, bg=GAME),
        button(13, 6, 3, 4, "core.screen_off", "moon", {"do": "windows.screen_off"}, hold=[{"do": "windows.sleep"}], hint="core.hold_to_sleep", holdTime=1),
    )),
    Template("quest_log", "core.tpl_quest_log", "core.tpl_quest_log_hint", "map-pin", (
        tile("notes.list", 0, 0, 7, 10, list="core.list_quests"),
        tile("timer", 7, 0, 5, 3, mode="down", minutes=15, label="core.timer_respawn", sound="levelup"),
        button(12, 0, 4, 3, "{vars.attempts}", "", {"do": "flow.set", "name": "attempts", "op": "add", "value": 1},
               hold=[{"do": "flow.set", "name": "attempts", "op": "set", "value": 0}],
               labels=[{"text": "{vars.attempts}", "size": "xl"}, {"text": "core.sc_attempts", "pos": "top", "size": "s"},
                       {"text": "core.hold_to_reset", "pos": "bottom", "size": "s"}], textSize="xl",
               rules=[{"name": "core.sc_attempts", "join": "and", "conds": [when("vars.attempts", "false")], "label": "0", "active": False}], bg=CREATE),
        tile("timer", 7, 3, 5, 3, mode="up", label="core.timer_run"), discord_mic(12, 3, 4, 3),
        in_call(7, 6, 9, 4, kid("media.player", design="classic")),
    )),
    Template("minecraft", "Minecraft", "core.tpl_minecraft_hint", "puzzle", (
        held(press(0, 0, 4, 4, "core.sc_coordinates", "map-pin", "f3", bg="#3d6b2b"), hot("f3+c"), hint="core.hold_copy_position"),
        press(4, 0, 4, 4, "core.sc_change_view", "eye", "f5"),
        press(0, 4, 4, 2, "core.sc_hide_interface", "eye-off", "f1"), press(4, 4, 4, 2, "core.screenshot", "camera", "f2"),
        press(0, 6, 4, 2, "core.sc_chunk_borders", "grid", "f3+g"), press(4, 6, 4, 2, "core.sc_hitboxes", "target", "f3+b"),
        press(0, 8, 4, 2, "core.sc_item_details", "info", "f3+h"), discord_mic(4, 8, 4, 2),
        tile("notes.list", 8, 0, 8, 6, list="core.list_materials"),
        in_call(8, 6, 8, 4, kid("gameservers.status", when("gameservers.total", ">", 0)), MIXER),
    )),
    Template("game_server", "gameservers.name", "core.tpl_game_server_hint", "devices", (
        tile("gameservers.status", 0, 0, 8, 6), tile("rings", 8, 0, 8, 4, metrics=["cpu", "ram", "disk"], design="large"),
        opt(tile("docker.containers", 8, 4, 8, 6), tile("system.top", 8, 4, 8, 6, sort="ram", rows=5)),
        tile("graph", 0, 6, 5, 4, path="system.net_up", label="network.upload", max=20, unit="Mb/s"),
        key(5, 6, 3, 4, "gameservers.check", "gameservers.check_now", "refresh"),
    )),
    Template("discord_chat", "core.tpl_discord_chat", "core.tpl_discord_chat_hint", "chat", (
        stack(0, 0, 10, 10, kid("discord.channel", IN_VOICE, call=True, design="cozy"), kid("discord.lobby")), in_call(10, 0, 6, 6, kid("notifications.list")),
        discord_mic(10, 6, 3, 4), discord_deafen(13, 6, 3, 4),
    ), primary="discord"),
    Template("mod_desk", "core.tpl_mod_desk", "core.tpl_mod_desk_hint", "shield", (
        tile("discord.channel", 0, 0, 10, 10, design="compact"), tile("notifications.list", 10, 0, 6, 4),
        button(10, 4, 6, 2, "core.sc_next_mention", "bell", *in_discord("ctrl+shift+alt+down"), textSize="l", bg=DISCORD),
        button(10, 6, 6, 2, "core.sc_next_unread", "arrow-down", *in_discord("alt+shift+down"), hold=in_discord("alt+shift+up"), textSize="l"),
        button(10, 8, 6, 2, "core.sc_hold_mark_read", "check", hold=in_discord("shift+esc"), textSize="l"),
    ), primary="discord"),
    Template("pc_controls", "core.tpl_pc_controls", "core.tpl_pc_controls_hint", "monitor", (
        volume(0, 0, 3, 10, design="glass", direction="v"), brightness(3, 0, 3, 10, design="glass", direction="v"), tile("windows.open_windows", 6, 0, 10, 4),
        sound_settings(6, 4, 4, 3), pc_mic(10, 4, 3, 3), screenshot(13, 4, 3, 3),
        held(key(6, 7, 5, 3, "windows.desktop", "core.desktop", "monitor"), {"do": "windows.task_manager"}, hint="core.hold_task_manager"), lock_key(11, 7, 5, 3),
    )),
    Template("sound", "core.sound", "core.tpl_sound_hint", "volume", (
        app_mixer(0, 0, 9, 6), music(0, 6, 9, 4, "classic"), volume(9, 0, 3, 10, design="glass", direction="v"),
        pc_mute(12, 0, 4, 4), pc_mic(12, 4, 4, 3), key(12, 7, 4, 3, "windows.settings", "core.sc_sound_settings", "settings", page="sound"),
    )),
    Template("laptop", "core.tpl_laptop", "core.tpl_laptop_hint", "computer", (
        brightness(0, 0, 3, 10, design="glass", direction="v"), volume(3, 0, 3, 10, design="glass", direction="v"), tile("battery.list", 6, 0, 10, 5, design="drawing"),
        button(6, 5, 5, 2, "core.pc_bluetooth", "bluetooth", {"do": "windows.radio", "kind": "bluetooth"}, confirm="tap"),
        key(11, 5, 5, 2, "windows.screen_off", "core.screen_off", "eye-off"),
        pc_mic(6, 7, 5, 3), lock_key(11, 7, 5, 3),
    )),
)


# ---- Racing ----

QUALI = either(*(when("simracing.session", "==", s) for s in ("practice", "qualifying", "hotlap", "time_attack")))
NO_RACE = when("simracing.on", "false")
LOW_FUEL = [look("simracing.fuel", when("simracing_fuel.laps", "<", 2), bg="#5c1720")]


def nothing_yet(part):
    return {"join": "and", "conds": [NO_RACE, when(f"simracing_{part}.0", "false")]}


# Before a race, one tile says that no game runs. The others are the PC of the driver until a game starts, then what they are for.
def pit(x, y, w, h, waiting, *racing):
    return stack(x, y, w, h, waiting, *racing)


def idle_music(show=NO_RACE):
    return opt(kid("spotify.player", show, design="ambient"), kid("media.player", show, design="ambient"))


def idle_pc(show=NO_RACE):
    return kid("rings", show, metrics=["gpu", "cpu", "vram", "ram"], design="lines")


def idle_sound(show=NO_RACE):
    return kid("slider", show, control="windows.volume", label="core.pc_sound", icon="volume")


def idle_clock(show=NO_RACE):
    return kid("clock", show, date=False)


RACE_PAGES = (
    Template("racing", "core.tpl_racing", "core.tpl_racing_hint", "steering", (
        tile("simracing.dash", 0, 0, 10, 6, design="race", slot7="simracing.time_left", slot8="simracing_weather.track"),
        pit(10, 0, 6, 6, idle_music(), kid("simracing.sectors", QUALI), kid("simracing.relative", when("simracing_cars.list.1")), kid("simracing.map")),
        pit(0, 6, 4, 4, idle_clock(), kid("simracing.fuel", looks=LOW_FUEL)),
        pit(4, 6, 4, 4, idle_pc(), kid("simracing.tyres")),
        pit(8, 6, 4, 4, idle_sound(nothing_yet("laps")), kid("simracing.laps")), discord_mic(12, 6, 4, 4, hold="deafen"),
    ), primary="simracing"),
    Template("hot_lap", "simracing.session_hotlap", "core.tpl_hot_lap_hint", "timer", (
        tile("simracing.sectors", 0, 0, 9, 6), pit(9, 0, 7, 6, idle_music(), kid("simracing.map", paint="simracing_live.delta", who="near")),
        pit(0, 6, 5, 4, idle_clock(nothing_yet("laps")), kid("simracing.laps")), pit(5, 6, 5, 4, idle_pc(), kid("simracing.tyres")),
        pit(10, 6, 6, 4, idle_sound(), kid("simracing.dash", design="arc", slot1="simracing_live.predicted", slot2="simracing_live.delta_last")),
    ), primary="simracing"),
    Template("endurance", "core.tpl_endurance", "core.tpl_endurance_hint", "flag", (
        tile("simracing.fuel", 0, 0, 6, 6, looks=LOW_FUEL), pit(6, 0, 10, 6, idle_music(), kid("simracing.relative", who="class", design="order")),
        pit(0, 6, 7, 4, idle_clock(nothing_yet("stints")), kid("simracing.stint")), pit(7, 6, 5, 4, idle_pc(), kid("simracing.map", design="ring")),
        tile("simracing.flag", 12, 6, 4, 2), discord_mic(12, 8, 4, 2, hold="deafen"),
    ), primary="simracing"),
    Template("formula", "core.tpl_formula", "core.tpl_formula_hint", "speed", (
        tile("simracing.dash", 0, 0, 10, 7, design="digital", slot1="simracing.position", slot2="simracing.lap", slot3="simracing.gap", slot4="simracing.gap_behind",
             slot5="simracing_tyres.age", slot6="simracing_fuel.battery", slot7="simracing_tyres.compound", slot8="simracing_live.predicted",
             slot9="simracing_car.bias"),
        pit(10, 0, 6, 6, idle_music(), kid("simracing.map")), pit(0, 7, 10, 3, idle_sound(), kid("simracing.sectors")),
        pit(10, 6, 6, 4, idle_pc(), kid("simracing.fuel", looks=LOW_FUEL)),
    ), primary="simracing"),
    Template("rally", "simracing.session_stage", "core.tpl_rally_hint", "map-pin", (
        pit(0, 0, 6, 10, idle_music(), kid("simracing.map", design="follow")),
        tile("simracing.dash", 6, 0, 10, 6, design="race", slot1="simracing_live.time", slot2="simracing_live.delta", slot3="simracing_live.throttle",
             slot4="simracing_live.brake",
             slot5="simracing_live.boost", slot6="simracing_car.water", slot7="simracing_fuel.level", slot8="simracing_car.damage", slot9="simracing_live.rpm"),
        pit(6, 6, 6, 4, idle_pc(), kid("simracing.tyres")), clip_key(12, 6, 4, 2), discord_mic(12, 8, 4, 2),
    ), primary="simracing"),
    Template("drift", "simracing.session_drift", "core.tpl_drift_hint", "steering", (
        tile("simracing.dash", 0, 0, 16, 6, design="analog", slot1="simracing_tyres.rl.temp", slot2="simracing_tyres.rr.temp", slot3="simracing_live.boost",
             slot4="simracing_live.throttle"),
        pit(0, 6, 8, 4, idle_pc(), kid("simracing.tyres")), clip_key(8, 6, 4, 2), discord_mic(8, 8, 4, 2), music(12, 6, 4, 4, "ambient"),
    ), primary="simracing"),
    Template("cruise", "core.tpl_cruise", "core.tpl_cruise_hint", "car", (
        tile("simracing.dash", 0, 0, 10, 7, design="arc", big="speed", slot1="simracing_live.rpm", slot2="simracing_live.boost"), music(10, 0, 6, 7, "ambient"),
        clip_key(0, 7, 4, 3, other=way_out(0, 7, 4, 3)), screenshot(4, 7, 4, 3), volume(8, 7, 4, 3), discord_mic(12, 7, 4, 3),
    ), primary="simracing"),
    Template("pit_wall", "core.tpl_pit_wall", "core.tpl_pit_wall_hint", "ranking", (
        tile("simracing.relative", 0, 0, 7, 10, who="all", design="order"), pit(7, 0, 9, 4, idle_music(nothing_yet("stints")), kid("simracing.stint")),
        pit(7, 4, 5, 6, idle_pc(), kid("simracing.fuel", looks=LOW_FUEL)),
        pit(12, 4, 4, 2, idle_clock(), kid("simracing.flag")),
        # Without a race both leave their place to the clock above.
        stack(12, 6, 4, 2, kid("value", when("simracing.laps_to_go"), text="{simracing.laps_to_go}", label="simracing.v_laps_to_go", icon="flag"),
              kid("value", when("simracing.lap"), text="{simracing.lap}", label="simracing.v_lap", icon="repeat")),
        stack(12, 8, 4, 2, kid("value", when("simracing_weather.rain_percent", ">", 0), text="{simracing_weather.rain_percent} %", label="simracing.v_weather_rain",
                               icon="rain", bg="#12304a"),
              kid("value", when("simracing_weather.track"), text="{simracing_weather.track}°", label="simracing.v_weather_track", icon="thermometer")),
    ), primary="simracing"),
    Template("iracing", "iRacing", "core.tpl_iracing_hint", "sliders", (
        tile("simracing.relative", 0, 0, 8, 6), pit(8, 0, 4, 6, idle_clock(), kid("simracing.fuel", looks=LOW_FUEL)),
        # Two cells wide each, so that the four arrows stay a block beside the fuel on a phone in portrait.
        press(12, 0, 2, 2, "core.sc_up", "arrow-up", "up"), press(14, 0, 2, 2, "core.sc_down", "arrow-down", "down"),
        press(12, 2, 2, 2, "core.sc_less", "minus", "left"), press(14, 2, 2, 2, "core.sc_more", "plus", "right"),
        press(12, 4, 4, 2, "core.sc_tick_the_box", "check", "space"),
        press(0, 6, 4, 2, "simracing.v_fuel_level", "drop", "f4"), press(4, 6, 4, 2, "simracing.tyres", "car", "f5"),
        press(8, 6, 4, 2, "core.sc_pit_stop", "settings", "f7", bg=WORK), press(12, 6, 4, 2, "core.sc_in_the_car", "steering", "f8"),
        press(0, 8, 4, 2, "simracing.relative", "swap", "f3"), press(4, 8, 4, 2, "simracing.race_order", "ranking", "f2"),
        press(8, 8, 4, 2, "simracing.lap_times", "timer", "f1"),
        press(12, 8, 4, 2, "core.hold_to_exit_or_tow", "door", "shift+r", hold=True, holdTime=1),
    )),
    Template("beamng", "BeamNG.drive", "core.tpl_beamng_hint", "car", (
        tile("simracing.dash", 0, 0, 8, 8, design="analog", dial="rpm", slot1="simracing_live.boost", slot2="simracing_live.brake", slot3="simracing_car.water",
             slot4="simracing_car.oil"),
        button(8, 0, 4, 4, "core.sc_recover", "undo", hot("insert"), hold=[hot("r")], hint="core.hold_reset", bg="#ea7600"),
        press(12, 0, 4, 2, "core.sc_slow_motion", "timer", "alt+up"), press(12, 2, 4, 2, "core.sc_freeze_physics", "pause", "j"),
        held(press(8, 4, 4, 2, "core.sc_my_spot", "map-pin", "home"), hot("ctrl+home")), held(press(12, 4, 4, 2, "core.sc_camera_free", "video", "c"), hot("shift+c")),
        press(8, 6, 4, 2, "core.sc_vehicles", "car", "ctrl+e"), press(12, 6, 4, 2, "core.sc_parts", "puzzle", "ctrl+w"),
        press(0, 8, 4, 2, "core.sc_headlights", "lightbulb", "n"), press(4, 8, 4, 2, "core.sc_traffic", "shuffle", "ctrl+shift+t"),
        press(8, 8, 4, 2, "core.sc_record_replay", "record", "f2"), press(12, 8, 4, 2, "core.sc_photo_mode", "image", "ctrl+alt+p"),
    )),
)


# ---- Live and recording ----

PAUSED, WARM, COOL = "#8a5a00", "#96581c", "#2b6596"


def studio_mic(x, y, w, h, studio="obs"):
    return button(x, y, w, h, "core.mic", "mic", {"do": f"{studio}.mic"}, rules=[state("discord.mic_muted", when(f"{studio}.mic_muted"), icon="mic-off")])


def pause_key(x, y, w, h):
    return button(x, y, w, h, "obs.pause", "pause", {"do": "obs.pause"}, rules=[state("activity.resume_now", when("obs.paused"), icon="play", color=PAUSED)])


def chapter_key(x, y, w, h):
    return key(x, y, w, h, "obs.chapter", "obs.chapter", "bookmark")


# Shown in place of the usual widget only while the stream is in trouble.
def trouble(studio="obs"):
    return kid(f"{studio}.status", either(when(f"{studio}_stats.dropping_now"), when(f"{studio}.reconnecting")))


def any_chat(*box):
    return first_of(*each(box, "twitch.chat", "youtube.chat", "kick.chat", "notifications.list"))


def any_studio(make):
    """For OBS or Streamlabs, whichever is ready. With neither, a page to stream from asks for OBS."""
    return first_of(make("obs"), make("streamlabs"), make("obs"))


def any_scenes(*box):
    return any_studio(lambda studio: tile(f"{studio}.scenes", *box))


def any_live(*box):
    return any_studio(lambda studio: live_key(*box, studio))


def any_mic(*box):
    return any_studio(lambda studio: studio_mic(*box, studio))


def on_air_row():
    return any_mic(0, 7, 3, 3), any_studio(lambda studio: replay_key(3, 7, 3, 3, studio)), any_live(6, 7, 4, 3)


def viewers(x, *sites):
    return first_of(*(tile("stat", x, 7, 4, 3, path=f"{s.lower()}.viewers", trend=f"{s.lower()}.trend", label=s, icon=s.lower()) for s in sites))


def chat_mode(x, y, name, icon):
    mode = "slow" if name == "slow_mode" else name
    return key(x, y, 4, 2, "twitch.chat_mode", f"twitch.{name}", icon, active=f"twitch.{mode}", mode=mode)


def light_key(x, y, w, h, label, icon, kelvin, color, other):
    return first_of(*(button(x, y, w, h, label, icon, {"do": do, "kelvin": kelvin}, bg=color) for do in ("elgato.temperature", "hue.white", "wled.white")), other)


def lamp_slider(x, *others):
    return first_of(*(slider(x, 0, 3, 10, f"{p}.brightness", f"{p}.brightness", "lightbulb", design="glass", direction="v") for p in others),
                    brightness(x, 0, 3, 10, design="glass", direction="v"), volume(x, 0, 3, 10, design="glass", direction="v"))


def screen_key(x, y, w, h, label, icon, percent, color):
    return button(x, y, w, h, label, icon, {"do": "brightness.set", "display": "all", "percent": percent}, bg=color)


def twitch_poll(x, y, w, h):
    return button(x, y, w, h, "core.sc_quick_poll", "chart", {"do": "twitch.poll", "title": "core.sc_poll_question", "choices": ["1", "2"], "duration": 60},
                  hold=[{"do": "twitch.end_poll"}], hint="core.hold_end_poll", confirm="tap")


def ad_key(x, y, w, h):
    return button(x, y, w, h, "core.sc_delay_ad", "film", {"do": "twitch.snooze_ad"}, hold=[{"do": "twitch.ad", "length": 60}], hint="core.hold_run_ad",
                  rules=[state("twitch.next_ad", when("twitch.next_ad"), label="core.sc_delay_ad_at", active=False)])


def in_studio_mode(then, otherwise=()):
    return {"do": "flow.if", "branches": [{"join": "and", "conds": [when("obs.studio")], "then": [then]}], "else": list(otherwise)}


def transition_key(x, y, w, h):
    return button(x, y, w, h, "core.sc_studio_mode", "monitor", in_studio_mode({"do": "obs.transition"}, [{"do": "obs.studio"}]),
                  hold=[in_studio_mode({"do": "obs.studio"})], labels=[{"text": "core.sc_studio_mode"}, {"text": "", "pos": "bottom", "size": "s"}],
                  rules=[state("core.sc_transition", when("obs.studio"), icon="shuffle", color=WORK, label2="core.hold_leave_studio_mode")])


def silence_key(x, y, w, h):
    """One tap cuts the mics that are still open, one more opens both."""
    both = [when("discord.mute"), when("obs.mic_muted")]

    def cut(path, do):
        return {"do": "flow.if", "branches": [{"join": "and", "conds": [when(path, "false")], "then": [{"do": do}]}], "else": []}

    return button(x, y, w, h, "core.sc_silence_mics", "mic-off",
                  {"do": "flow.if", "branches": [{"join": "and", "conds": both, "then": [{"do": "discord.mute"}, {"do": "obs.mic"}]}],
                   "else": [cut("discord.mute", "discord.mute"), cut("obs.mic_muted", "obs.mic")]},
                  rules=[state("core.sc_nobody_hears_you", *both, color=PAUSED)])


def bar_clip(x, y, w, h):
    return button(x, y, w, h, "core.save_last_30_s", "download", hot("win+alt+g")) if sys.platform == "win32" else sound_key(x, y, w, h)


LIVE_PAGES = (
    Template("obs_live", "core.tpl_obs_live", "core.tpl_obs_live_hint", "video", (
        tile("obs.scenes", 0, 0, 8, 5), stack(8, 0, 8, 5, trouble(), kid("obs.monitor", view="program")),
        studio_mic(0, 5, 4, 5), clip_key(4, 5, 4, 2), live_key(4, 7, 4, 3), tile("obs.mixer", 8, 5, 8, 5),
    ), primary="obs"),
    Template("stream_chat", "core.tpl_stream_chat", "core.tpl_stream_chat_hint", "twitch", (
        tile("twitch.chat", 0, 0, 10, 10), tile("twitch.live", 10, 0, 6, 3), tile("twitch.events", 10, 3, 6, 4),
        key(10, 7, 3, 3, "twitch.clip", "core.starter_clip", "scissors"), key(13, 7, 3, 3, "twitch.marker", "core.starter_marker", "bookmark"),
    ), primary="twitch"),
    Template("stream_solo", "core.tpl_stream_solo", "core.tpl_stream_solo_hint", "broadcast", (
        any_scenes(0, 0, 10, 4), any_chat(10, 0, 6, 10),
        stack(0, 4, 10, 3, trouble(), first_of(kid("twitch.events"), kid("streamlabs.events"), kid("kick.events"), app_mixer(0, 0, 0, 0))),
        *on_air_row(),
    )),
    Template("stream_standby", "core.tpl_stream_standby", "core.tpl_stream_standby_hint", "timer", (
        tile("timer", 0, 0, 8, 5, mode="down", minutes=5, label="core.starter_countdown", sound="levelup"),
        any_scenes(8, 0, 8, 5),
        any_mic(0, 5, 4, 5), any_live(4, 5, 4, 5), music(8, 5, 8, 5, "classic"),
    )),
    Template("stream_voice", "core.tpl_stream_voice", "core.tpl_stream_voice_hint", "mic", (
        tile("discord.voice", 0, 0, 8, 6, design="faces", names=True), first_of(*each((8, 0, 8, 6), "twitch.chat", "youtube.chat", "kick.chat", "obs.scenes")),
        button(0, 6, 4, 4, "discord.discord_mic", "discord", {"do": "discord.mute"}, rules=[state("discord.discord_mic", when("discord.mute"), icon="mic-off")]),
        button(4, 6, 4, 4, "obs.mic", "mic", {"do": "obs.mic"}, rules=[state("obs.mic", when("obs.mic_muted"), icon="mic-off")]),
        silence_key(8, 6, 4, 4), live_key(12, 6, 4, 4),
    ), primary="obs"),
    Template("stream_mod", "core.tpl_stream_mod", "core.tpl_stream_mod_hint", "shield", (
        tile("twitch.chat", 0, 0, 8, 10),
        button(8, 0, 4, 3, "core.sc_shield_mode", "shield", {"do": "twitch.shield"}, rules=[state("core.sc_shield_on", when("twitch.shield"), color=LIVE)]),
        ad_key(12, 0, 4, 3),
        chat_mode(8, 3, "slow_mode", "timer"), chat_mode(12, 3, "followers_only", "heart"), chat_mode(8, 5, "subscribers_only", "star"),
        chat_mode(12, 5, "emote_only", "chat"),
        twitch_poll(8, 7, 4, 3), key(12, 7, 4, 3, "twitch.shoutout", "core.sc_shoutout_raider", "megaphone"),
    ), primary="twitch"),
    Template("stream_stats", "core.tpl_stream_stats", "core.tpl_stream_stats_hint", "pulse", (
        first_of(*each((0, 0, 8, 5), "twitch.live", "youtube.live", "kick.live", "twitch.live")),
        first_of(*(tile(f"{s}.status", 8, 0, 8, 5, looks=[look("obs.dropped_frames", when(f"{s}_stats.dropping_now"), bg=RED)]) for s in ("obs", "streamlabs", "obs"))),
        first_of(*(tile("graph", 8, 5, 8, 2, path=f"{s}_stats.bitrate", label="obs.bitrate", max=10000, unit="kb/s") for s in ("obs", "streamlabs", "obs"))),
        first_of(*each((0, 5, 8, 5), "twitch.events", "kick.events", "streamlabs.events", "twitch.events")),
        first_of(*each((8, 7, 8, 3), "streamerbot.events", "obs.events")),
    )),
    Template("multistream", "core.tpl_multistream", "core.tpl_multistream_hint", "chat", (
        first_of(*each((0, 0, 8, 7), "twitch.chat", "kick.chat", "twitch.chat")), first_of(*each((8, 0, 8, 7), "youtube.chat", "kick.chat", "youtube.chat")),
        viewers(0, "Twitch", "Kick", "Twitch"), any_mic(4, 7, 4, 3), viewers(8, "YouTube", "Kick", "YouTube"), any_live(12, 7, 4, 3),
    )),
    Template("youtube_live", "core.tpl_youtube_live", "core.tpl_youtube_live_hint", "youtube", (
        tile("youtube.live", 0, 0, 10, 4), tile("youtube.chat", 10, 0, 6, 10), any_scenes(0, 4, 10, 3),
        *on_air_row(),
    ), primary="youtube"),
    Template("kick_live", "kick.name", "core.tpl_kick_live_hint", "kick", (
        tile("kick.live", 0, 0, 10, 4), tile("kick.chat", 10, 0, 6, 10), tile("kick.events", 0, 4, 10, 3), *on_air_row(),
    ), primary="kick"),
    Template("streamlabs_live", "core.tpl_streamlabs_live", "core.tpl_streamlabs_live_hint", "film", (
        tile("streamlabs.scenes", 0, 0, 8, 5), stack(8, 0, 8, 5, trouble("streamlabs"), kid("streamlabs.events")),
        studio_mic(0, 5, 4, 5, "streamlabs"), clip_key(4, 5, 4, 2, "streamlabs"), live_key(4, 7, 4, 3, "streamlabs"), tile("streamlabs.mixer", 8, 5, 8, 5),
    ), primary="streamlabs"),
    Template("program", "core.tpl_program", "core.tpl_program_hint", "monitor", (
        stack(0, 0, 8, 4, kid("obs.monitor", when("obs.studio"), view="preview"), kid("obs.mixer")),
        tile("obs.monitor", 8, 0, 8, 4, view="program"),
        tile("obs.scenes", 0, 4, 8, 4), key(0, 8, 4, 2, "obs.previous_scene", "obs.previous_scene", "undo"),
        key(4, 8, 4, 2, "obs.virtualcam", "core.sc_virtual_camera", "webcam", active="obs.virtualcam", mode="toggle"),
        transition_key(8, 4, 4, 6), studio_mic(12, 4, 4, 3), live_key(12, 7, 4, 3),
    ), primary="obs"),
    Template("lights", "core.tpl_lights", "core.tpl_lights_hint", "lightbulb", (
        lamp_slider(0, "elgato", "hue", "wled", "lights"), lamp_slider(3, "hue", "wled", "lights"),
        first_of(*each((6, 0, 10, 6), "wled.lights", "lights.list", "homeassistant.lights", "googlehome.lights", "lights.list")),
        light_key(6, 6, 5, 4, "core.sc_warm_light", "lightbulb", 3000, WARM, screen_key(6, 6, 5, 4, "core.sc_dim_the_screens", "moon", 30, WARM)),
        light_key(11, 6, 5, 4, "core.sc_daylight", "sun", 5600, COOL, screen_key(11, 6, 5, 4, "core.sc_brighten_the_screens", "sun", 100, COOL)),
    )),
    Template("record_studio", "core.tpl_record_studio", "core.tpl_record_studio_hint", "record", (
        tile("obs.monitor", 0, 0, 10, 6, view="program"), rec_key(10, 0, 6, 4), tile("obs.mixer", 10, 4, 6, 6),
        studio_mic(0, 6, 4, 4), pause_key(4, 6, 3, 4), chapter_key(7, 6, 3, 4),
    ), primary="obs"),
    Template("capture", "core.tpl_capture", "core.tpl_capture_hint", "camera", (
        opt(rec_key(0, 0, 6, 6), bar_record(0, 0, 6, 6)),
        tile("rings", 6, 0, 10, 3, metrics=["disk", "cpu", "gpu"], design="lines", looks=[look("obs.disk_space", when("obs_stats.low_disk"), bg=RED)]),
        opt(pause_key(6, 3, 5, 3), volume(6, 3, 5, 3)), opt(chapter_key(11, 3, 5, 3), music(11, 3, 5, 3, "minimal")),
        clip_key(0, 6, 4, 4, other=bar_clip(0, 6, 4, 4)), held(screenshot(4, 6, 4, 4), {"do": "windows.explorer"}, hint="core.hold_files"),
        opt(key(8, 6, 4, 4, "obs.split", "obs.split", "scissors"), tile("timer", 8, 6, 4, 4, mode="up", label="core.starter_elapsed")), pc_mic(12, 6, 4, 4),
    )),
    # Pan and volume of the first eight channels: what a synth or a music program knows without any setting.
    Template("midi_surface", "core.tpl_midi_surface", "core.tpl_midi_surface_hint", "sliders", (
        *(slider(2 * n, 0, 2, 3, "midi.level", f"{n + 1}", "", design="knob", showValue=False, device="default", number="10", channel=str(n + 1)) for n in range(8)),
        *(slider(2 * n, 3, 2, 5, "midi.level", f"{n + 1}", "sliders", direction="v", design="rail", device="default", number="7", channel=str(n + 1)) for n in range(8)),
        *(button(x, 8, w, 2, f"midi.t_{what}", icon, {"do": "midi.transport", "device": "default", "what": what}) for x, w, what, icon in (
            (0, 3, "rewind", "rewind"), (3, 3, "play", "play"), (6, 3, "stop", "stop"), (9, 3, "record", "record"), (12, 4, "forward", "forward"))),
    ), primary="midi"),
    Template("midi_play", "core.tpl_midi_play", "core.tpl_midi_play_hint", "piano", (
        tile("midi.pads", 0, 0, 6, 5, size="2x4"), tile("midi.bend", 6, 0, 2, 5),
        *(slider(x, 0, 2, 5, "midi.level", label, "", design="knob", device="default", number=number, channel="1") for x, label, number in (
            (8, "midi.cc_mod", "1"), (10, "midi.cc_cutoff", "74"), (12, "midi.cc_resonance", "71"), (14, "midi.cc_reverb", "91"))),
        tile("midi.piano", 0, 5, 16, 5, octaves=2),
    ), primary="midi"),
    Template("osc_surface", "core.tpl_osc_surface", "core.tpl_osc_surface_hint", "signal", (
        *(slider(2 * n, 0, 2, 6, "osc.level", f"{n + 1}", "sliders", direction="v", design="rail", target="default", address=f"/dashhub/fader{n + 1}", low=0, high=1) for n in range(8)),
        *(key(2 * n, 6, 2, 2, "osc.toggle", f"{n + 1}", "bolt", active=f"osc.on.default./dashhub/toggle{n + 1}", target="default", address=f"/dashhub/toggle{n + 1}",
              on="1", off="0") for n in range(8)),
        *(key(2 * n, 8, 2, 2, "osc.press", "ABCDEFGH"[n], "target", target="default", address=f"/dashhub/button{n + 1}") for n in range(8)),
    ), primary="osc"),
    Template("podcast", "core.tpl_podcast", "core.tpl_podcast_hint", "mic-wave", (
        rec_key(0, 0, 4, 5),
        opt(studio_mic(4, 0, 4, 5), pc_mic(4, 0, 4, 5)),
        opt(tile("discord.voice", 0, 5, 8, 5, design="spotlight"), tile("timer", 0, 5, 8, 5, mode="up", label="core.starter_elapsed")),
        opt(tile("obs.mixer", 8, 0, 8, 5), app_mixer(8, 0, 8, 5)), tile("notes.list", 8, 5, 5, 5, list="core.sc_talking_points"),
        opt(chapter_key(13, 5, 3, 5), sound_key(13, 5, 3, 5)),
    )),
    Template("prompter", "core.tpl_prompter", "core.tpl_prompter_hint", "note", (
        tile("notes.list", 0, 0, 11, 10, list="homeassistant.script", show="note", textSize="xl"),
        opt(rec_key(11, 0, 5, 4), tile("timer", 11, 0, 5, 4, mode="up", label="core.starter_elapsed")),
        opt(pause_key(11, 4, 5, 2), sound_key(11, 4, 5, 2)), opt(chapter_key(11, 6, 5, 2), brightness(11, 6, 5, 2, direction="h")), pc_mic(11, 8, 5, 2),
    )),
)


# ---- Development and servers ----

# The fills of the main keys: dark enough for DashHub to keep its light text on them.
LINEAR, JIRA, ALARM = "#4a55b8", "#0052cc", "#6b1a22"
WAITING = [look("agents.waiting_for_your_answer", when("agents.attention", ">", 0), bg=AMBER)]


def red_when(name, path):
    return [look(name, when(path, ">", 0), bg=RED)]


def alarm(x, y, w, h, path, label, icon):
    return tile("value", x, y, w, h, text=f"{{{path}}}", label=label, icon=icon, looks=[look(label, when(path, ">", 0), bg=ALARM)])


def pc_rings(x, y, w, h):
    return tile("rings", x, y, w, h, metrics=["cpu", "ram", "disk"] if w > 4 else ["cpu", "ram"], design="lines")


def traffic(x, y, w, h, way):
    return tile("graph", x, y, w, h, path=f"system.net_{way}", label=f"network.{way}load", max=100, unit="Mb/s")


def agent_sessions(x, y, w, h, other):
    return opt(stack(x, y, w, h, kid("agents.sessions", when("agents.sessions.0"), looks=WAITING), kid(other)), tile(other, x, y, w, h))


# The key says which issue it opens. With none started it opens the list.
def issue_key(x, y, w, h, pid, everything, color):
    return button(x, y, w, h, f"{pid}.open", "external",
                  {"do": "flow.if", "branches": [{"join": "and", "conds": [when(f"{pid}.current")], "then": [{"do": f"{pid}.open", "page": "issue"}]}],
                   "else": [{"do": f"{pid}.open", "page": everything}]}, hold=[{"do": f"{pid}.open", "page": everything}], bg=color, textSize="l",
                  labels=[{"text": f"{pid}.open"}, {"text": "", "pos": "bottom", "size": "s"}],
                  rules=[{"name": f"{pid}.current_issue", "label": f"{{{pid}.current}}", "label2": "core.hold_all_my_issues", "join": "and",
                          "conds": [when(f"{pid}.current")]}])


SERVER_PAGES = (
    Template("agents", "core.tpl_agents", "core.tpl_agents_hint", "bot", (
        tile("agents.sessions", 0, 0, 10, 10, looks=WAITING), tile("agents.usage", 10, 0, 6, 5),
        *([held(press(10, 5, 6, 3, "core.sc_dictate", "mic-wave", "win+h", bg=WORK), hot("enter"), hint="core.hold_send"), music(10, 8, 6, 2, "bar", seek=False)]
          if sys.platform == "win32" else [music(10, 5, 6, 5, "classic")]),
    )),
    kit_page("dev_desk", "core.tpl_dev_desk", "core.tpl_dev_desk_hint", "terminal", lambda k: k.dev()),
    Template("github", "core.tpl_github", "core.tpl_github_hint", "branch", (
        tile("github.ci", 0, 0, 9, 5, looks=red_when("github.red_branches", "github.red")), tile("github.activity", 0, 5, 9, 3),
        button(0, 8, 9, 2, "core.sc_open_pull_requests", "external",
               {"do": "flow.if", "branches": [{"join": "and", "conds": [when("github.to_review", ">", 0)], "then": [{"do": "github.open", "page": "reviews"}]}],
                "else": [{"do": "github.open", "page": "pulls"}]},
               rules=[{"name": "github.reviews_waiting", "label": "core.reviews_waiting_for_you", "icon": "eye", "color": "#8a5a00", "active": True, "join": "and",
                       "conds": [when("github.to_review", ">", 0)]}]),
        stack(9, 0, 7, 10, kid("github.prs", show="both"), kid("github.inbox"), kid("github.prs", show="issues"), mode="swipe"),
    )),
    Template("gitlab", "core.tpl_gitlab", "core.tpl_gitlab_hint", "gitlab", (
        tile("gitlab.pipelines", 0, 0, 8, 6, looks=red_when("gitlab.failing_projects", "gitlab.red")),
        tile("gitlab.merges", 8, 0, 8, 6, looks=[look("gitlab.reviews_waiting", when("gitlab.to_review", ">", 0), bg=AMBER)]),
        tile("gitlab.issues", 0, 6, 8, 4), tile("gitlab.todos", 8, 6, 8, 4),
    )),
    Template("forgejo", "core.tpl_forgejo", "core.tpl_forgejo_hint", "forgejo", (
        tile("forgejo.ci", 0, 0, 8, 6, looks=red_when("forgejo.failing_repos", "forgejo.red")),
        tile("forgejo.pulls", 8, 0, 8, 6, looks=[look("forgejo.reviews_waiting", when("forgejo.to_review", ">", 0), bg=AMBER)]),
        tile("forgejo.issues", 0, 6, 8, 4), tile("forgejo.inbox", 8, 6, 8, 4),
    )),
    Template("linear", "core.tpl_linear", "core.tpl_linear_hint", "linear", (
        tile("linear.issues", 0, 0, 9, 10), tile("linear.cycle", 9, 0, 7, 3), tile("linear.inbox", 9, 3, 7, 4, unread=True),
        issue_key(9, 7, 7, 3, "linear", "mine", LINEAR),
    )),
    Template("jira", "core.tpl_jira", "core.tpl_jira_hint", "jira", (
        tile("jira.issues", 0, 0, 9, 10), stack(9, 0, 7, 7, kid("jira.issues", source="watching"), kid("jira.issues", source="due"),
                                                kid("jira.issues", source="finished"), mode="swipe"), issue_key(9, 7, 7, 3, "jira", "list", JIRA),
    )),
    Template("coding_stats", "core.tpl_coding_stats", "core.tpl_coding_stats_hint", "chart", (
        report(0, 0, 5, 3, "coding"), report(5, 0, 7, 3, "current_project", "activity.current"), report(12, 0, 4, 3, "ai_real"),
        report(0, 3, 16, 3, "coding_heatmap"),
        report(0, 6, 8, 4, "projects"), report(8, 6, 8, 4, "languages"),
    )),
    Template("deep_work", "core.tpl_deep_work", "core.tpl_deep_work_hint", "target", (
        tile("pomodoro", 0, 0, 8, 5), opt(report(0, 5, 8, 2, "current_project", "activity.current"), sound_key(0, 5, 8, 2)), music(0, 7, 8, 3, "classic"),
        agent_sessions(8, 0, 8, 10, "notes.list"),
    )),
    Template("services", "core.tpl_services", "core.tpl_services_hint", "globe", (
        opt(tile("uptimekuma.status", 0, 0, 8, 10, looks=red_when("uptimekuma.is_down", "uptimekuma.down")),
            tile("websites.status", 0, 0, 8, 10, looks=red_when("websites.sites_down", "websites.down"))),
        tile("notifications.list", 8, 0, 8, 6), tile("network.speed", 8, 6, 8, 4),
    )),
    Template("servers", "core.tpl_servers", "core.tpl_servers_hint", "devices", (
        tile("docker.containers", 0, 0, 8, 6), tile("proxmox.guests", 8, 0, 8, 6), pc_rings(0, 6, 8, 4),
        opt(tile("tailscale.devices", 8, 6, 8, 4), traffic(8, 6, 8, 4, "down")),
    )),
    Template("network", "core.tpl_network", "core.tpl_network_hint", "wifi", (
        tile("network.speed", 0, 0, 8, 4), ping(8, 0, 4, 4), loss(12, 0, 4, 4), tile("network.monitor", 0, 4, 8, 6), traffic(8, 4, 8, 3, "down"),
        traffic(8, 7, 8, 3, "up"),
    )),
    Template("incident", "core.tpl_incident", "core.tpl_incident_hint", "alert", (
        stack(0, 0, 10, 7, kid("websites.status", when("websites.down", ">", 0), only_down=True, bg=RED),
              kid("uptimekuma.status", when("uptimekuma.down", ">", 0), only_down=True, bg=RED),
              kid("docker.containers", when("docker.unhealthy", ">", 0), bg=RED), kid("grafana.alerts", when("grafana.firing", ">", 0), bg=RED),
              kid("github.ci", when("github.red", ">", 0), failing_only=True, bg=RED), kid("network.monitor")),
        tile("notifications.list", 10, 0, 6, 7),
        opt(alarm(0, 7, 4, 3, "websites.down", "core.sites_down", "globe"), opt(alarm(0, 7, 4, 3, "uptimekuma.down", "core.sites_down", "globe"), loss(0, 7, 4, 3))),
        opt(alarm(4, 7, 4, 3, "docker.unhealthy", "core.unhealthy_containers", "docker"),
            opt(alarm(4, 7, 4, 3, "grafana.firing", "grafana.alerts", "grafana"), pc_rings(4, 7, 4, 3))),
        opt(alarm(8, 7, 4, 3, "github.red", "github.count_failing", "branch"),
            opt(alarm(8, 7, 4, 3, "gitlab.red", "gitlab.failing_projects", "branch"),
                tile("value", 8, 7, 4, 3, text="{system.uptime}", label="core.uptime", icon="clock"))),
        ping(12, 7, 4, 3),
    )),
    Template("grafana_wall", "Grafana", "core.tpl_grafana_wall_hint", "grafana", (
        tile("grafana.alerts", 0, 0, 8, 10, looks=red_when("grafana.alerts", "grafana.firing")), tile("grafana.rules", 8, 0, 8, 7),
        key(8, 7, 8, 3, "grafana.check", "grafana.check_now", "refresh"),
    )),
    Template("nas", "core.tpl_nas", "core.tpl_nas_hint", "disk", (
        tile("nas.overview", 0, 0, 8, 6, looks=red_when("nas.overview", "nas.trouble")), tile("nas.disks", 8, 0, 8, 6), tile("nas.volumes", 0, 6, 16, 4),
    )),
)


# ---- Home, music and films ----

SCREENS_DIM = when("brightness.levels.all", "<", 0.3)


def strip_colour(x, label, value):
    return button(x, 6, 3, 4, label, "drop", {"do": "wled.color", "light": "all", "color": value}, bg=value)


def shopping(x, y, w, h):
    return opt(tile("homeassistant.todo", x, y, w, h), tile("notes.list", x, y, w, h, list="core.sc_shopping_list"))


HOME_PAGES = (
    kit_page("music", "core.tpl_music", "core.tpl_music_hint", "music", lambda k: k.music()[1], "media"),
    Template("lyrics", "core.tpl_lyrics", "core.tpl_lyrics_hint", "type", (
        tile("media.lyrics", 0, 0, 16, 8, style="pop", textSize="xl"), music(0, 8, 10, 2, "bar"), volume(10, 8, 6, 2, design="rail", direction="h"),
    )),
    Template("spotify", "core.tpl_spotify", "core.tpl_spotify_hint", "spotify", (
        tile("spotify.player", 0, 0, 7, 10, design="ambient", controls=["shuffle", "repeat", "like", "add"], details=["context", "device"]),
        tile("spotify.library", 7, 0, 9, 6, view="playlists", layout="shelf"),
        tile("spotify.queue", 7, 6, 5, 4),
        tile("spotify.devices", 12, 6, 4, 4),
    )),
    Template("spotify_library", "core.tpl_spotify_library", "core.tpl_spotify_library_hint", "search", (
        tile("spotify.search", 0, 0, 8, 10),
        tile("spotify.library", 8, 0, 8, 5, view="recent", layout="list"),
        tile("spotify.library", 8, 5, 8, 5, view="top_tracks", range="short_term", layout="list"),
    )),
    Template("cinema", "core.tpl_cinema", "core.tpl_cinema_hint", "film", (
        opt(tile("jellyfin.now", 0, 0, 10, 6), opt(tile("plex.player", 0, 0, 10, 6), opt(tile("kodi.player", 0, 0, 10, 6), tile("media.player", 0, 0, 10, 6)))),
        volume(10, 0, 3, 6, design="glass", direction="v"), brightness(13, 0, 3, 6, design="glass", direction="v"),
        opt(tile("jellyfin.shelf", 0, 6, 10, 4, list="resume"), opt(tile("arr.upcoming", 0, 6, 10, 4), tile("clock", 0, 6, 10, 4))),
        button(10, 6, 6, 4, "core.sc_dim_the_screens", "moon",
               {"do": "flow.if", "branches": [{"join": "and", "conds": [SCREENS_DIM], "then": [{"do": "brightness.set", "display": "all", "percent": 80}]}],
                                                                "else": [{"do": "brightness.set", "display": "all", "percent": 15}]},
               rules=[{**state("core.sc_brighten_the_screens", SCREENS_DIM, icon="sun"), "active": False}], bg="#3a2a5a"),
    )),
    Template("radio", "radio.name", "core.tpl_radio_hint", "broadcast", (
        tile("radio.stations", 0, 0, 10, 10), tile("clock", 10, 0, 6, 4), opt(tile("weather.now", 10, 4, 6, 3), tile("timer", 10, 4, 6, 3, mode="down", minutes=20)),
        volume(10, 7, 6, 3, design="glass", direction="h"),
    ), primary="radio"),
    Template("multiroom", "core.tpl_multiroom", "core.tpl_multiroom_hint", "speaker", (
        opt(tile("sonos.rooms", 0, 0, 7, 10), tile("googlehome.speakers", 0, 0, 7, 10)), opt(tile("sonos.player", 7, 0, 9, 4), music(7, 0, 9, 4, "ambient")),
        opt(tile("spotify.library", 7, 4, 9, 4, view="playlists", layout="shelf"), tile("radio.stations", 7, 4, 9, 4)),
        volume(7, 8, 9, 2, design="rail", direction="h"),
    )),
    Template("house_party", "core.tpl_house_party", "core.tpl_house_party_hint", "sparkle", (
        opt(tile("spotify.jam", 0, 0, 5, 6), tile("spotify.library", 0, 0, 5, 6, view="playlists")), tile("spotify.search", 5, 0, 11, 7), tile("spotify.queue", 0, 6, 5, 4),
        tile("spotify.player", 5, 7, 7, 3, design="classic"), slider(12, 7, 4, 3, "spotify.volume", "Spotify", "volume", direction="h"),
    ), primary="spotify"),
    Template("downloads", "core.tpl_downloads", "core.tpl_downloads_hint", "download", (
        tile("arr.upcoming", 0, 0, 16, 5),
        tile("torrents.downloads", 0, 5, 8, 5),
        tile("arr.queue", 8, 5, 8, 5),
    )),
    kit_page("mixer", "core.tpl_mixer", "core.tpl_mixer_hint", "sliders", lambda k: k.mixer(k.channels() or starters.CHANNELS), "sonar"),
    Template("home_overview", "core.tpl_home_overview", "core.tpl_home_overview_hint", "home", (
        tile("homeassistant.home", 0, 0, 10, 6), opt(tile("homeassistant.thermostat", 10, 0, 6, 3), tile("homeassistant.sensors", 10, 0, 6, 3)),
        tile("weather.now", 10, 3, 6, 3),
        tile("homeassistant.scenes", 0, 6, 6, 4), tile("homeassistant.lights", 6, 6, 10, 4),
    )),
    Template("rooms", "core.tpl_rooms", "core.tpl_rooms_hint", "sofa", (
        *(opt(tile("homeassistant.room", x, 0, 4, 8), alt) for x, alt in
          ((0, tile("homeassistant.home", 0, 0, 4, 8)), (4, tile("homeassistant.sensors", 4, 0, 4, 8)), (8, tile("homeassistant.covers", 8, 0, 4, 8)),
           (12, tile("homeassistant.lights", 12, 0, 4, 8)))),
        tile("homeassistant.scenes", 0, 8, 10, 2), opt(tile("homeassistant.thermostat", 10, 8, 6, 2), tile("weather.now", 10, 8, 6, 2)),
    )),
    Template("climate", "core.tpl_climate", "core.tpl_climate_hint", "thermometer", (
        opt(tile("homeassistant.thermostat", 0, 0, 8, 3), tile("weather.details", 0, 0, 8, 3)), tile("homeassistant.energy", 0, 3, 8, 3),
        tile("homeassistant.sensors", 0, 6, 8, 4),
        tile("weather.now", 8, 0, 8, 3), tile("weather.hours", 8, 3, 8, 3), tile("homeassistant.covers", 8, 6, 8, 4),
    )),
    Template("living_room", "core.tpl_living_room", "core.tpl_living_room_hint", "tv", (
        opt(tile("homeassistant.player", 0, 0, 10, 6), music(0, 0, 10, 6, "ambient")),
        opt(tile("homeassistant.remote", 10, 0, 6, 6), tile("homeassistant.lights", 10, 0, 6, 6)),
        tile("homeassistant.scenes", 0, 6, 6, 4), tile("homeassistant.covers", 6, 6, 10, 4),
    )),
    Template("universal_remote", "core.tpl_universal_remote", "core.tpl_universal_remote_hint", "remote", (
        tile("remotes.remote", 0, 0, 5, 10), tile("remotes.launch", 5, 0, 7, 6, show="apps"),
        slider(12, 0, 4, 6, "remotes.volume", "remotes.volume", "volume", direction="v", device="default"),
        tile("remotes.keys", 5, 6, 7, 2, group="playback"), tile("remotes.launch", 5, 8, 7, 2, show="sources"),
        key(12, 6, 2, 4, "remotes.power", "remotes.power", "power", device="default", mode="toggle"), key(14, 6, 2, 4, "remotes.mute", "remotes.mute", "volume-off", device="default"),
    ), primary="remotes"),
    Template("bluetooth_input", "core.tpl_bluetooth_input", "core.tpl_bluetooth_input_hint", "bluetooth", (
        tile("bthid.trackpad", 0, 0, 10, 5), tile("bthid.keyboard", 0, 5, 16, 5),
        *(button(x, y, 2, h, label, icon, {"do": "bthid.keys", "keys": keys, "phone": "auto"}) for x, y, h, label, icon, keys in (
            (10, 0, 3, "core.copy", "copy", "ctrl+c"), (12, 0, 3, "core.paste", "layers", "ctrl+v"), (14, 0, 3, "core.sc_undo", "undo", "ctrl+z"))),
        *(key(x, 3, 2, 2, "bthid.media", f"bthid.{name}", icon, key=name, phone="auto") for x, name, icon in (
            (10, "back", "chevron-left"), (12, "home", "home"), (14, "search", "search"))),
    ), primary="bthid"),
    Template("google_home", "core.tpl_google_home", "core.tpl_google_home_hint", "speaker", (
        tile("googlehome.home", 0, 0, 10, 6), tile("weather.now", 10, 0, 6, 3), tile("googlehome.scenes", 10, 3, 6, 3), tile("googlehome.speakers", 0, 6, 8, 4),
        tile("googlehome.lights", 8, 6, 8, 4),
    )),
    Template("security", "core.tpl_security", "core.tpl_security_hint", "shield", (
        opt(tile("homeassistant.camera", 0, 0, 10, 6), tile("homeassistant.home", 0, 0, 10, 6, motion=True)),
        opt(tile("homeassistant.alarm", 10, 0, 6, 4), tile("homeassistant.sensors", 10, 0, 6, 4)),
        tile("homeassistant.covers", 10, 4, 6, 6), tile("homeassistant.activity", 0, 6, 10, 4),
    )),
    Template("led_strips", "core.tpl_led_strips", "core.tpl_led_strips_hint", "palette", (
        tile("wled.strip", 0, 0, 10, 6), slider(10, 0, 6, 6, "wled.brightness", "wled.brightness", "sun", direction="v"),
        strip_colour(0, "core.sc_sunset", "#c2410c"), strip_colour(3, "core.sc_ocean", "#1d4ed8"), strip_colour(6, "core.sc_forest", "#15803d"),
        button(9, 6, 4, 4, "core.sc_next_preset", "palette", {"do": "wled.cycle", "light": "all", "step": "next"},
               hold=[{"do": "wled.cycle", "light": "all", "step": "random"}], hint="core.hold_random"),
        key(13, 6, 3, 4, "wled.nightlight", "core.night_light", "moon", active="wled.lights.all.nightlight", light="all", minutes=30),
    ), primary="wled"),
    Template("family", "core.tpl_family", "core.tpl_family_hint", "group", (
        tile("clock", 0, 0, 5, 4), tile("calendar.agenda", 5, 0, 6, 10), tile("weather.days", 11, 0, 5, 6), shopping(0, 4, 5, 6),
        opt(tile("homeassistant.scenes", 11, 6, 5, 4), opt(tile("googlehome.scenes", 11, 6, 5, 4), music(11, 6, 5, 4, "cover"))),
    )),
    Template("kitchen", "core.tpl_kitchen", "core.tpl_kitchen_hint", "fire", (
        tile("timer", 0, 0, 8, 6, mode="down", minutes=10, label="core.sound_timer", sound="chime"),
        tile("timer", 8, 0, 4, 3, mode="down", minutes=10, label="core.sc_pasta", sound="kalimba"),
        tile("timer", 12, 0, 4, 3, mode="down", minutes=7, label="core.sc_eggs", sound="bubbles"),
        tile("timer", 8, 3, 4, 3, mode="down", minutes=4, label="core.sc_tea", sound="glass"),
        tile("timer", 12, 3, 4, 3, mode="down", minutes=30, label="core.sc_oven", sound="doorbell"),
        shopping(0, 6, 5, 4), music(5, 6, 6, 4, "classic"), tile("clock", 11, 6, 5, 4),
    )),
    Template("printer", "core.tpl_printer", "core.tpl_printer_hint", "layers", (
        tile("printers.status", 0, 0, 10, 6), tile("notes.list", 10, 0, 6, 6, list="core.sc_spools"),
        tile("timer", 0, 6, 5, 4, mode="down", minutes=10, sound="ding"), tile("reminders.list", 5, 6, 6, 4), music(11, 6, 5, 4, "cover"),
    )),
    Template("workbench", "core.tpl_workbench", "core.tpl_workbench_hint", "settings", (
        tile("notes.list", 0, 0, 6, 10, list="core.sc_parts"), tile("timer", 6, 0, 5, 5, mode="up", label="core.starter_elapsed"),
        tile("timer", 6, 5, 5, 5, mode="down", minutes=10, sound="ding", label="core.sc_glue"),
        music(11, 0, 5, 7, "cover"), volume(11, 7, 5, 3, direction="h"),
    )),
)


# ---- Programs ----

def undo(x, y, w, h):
    # Two rows have no room for a second line, so the label says both.
    label, hint = ("core.sc_undo", "core.hold_redo") if h > 2 else ("core.sc_undo_redo", None)
    return held(press(x, y, w, h, label, "undo", "ctrl+z"), hot("ctrl+shift+z"), hint=hint)


# One page per program. The key used most is the largest and wears the program's colour, the others are grouped by task.
# A key two rows high is at least four cells wide: a narrower one loses its text on a phone in landscape.
PROGRAM_PAGES = (
    Template("photoshop", "Photoshop", "core.tpl_photoshop_hint", "palette", (
        press(0, 0, 4, 4, "core.sc_duplicate_layer", "layers", "ctrl+j", bg="#31a8ff"),
        press(0, 4, 4, 2, "core.sc_clipping_mask", "arrow-down", "ctrl+alt+g"), press(0, 6, 4, 2, "core.sc_merge_into_new_layer", "plus", "ctrl+shift+alt+e"),
        press(4, 0, 4, 4, "core.sc_fill", "drop", "shift+f5"),
        press(4, 4, 4, 2, "core.sc_invert_selection", "swap", "ctrl+shift+i"), press(4, 6, 4, 2, "core.sc_deselect", "x", "ctrl+d"),
        press(8, 0, 4, 4, "core.sc_curves", "line-chart", "ctrl+m"),
        press(8, 4, 4, 2, "core.sc_hue_and_saturation", "palette", "ctrl+u"), press(8, 6, 4, 2, "Camera Raw", "camera", "ctrl+shift+a"),
        press(12, 0, 4, 4, "core.sc_free_transform", "fullscreen", "ctrl+t"),
        press(12, 4, 4, 2, "core.sc_hide_panels", "eye-off", "tab"), press(12, 6, 4, 2, "core.sc_export_as", "external", "ctrl+shift+alt+w"),
        undo(0, 8, 4, 2), music(4, 8, 8, 2, "bar", seek=False), volume(12, 8, 4, 2),
    )),
    Template("premiere", "Premiere Pro", "core.tpl_premiere_hint", "film", (
        held(press(0, 0, 8, 4, "core.sc_cut_here", "scissors", "ctrl+k", bg="#9999ff"), hot("ctrl+shift+k"), hint="core.hold_every_track"),
        press(8, 0, 4, 4, "core.sc_delete_and_close_gap", "trash", "shift+delete"),
        press(12, 0, 4, 2, "core.starter_marker", "bookmark", "m"), press(12, 2, 4, 2, "core.sc_transition", "shuffle", "shift+d"),
        press(0, 4, 4, 2, "core.sc_speed", "speed", "ctrl+r"), press(4, 4, 4, 2, "core.sc_gain", "pulse", "g"),
        press(8, 4, 4, 2, "core.sc_paste_attributes", "copy", "ctrl+alt+v"), press(12, 4, 4, 2, "core.sc_link", "plug", "ctrl+l"),
        press(0, 6, 2, 4, "core.sc_previous_cut", "prev", "up"), press(2, 6, 4, 4, "core.sc_play", "play", "space"),
        press(6, 6, 2, 4, "core.sc_next_cut", "next", "down"),
        press(8, 6, 4, 2, "core.sc_clip_on_or_off", "eye", "shift+e", "cmd+shift+e"), press(12, 6, 4, 2, "core.sc_render_preview", "sparkle", "enter"),
        undo(8, 8, 4, 2), volume(12, 8, 4, 2),
    )),
    Template("vscode", "VS Code", "core.tpl_vscode_hint", "terminal", (
        held(press(0, 0, 4, 4, "core.sc_run_or_continue", "play", "f5", bg="#0065a9"), hot("ctrl+f5", "ctrl+f5"), hint="core.hold_no_debugger"),
        press(4, 0, 4, 4, "core.sc_step_over", "redo", "f10"),
        held(press(0, 4, 4, 2, "core.sc_step_into_or_out", "arrow-down", "f11"), hot("shift+f11")), press(4, 4, 4, 2, "core.sc_breakpoint", "record", "f9"),
        held(press(0, 6, 4, 2, "core.sc_stop_or_restart", "stop", "shift+f5"), hot("ctrl+shift+f5")),
        press(0, 8, 4, 2, "core.sc_go_to_definition", "external", "f12"), press(4, 6, 4, 2, "core.sc_command_palette", "search", "f1"),
        press(4, 8, 4, 2, "core.sc_rename", "edit", "f2"),
        agent_sessions(8, 0, 8, 6, "pomodoro"), press(8, 6, 4, 2, "core.sc_source_control", "branch", "ctrl+shift+g", "ctrl+shift+g"),
        press(8, 8, 4, 2, "core.sc_bottom_panel", "terminal", "ctrl+j"),
        held(press(12, 6, 4, 4, "core.sc_next_problem", "alert", "f8"), hot("shift+f8"), hint="core.hold_previous"),
    )),
    Template("jetbrains", "IntelliJ IDEA", "core.tpl_jetbrains_hint", "terminal", (
        held(press(0, 0, 4, 4, "core.sc_run", "play", "shift+f10", "ctrl+r", bg="#5a45d6"), hot("ctrl+shift+f10", "ctrl+shift+r"), hint="core.hold_this_file"),
        press(4, 0, 4, 4, "core.sc_step_over", "redo", "f8"),
        press(0, 4, 4, 2, "core.sc_debug", "rocket", "shift+f9", "ctrl+d"), held(press(4, 4, 4, 2, "core.sc_step_into_or_out", "arrow-down", "f7"), hot("shift+f8")),
        press(0, 6, 4, 2, "core.sc_stop", "stop", "ctrl+f2"), press(4, 6, 4, 2, "core.sc_resume", "play", "f9", "cmd+alt+r"),
        press(0, 8, 4, 2, "core.sc_breakpoint", "record", "ctrl+f8"), press(4, 8, 4, 2, "core.sc_rename", "edit", "shift+f6"),
        agent_sessions(8, 0, 8, 6, "pomodoro"), held(press(8, 6, 4, 2, "core.sc_commit_or_push", "branch", "ctrl+k"), hot("ctrl+shift+k")),
        press(12, 6, 4, 2, "core.sc_bottom_panel", "terminal", "alt+f12"),
        press(8, 8, 4, 2, "core.sc_quick_fix", "lightbulb", "alt+enter"), press(12, 8, 4, 2, "core.sc_tidy_the_code", "sparkle", "ctrl+alt+l"),
    )),
    Template("excel", "Excel", "core.tpl_excel_hint", "chart", (
        press(0, 0, 4, 4, "core.sc_lock_reference", "lock", "f4", bg="#107c41"),
        press(4, 0, 4, 2, "core.sc_filter", "funnel", "ctrl+shift+l", "ctrl+shift+l"), press(4, 2, 4, 2, "core.sc_table", "grid", "ctrl+l", "ctrl+t"),
        opt(tile("calendar.next", 8, 0, 8, 4), tile("timer", 8, 0, 8, 4, mode="down", minutes=30)),
        press(0, 4, 4, 3, "core.sc_paste_special", "copy", "ctrl+alt+v", "ctrl+cmd+v"), press(4, 4, 4, 3, "core.sc_insert_function", "variable", "shift+f3"),
        # On a Mac, Microsoft only lists the chart on a sheet of its own.
        press(8, 4, 4, 3, "core.sc_chart", "chart", "f11") if MAC else held(press(8, 4, 4, 3, "core.sc_chart", "chart", "alt+f1"), hot("f11"),
                                                            hint="core.hold_own_sheet"),
        pc_mic(12, 4, 4, 3),
        press(0, 7, 4, 3, "core.sc_previous_sheet", "chevron-left", "ctrl+pageup", "alt+left"),
        held(press(4, 7, 4, 3, "core.sc_next_sheet", "chevron-right", "ctrl+pagedown", "alt+right"), hot("shift+f11"), hint="core.hold_new_sheet"),
        volume(8, 7, 8, 3, design="rail", direction="h"),
    )),
    Template("browser", "core.tpl_browser", "core.tpl_browser_hint", "globe", (
        tile("media.player", 0, 0, 8, 4, design="classic"),
        held(key(8, 0, 8, 3, "mouse.scroll", "core.sc_scroll_up", "chevron-up", notches=5), hot("home", "cmd+up"), hint="core.hold_page_top"),
        held(key(8, 3, 8, 3, "mouse.scroll", "core.sc_scroll_down", "chevron-down", notches=-5), hot("end", "cmd+down"), hint="core.hold_page_end", bg=WORK),
        held(press(0, 4, 4, 3, "core.sc_new_tab", "plus", "ctrl+t"), hot("ctrl+shift+t"), hint="core.hold_reopen_tab"),
        press(4, 4, 4, 3, "core.sc_reload", "refresh", "f5", "cmd+r"),
        press(0, 7, 4, 3, "core.sc_previous_tab", "chevron-left", "ctrl+pageup", "ctrl+shift+tab"),
        press(4, 7, 4, 3, "core.sc_next_tab", "chevron-right", "ctrl+pagedown", "ctrl+tab"),
        press(8, 6, 4, 2, "core.sc_back", "undo", "alt+left", "cmd+left"), press(12, 6, 4, 2, "core.sc_full_screen", "fullscreen", "f11", "ctrl+cmd+f"),
        volume(8, 8, 8, 2, direction="h"),
    )),
    Template("blender", "Blender", "core.tpl_blender_hint", "blender", (
        press(0, 0, 4, 4, "core.sc_apply_transforms", "check", "ctrl+a", "ctrl+a"), press(4, 0, 4, 4, "core.sc_adjust_last_action", "sliders", "f9"),
        press(8, 0, 4, 2, "core.sc_merge_vertices", "target", "m"), press(12, 0, 4, 2, "core.sc_separate", "branch", "p"),
        press(8, 2, 4, 2, "core.sc_join", "puzzle", "ctrl+j", "ctrl+j"), press(12, 2, 4, 2, "core.sc_fix_normals", "refresh", "shift+n"),
        press(0, 4, 3, 6, "core.sc_hold_to_render", "image", "f12", hold=True),
        tile("rings", 3, 4, 5, 6, metrics=["gpu", "vram", "cpu", "ram"], design="lines",
             looks=[look("core.gpu_temperature", when("system.gpu_temp", ">=", 85), bg=RED)]),
        held(press(8, 4, 4, 2, "core.sc_front_back", "window", "numpad1", bg="#ea7600"), hot("ctrl+numpad1", "ctrl+numpad1")),
        held(press(12, 4, 4, 2, "core.sc_right_left", "chevron-right", "numpad3"), hot("ctrl+numpad3", "ctrl+numpad3")),
        held(press(8, 6, 4, 2, "core.sc_top_bottom", "arrow-up", "numpad7"), hot("ctrl+numpad7", "ctrl+numpad7")),
        held(press(12, 6, 4, 2, "core.sc_camera_view_all", "camera", "numpad0"), hot("home")),
        held(press(8, 8, 4, 2, "core.sc_x_ray_shading", "eye", "alt+z"), hot("z")),
        press(12, 8, 4, 2, "core.sc_perspective", "grid", "numpad5"),
    )),
    Template("figma", "Figma", "core.tpl_figma_hint", "figma", (
        press(0, 0, 4, 4, "Auto layout", "grid", "shift+a", bg="#a259ff"),
        held(press(0, 4, 4, 2, "core.sc_flip", "swap", "shift+h"), hot("shift+v")), undo(0, 6, 4, 2),
        press(4, 0, 4, 4, "core.sc_create_component", "puzzle", "ctrl+alt+k"),
        press(4, 4, 4, 2, "core.sc_frame_selection", "window", "ctrl+alt+g"), press(4, 6, 4, 2, "core.sc_detach_instance", "branch", "ctrl+alt+b"),
        press(8, 0, 4, 4, "core.sc_paste_to_replace", "refresh", "ctrl+shift+r"),
        press(8, 4, 4, 2, "core.sc_copy_properties", "copy", "ctrl+alt+c"), press(8, 6, 4, 2, "core.sc_paste_properties", "drop", "ctrl+alt+v"),
        press(12, 0, 4, 4, "core.sc_present", "play", "ctrl+alt+enter"),
        press(12, 4, 4, 2, "core.sc_comment", "chat", "c"), press(12, 6, 4, 2, "Dev Mode", "terminal", "shift+d"),
        music(0, 8, 10, 2, "bar", seek=False), pc_mic(10, 8, 6, 2),
    )),
    Template("after_effects", "After Effects", "core.tpl_after_effects_hint", "sparkle", (
        press(0, 0, 8, 4, "core.sc_play", "play", "space", bg="#9999ff"),
        held(press(8, 0, 4, 4, "core.sc_easy_ease", "line-chart", "f9"), hot("shift+f9"), hint="core.hold_ease_in"),
        press(12, 0, 4, 2, "core.sc_precompose", "layers", "ctrl+shift+c"), press(12, 2, 4, 2, "core.sc_show_keyframes", "bookmark", "u"),
        press(0, 4, 4, 3, "core.sc_previous_keyframe", "prev", "j"), press(4, 4, 4, 3, "core.sc_next_keyframe", "next", "k"),
        press(8, 4, 4, 3, "core.sc_split_layer", "scissors", "ctrl+shift+d"), press(12, 4, 4, 3, "core.sc_duplicate_layer", "copy", "ctrl+d"),
        undo(0, 7, 4, 3), held(press(4, 7, 4, 3, "core.sc_solid", "drop", "ctrl+y"), hot("ctrl+alt+y"), hint="core.hold_adjustment_layer"),
        press(8, 7, 4, 3, "core.sc_fit_to_frame", "fullscreen", "ctrl+alt+f"), volume(12, 7, 4, 3),
    )),
    Template("illustrator", "Illustrator", "core.tpl_illustrator_hint", "edit", (
        held(press(0, 0, 8, 4, "core.sc_group", "grid", "ctrl+g", bg="#ff9a00"), hot("ctrl+shift+g"), hint="core.hold_ungroup"),
        press(8, 0, 4, 4, "core.sc_shape_builder", "puzzle", "shift+m"), press(12, 0, 4, 2, "core.sc_text_to_outlines", "type", "ctrl+shift+o"),
        press(12, 2, 4, 2, "core.sc_outline_view", "eye", "ctrl+y"),
        press(0, 4, 4, 3, "core.sc_repeat_move", "repeat", "ctrl+d"), press(4, 4, 4, 3, "core.sc_join_paths", "branch", "ctrl+j"),
        held(press(8, 4, 4, 3, "core.sc_paste_in_front", "layers", "ctrl+f"), hot("ctrl+b"), hint="core.hold_behind"), press(12, 4, 4, 3, "core.sc_export_as", "external", "ctrl+alt+e"),
        undo(0, 7, 4, 3), press(4, 7, 4, 3, "core.sc_swap_fill_stroke", "swap", "shift+x"), press(8, 7, 4, 3, "core.sc_hide_panels", "eye-off", "tab"),
        volume(12, 7, 4, 3),
    )),
    Template("resolve", "DaVinci Resolve", "core.tpl_resolve_hint", "resolve", (
        press(0, 0, 4, 2, "core.sc_insert", "download", "f9"),
        press(0, 2, 4, 2, "core.sc_overwrite", "edit", "f10"),
        press(0, 4, 4, 2, "core.sc_place_on_top", "layers", "f12"),
        press(0, 6, 4, 2, "core.sc_add_at_the_end", "playlist-add", "shift+f12"),
        press(0, 8, 4, 2, "core.sc_clip_on_or_off", "eye", "d"),
        press(4, 0, 8, 4, "core.sc_cut_here", "scissors", "ctrl+b", bg="#f0b23a"),
        press(4, 4, 8, 2, "core.sc_delete_and_close_gap", "trash", "delete"),
        press(4, 6, 2, 4, "core.sc_previous_cut", "prev", "up"),
        press(6, 6, 4, 4, "core.sc_play", "play", "space"),
        press(10, 6, 2, 4, "core.sc_next_cut", "next", "down"),
        press(12, 0, 4, 2, "core.sc_transition", "shuffle", "ctrl+t"),
        press(12, 2, 4, 2, "core.sc_speed", "speed", "ctrl+r"),
        press(12, 4, 4, 2, "core.starter_marker", "bookmark", "m"),
        press(12, 6, 4, 2, "core.sc_full_screen", "fullscreen", "p"),
        volume(12, 8, 4, 2, direction="h"),
    )),
    Template("resolve_color", "core.tpl_resolve_color", "core.tpl_resolve_color_hint", "palette", (
        press(0, 0, 6, 5, "core.sc_before_and_after", "eye", "shift+d", bg="#f0b23a"),
        press(0, 5, 3, 5, "core.sc_previous_clip", "prev", "up"),
        press(3, 5, 3, 5, "core.sc_next_clip", "next", "down"),
        press(6, 0, 5, 4, "core.sc_serial_node", "plus", "alt+s"),
        press(6, 4, 5, 2, "core.sc_parallel_node", "pause", "alt+p"),
        press(6, 6, 5, 2, "core.sc_layer_node", "layers", "alt+l"),
        press(6, 8, 5, 2, "core.sc_node_on_or_off", "eye-off", "ctrl+d"),
        press(11, 0, 5, 4, "core.sc_grab_still", "camera", "ctrl+alt+g"),
        press(11, 4, 5, 2, "core.sc_compare_still", "swap", "ctrl+w"),
        press(11, 6, 5, 2, "core.sc_highlight", "target", "shift+h"),
        press(11, 8, 5, 2, "core.sc_full_screen", "fullscreen", "p"),
    )),
    # The marker, redo and the zoom are the keys of Audacity 4. Redo is Ctrl+Y in Audacity 3 on Windows.
    Template("audacity", "Audacity", "core.tpl_audacity_hint", "mic-wave", (
        press(0, 0, 8, 4, "streamlabs.record", "record", "r", bg=LIVE), press(8, 0, 4, 4, "core.sc_play", "play", "space"),
        press(12, 0, 4, 4, "core.starter_marker", "bookmark", "ctrl+b"),
        press(0, 4, 4, 3, "obs.split", "scissors", "ctrl+i"), press(4, 4, 4, 3, "core.sc_silence", "volume-off", "ctrl+l"),
        press(8, 4, 4, 3, "core.sc_keep_only_this", "fullscreen", "ctrl+t"), press(12, 4, 4, 3, "core.sc_repeat_effect", "repeat", "ctrl+r"),
        undo(0, 7, 4, 3), held(press(4, 7, 4, 3, "core.sc_view_all", "search", "ctrl+f"), hot("ctrl+e"), hint="core.hold_selection"), pc_mic(8, 7, 4, 3), volume(12, 7, 4, 3),
    )),
)


TEMPLATES = (*DAY_PAGES, *GAME_PAGES, *RACE_PAGES, *LIVE_PAGES, *SERVER_PAGES, *HOME_PAGES, *PROGRAM_PAGES)

BY_ID = {t.id: t for t in TEMPLATES}

# Old template ids, still accepted by POST /api/admin/starter.
ALIASES = {"code": "github", "games": "game_library", "status": "services", "maker": "printer", "home": "home_overview",
           "call": "discord_voice", "week": "agenda", "pc_health": "performance", "alerts": "stream_stats", "record_standby": "capture",
           "github_inbox": "github", "low_light": "wind_down"}


def current(tid):
    return tid if tid in BY_ID else ALIASES.get(tid, tid)


@dataclass(frozen=True)
class Pack:
    id: str
    name: str
    hint: str
    icon: str
    pages: tuple
    more: tuple
    plugins: tuple = ()  # extensions that point to this profile once they are on
    apps: tuple = ()  # programs that point to it when installed, and switch to it in the foreground
    switch: bool = False
    program: bool = False  # about one program, listed apart from the activities
    opens: str = ""  # says what switches to it by itself, {name} stands for the names in `front`
    front: tuple = ()
    extra: dict = None  # what else opens the profile by itself: trigger, when, hold, from, to
    minimal: bool = False  # a few large tiles, and the bar out of the way
    games: tuple = ()  # how the names of games in a launcher start, when they point to it too
    autos: tuple = ()  # ids of apps/ui/src/editor/automations/templates.ts that the editor adds with the profile


def program(id, name, icon, pages, more, apps, opens="core.pack_program_hint", front=None, games=()):
    return Pack(id, name, BY_ID[pages[0]].hint, icon, pages, more, (), apps, True, True, opens, front or (name,), games=games)


def while_true(path, hold):
    """Opens a profile while something is true, and keeps it open that many seconds after."""
    return {"trigger": "state", "when": {"join": "and", "conds": [when(path)]}, "hold": hold}


# Without .exe and .app, a name is the same on every system. macOS has the year in the name of Adobe's programs.
# shortcut: years known in advance, extend the range when Adobe ships a later one.
YEARS = range(2022, 2030)
PHOTOSHOP = ("photoshop.exe", "adobe photoshop (beta).app", *(f"adobe photoshop {year}.app" for year in YEARS))
PREMIERE = ("adobe premiere pro.exe", "adobe premiere.exe", "adobe premiere pro (beta).app",
            *(f"adobe premiere pro {year}.app" for year in YEARS), *(f"adobe premiere {year}.app" for year in YEARS if year > 2025))
VSCODE = ("code.exe", "visual studio code.app", "com.microsoft.vscode", "code - insiders.exe", "code-insiders",
          "visual studio code - insiders.app", "codium.exe", "vscodium.app")
# Rider is left out: it asks for a keymap at first start, and in the Visual Studio one the keys of this profile do something else.
JETBRAINS = ("idea64.exe", "idea", "intellij idea.app", "pycharm64.exe", "pycharm.app", "webstorm64.exe", "webstorm.app", "phpstorm64.exe", "clion64.exe",
             "goland64.exe", "studio64.exe", "android studio.app")
EDITORS = (*VSCODE, "cursor.exe", "cursor.app", "devenv.exe", *JETBRAINS, "rider64.exe", "rider.app", "windsurf.exe", "windsurf.app",
           "zed.exe", "zed.app", "sublime_text.exe", "sublime text.app", "notepad++.exe", "xcode.app")
OFFICE = ("winword.exe", "microsoft word.app", "excel.exe", "microsoft excel.app", "powerpnt.exe", "microsoft powerpoint.app", "outlook.exe", "olk.exe",
          "microsoft outlook.app", "onenote.exe", "soffice.bin", "libreoffice.app", "notion.exe", "notion.app", "slack.exe", "slack.app")
PLAYERS = ("spotify", "applemusic.exe", "music.app", "itunes.exe", "deezer.exe", "deezer.app", "tidal.exe", "tidal.app", "vlc.exe", "vlc.app", "vlc",
           "plex.exe", "plex.app", "jellyfinmediaplayer.exe", "youtube music.exe", "youtube music.app", "youtube-music", "youtube-music-desktop-app.exe")
BROWSERS = ("chrome.exe", "google chrome.app", "google-chrome", "msedge.exe", "microsoft edge.app", "microsoft-edge", "firefox.exe",
            "org.mozilla.firefox", "brave.exe", "brave browser.app", "brave-browser", "opera.exe", "vivaldi.exe", "vivaldi-bin",
            "chromium.exe", "arc.exe", "zen.exe", "safari.app")
RALLY = ("dirtrally2.exe", "acr.exe", "acr-win64-shipping.exe")
RACING = ("f1_25.exe", "f1_24.exe", "f1_23.exe", "forza_steamworks_release_final.exe", "forzahorizon5.exe", "forzahorizon4.exe",
          "iracingsim64dx11.exe", "iracingsim64.exe", "acs.exe", "ac2-win64-shipping.exe", "assettocorsaevo.exe",
          "le mans ultimate.exe", "rrre64.exe", "ams2avx.exe", "pcars2avx.exe", "forzahorizon6.exe", "ams2.exe", "pcars2.exe", "rrre.exe", "acs_x86.exe",
          "beamng.drive.x64.exe", *RALLY)
RACING_GAMES = ("f1 23", "f1 24", "f1 25", "forza", "assetto corsa", "iracing", "le mans ultimate", "raceroom", "automobilista 2", "project cars 2",
                "dirt rally 2", "beamng")

PACKS = (
    Pack("everyday", "core.pack_everyday", "core.pack_everyday_hint", "home", ("home", "sound", "pc_controls"),
         ("morning", "at_a_glance", "weather", "agenda", "music", "radio", "news", "laptop", "screen_time", "big_clock", "nightstand", "browser", "my_apps"),
         autos=("lockpause", "remindpc", "lowbatt")),
    Pack("calm", "core.pack_calm", "core.pack_calm_hint", "home", ("calm_home", "calm_apps", "calm_music", "calm_day", "calm_agents", "calm_controls"),
         ("calm_lyrics", "calm_focus", "calm_play", "weather", "big_clock"), minimal=True,
         autos=("lockpause", "timerdone", "lowbatt")),
    Pack("calm_music", "core.pack_calm_music", "core.pack_calm_music_hint", "music", ("calm_music", "calm_lyrics"),
         ("spotify_library", "radio", "multiroom", "big_clock"), minimal=True),
    Pack("calm_focus", "core.pack_calm_focus", "core.pack_calm_focus_hint", "leaf", ("calm_focus", "calm_home"), ("agenda", "tasks", "habits"), minimal=True,
         autos=("focusquiet", "pomodoro", "focus", "focusend")),
    Pack("calm_play", "core.pack_calm_play", "core.pack_calm_play_hint", "gamepad", ("calm_play", "calm_music"), ("game_library", "party", "clips"), minimal=True,
         autos=("gamemode", "gameover", "batterydesk")),
    # Steam only points to it. A shop window in front is not a game that runs.
    Pack("gamer", "core.pack_gamer", "core.pack_gamer_hint", "gamepad", ("game_hud", "game_library", "discord_voice"),
         ("match", "clips", "performance", "gaming_stats", "what_to_play", "party", "game_server", "mixer", "sound"),
         ("games", "steam"), starters.LAUNCHERS, opens="core.pack_gamer_opens", extra=while_true("games.playing", 30), games=("",),
         autos=("gamemode", "gameover", "batterydesk")),
    Pack("discord", "core.discord", "core.pack_discord_hint", "discord", ("discord_voice", "party", "discord_chat"),
         ("discord_call", "soundboard", "mod_desk", "stream_voice", "sound", "clips"), ("discord",), starters.DISCORD,
         autos=("call",)),
    Pack("streamer", "core.pack_streamer", "core.pack_streamer_hint", "broadcast", ("obs_live", "stream_chat", "stream_standby", "stream_mod"),
         ("stream_solo", "stream_voice", "stream_stats", "multistream", "youtube_live", "kick_live", "streamlabs_live", "program", "lights"),
         ("obs", "streamlabs", "twitch", "youtube", "streamerbot", "kick"), (*starters.OBS, *starters.STREAMLABS), True,
         opens="core.pack_program_hint", front=("OBS", "Streamlabs"),
         autos=("golive", "endlive", "norecord", "livemic", "brb", "back")),
    Pack("racing", "core.pack_racing", "core.pack_racing_hint", "steering", ("racing", "hot_lap", "endurance", "discord_voice"),
         ("formula", "iracing", "pit_wall", "cruise", "game_hud", "performance"), ("simracing",), RACING, True,
         opens="core.pack_program_hint", front=("F1", "Forza", "iRacing", "Assetto Corsa"), games=RACING_GAMES),
    Pack("office", "core.pack_office", "core.pack_office_hint", "send", ("meetings", "agenda", "tasks"),
         ("inbox", "team", "time_zones", "focus", "at_a_glance", "screen_time", "morning", "news"), ("todoist", "calendar", "mail", "slack", "trello"),
         OFFICE, True, opens="core.pack_program_hint", front=("Word", "Excel", "PowerPoint", "Outlook"),
         autos=("meetsoon", "presentation", "presentationoff")),
    Pack("calls", "core.pack_calls", "core.pack_calls_hint", "video", ("meetings", "present"), ("agenda", "inbox", "sound", "time_zones"), ("meetings",),
         ("zoom.exe", "zoom workplace", "ms-teams.exe", "teams.exe", "microsoft teams.app"),
         opens="core.pack_calls_opens", extra=while_true("meetings.in_call", 5),
         autos=("meetsoon", "presentation", "presentationoff")),
    Pack("student", "core.pack_student", "core.pack_student_hint", "note", ("study", "habits", "screen_time"),
         ("agenda", "tasks", "focus", "music", "nightstand"), ("calendar", "activity"), ("anki.exe", "anki.app", "obsidian.exe", "obsidian.app"),
         autos=("focusquiet", "pomodoro")),
    Pack("developer", "core.pack_developer", "core.pack_developer_hint", "terminal", ("dev_desk", "agents", "github"),
         ("incident", "gitlab", "forgejo", "linear", "jira", "coding_stats", "deep_work", "services", "servers", "inbox", "music"),
         ("github", "gitlab", "forgejo", "linear", "jira"), EDITORS, True,
         opens="core.pack_program_hint", front=("VS Code", "Cursor", "Visual Studio", "IntelliJ IDEA"),
         autos=("cifail", "cifixed", "agentwait", "agentdone")),
    Pack("media", "core.pack_media", "core.pack_media_hint", "film", ("music", "cinema", "lyrics"),
         ("spotify", "spotify_library", "radio", "multiroom", "house_party", "downloads", "living_room", "universal_remote", "bluetooth_input", "mixer"),
         ("spotify", "jellyfin", "arr", "torrents"), PLAYERS, True,
         opens="core.pack_program_hint", front=("Spotify", "Apple Music", "Deezer", "VLC"),
         autos=("like", "moviedim", "movieend")),
    Pack("smart_home", "core.pack_smart_home", "core.pack_smart_home_hint", "sofa", ("home_overview", "rooms", "climate"),
         ("lights", "led_strips", "security", "living_room", "universal_remote", "google_home", "multiroom", "family", "weather"), ("homeassistant", "googlehome", "hue", "wled"),
         autos=("lightsleft", "alloff")),
    Pack("creator", "core.pack_creator", "core.pack_creator_hint", "record", ("record_studio", "capture", "prompter"),
         ("program", "youtube_live", "lights", "clips", "performance", "music"), ("obs", "youtube"), starters.OBS),
    Pack("podcast", "core.pack_podcast", "core.pack_podcast_hint", "mic-wave", ("podcast", "discord_voice", "sound"),
         ("prompter", "record_studio", "lights", "agenda", "mixer", "midi_surface", "midi_play", "osc_surface"), ("sonar", "voicemeeter"),
         ("audacity.exe", "audacity.app", "reaper.exe", "reaper.app", "adobe audition.exe"), True,
         opens="core.pack_program_hint", front=("Audacity", "Reaper", "Audition")),
    Pack("couch", "core.tpl_couch", "core.pack_couch_hint", "sofa", ("couch", "game_library", "music"),
         ("what_to_play", "lyrics", "gaming_stats", "screen_time", "universal_remote", "bluetooth_input")),
    Pack("rpg", "core.pack_rpg", "core.pack_rpg_hint", "map-pin", ("quest_log", "game_hud", "discord_voice"),
         ("clips", "performance", "music", "gaming_stats"),
         games=("baldur s gate", "the witcher", "elden ring", "cyberpunk", "the elder scrolls", "diablo", "path of exile", "final fantasy", "world of warcraft")),
    Pack("focus", "core.pack_focus", "core.pack_focus_hint", "leaf", ("focus", "habits", "wind_down"),
         ("screen_time", "study", "deep_work", "tasks", "music"), ("activity",),
         autos=("focusquiet", "pomodoro", "focus", "focusend")),
    Pack("minimal", "core.pack_minimal", "core.pack_minimal_hint", "moon", ("nightstand", "wind_down"), ("big_clock", "weather", "morning", "radio"),
         opens="core.pack_minimal_opens", extra={"trigger": "hours", "from": "21:00", "to": "07:00"},
         autos=("winddown",)),
    Pack("family", "core.tpl_family", "core.pack_family_hint", "group", ("family", "kitchen", "weather"),
         ("agenda", "radio", "multiroom", "home_overview", "habits", "big_clock")),
    Pack("kitchen", "core.tpl_kitchen", "core.pack_kitchen_hint", "fire", ("kitchen", "radio", "weather"), ("music", "multiroom", "family")),
    Pack("homelab", "core.pack_homelab", "core.pack_homelab_hint", "devices", ("services", "servers", "network"),
         ("incident", "grafana_wall", "nas", "performance", "downloads", "security", "game_server"), ("websites", "network", "nas", "docker", "proxmox"), ("docker desktop.exe", "docker desktop.app"),
         autos=("sitedown", "grafanafire")),
    Pack("maker", "core.pack_maker", "core.pack_maker_hint", "layers", ("printer", "workbench"),
         ("focus", "security", "radio", "pc_controls", "weather"), ("printers",), starters.SLICERS, True,
         opens="core.pack_program_hint", front=("Bambu Studio", "OrcaSlicer", "PrusaSlicer", "Cura"),
         autos=("printdone",)),
    program("photoshop", "Photoshop", "palette", ("photoshop", "performance"), ("music", "focus", "pc_controls"), PHOTOSHOP),
    program("premiere", "Premiere Pro", "film", ("premiere", "performance"), ("after_effects", "sound", "focus"), PREMIERE),
    program("vscode", "VS Code", "terminal", ("vscode", "deep_work"), ("agents", "github", "incident"), VSCODE),
    program("excel", "Excel", "chart", ("excel", "meetings"), ("agenda", "focus"), ("excel.exe", "microsoft excel.app")),
    program("powerpoint", "PowerPoint", "tv", ("present", "meetings"), ("agenda", "focus"), ("powerpnt.exe", "microsoft powerpoint.app")),
    program("browser", "core.pack_browser", "globe", ("browser", "music"), ("at_a_glance", "pc_controls"), BROWSERS, "core.pack_browser_hint"),
    program("minecraft", "Minecraft", "puzzle", ("minecraft", "discord_voice"), ("game_server", "clips", "quest_log"), ("javaw.exe", "minecraft.windows.exe"), games=("minecraft",)),
    program("drift", "BeamNG.drive", "car", ("beamng", "drift"), ("cruise", "clips", "music"), ("beamng.drive.x64.exe",), games=("beamng",)),
    program("rally", "core.pack_rally", "map-pin", ("rally", "discord_voice"), ("hot_lap", "clips", "performance", "music"),
            RALLY, front=("DiRT Rally 2.0", "Assetto Corsa Rally"), games=("dirt rally 2", "assetto corsa rally")),
    program("blender", "Blender", "blender", ("blender", "performance"), ("music", "focus"), ("blender.exe",)),
    program("figma", "Figma", "figma", ("figma", "meetings"), ("music", "focus"), ("figma.exe", "figma-linux")),
    program("resolve", "DaVinci Resolve", "resolve", ("resolve", "resolve_color"), ("performance", "pc_controls"), ("resolve.exe", "davinci resolve.app")),
    program("after_effects", "After Effects", "sparkle", ("after_effects", "performance"), ("premiere", "music"),
            ("afterfx.exe", *(f"adobe after effects {year}.app" for year in YEARS))),
    program("illustrator", "Illustrator", "edit", ("illustrator", "photoshop"), ("music", "focus"),
            ("illustrator.exe", *(f"adobe illustrator {year}.app" for year in YEARS))),
    program("jetbrains", "IntelliJ IDEA", "terminal", ("jetbrains", "deep_work"), ("agents", "github", "incident"), JETBRAINS),
    program("audacity", "Audacity", "mic-wave", ("audacity", "sound"), ("podcast", "focus"), ("audacity.exe",)),
)

PACK_BY_ID = {p.id: p for p in PACKS}


# What each of these extensions can fill, for whoever has one of them and not Home Assistant.
HOMES = (("homeassistant", ("home_overview", "rooms", "climate")), ("googlehome", ("google_home", "lights")), ("hue", ("lights",)), ("wled", ("led_strips", "lights")))


def codes():
    """Whether a coding agent left its folder on this PC."""
    return any((Path.home() / folder).is_dir() for folder in (".claude", ".codex", ".gemini", ".config/opencode"))


def first_pages(pack, ctx):
    """The pages picked from the start in a profile. A smart home shows those the user has the devices for, and the apps picked in the first setup go along."""
    ready = [t for pid, pages in HOMES if pid in ctx.ready for t in pages] if pack.id == "smart_home" else ()
    return [*(t for t in list(dict.fromkeys(ready))[:4] or pack.pages if offered(BY_ID[t], ctx) and (t != "calm_agents" or codes())),
            *(["my_apps"] if ctx.chosen and not pack.program and "calm_apps" not in pack.pages else [])]


def watched(pack):
    """The extensions that say when the profile opens."""
    return [cond["path"].split(".")[0] for cond in ((pack.extra or {}).get("when") or {}).get("conds", ())]


def tags(template_id):
    return [p.id for p in PACKS if template_id in p.pages or template_id in p.more]


class Context:
    def __init__(self, host, apps=(), chosen=()):
        self.host = host
        self.apps = list(apps)
        self.chosen = list(chosen)
        self.ready = starters.available(host)
        self.state = host.state
        self.needs, self.declared, self.things = {}, {}, {}

    def installed(self, pid):
        return pid in BUILTIN or pid in self.host.plugins

    def plugin_name(self, pid):
        plugin = self.host.plugins.get(pid)
        if plugin:
            return i18n.t(plugin.name, i18n.folder_of(plugin))
        folder = bundled(pid) / "locales"
        name = i18n.t(f"{pid}.name", folder) if folder.is_dir() else pid
        return pid.capitalize() if name == f"{pid}.name" else name

    def label(self, text):
        if not isinstance(text, str) or "." not in text:
            return text
        pid = text.split(".")[0]
        plugin = self.host.plugins.get(pid)
        # A page can wear the words of an extension this PC doesn't have.
        return i18n.t(text, (plugin.folder if plugin and plugin.folder else bundled(pid)) / "locales")

    def need(self, pid):
        if pid not in self.needs:
            self.needs[pid] = self._need(pid)
        return self.needs[pid]

    # Some extensions look for a program on the disk to answer missing_settings: ask each one once, not once per page.
    def _need(self, pid):
        plugin = self.host.plugins.get(pid)
        return {"id": pid, "name": self.plugin_name(pid), "installed": plugin is not None,
                "enabled": bool(plugin and self.host.enabled(plugin)),
                "setup": bool(plugin and plugin.missing_settings())}


GESTURES = ("actions", "holdActions", "doubleActions")


def _uses(kind, props, off=()):
    found = []
    if "." in kind:
        found.append(kind.split(".")[0])
    for args in (props, props.get("holdSlider") or {}):
        if args.get("control"):
            found.append(args["control"].split(".")[0])
    for gesture in GESTURES:
        for action in deck.walk(props.get(gesture)):
            if "." in str(action.get("do", "")):
                found.append(action["do"].split(".")[0])
    if props.get("text"):
        found.extend(re.findall(r"\{([a-z]+)[._]", str(props["text"])))
    if props.get("path"):
        found.append(re.split(r"[._]", props["path"])[0])
    return [pid for pid in dict.fromkeys(found) if pid not in BUILTIN or pid in off]


def _activity(ctx, props):
    plugin = ctx.host.plugins.get("activity")
    preset = next((p["widget"] for p in getattr(plugin, "presets", ()) if p["widget"].get("report") == props.get("report")), None)
    if not preset:
        return props
    return {**{k: v for k, v in preset.items() if k not in ("type", "w", "h", "x", "y", "id", "label")}, **props}


SAID = {"label", "label2", "label3", "label4", "name", "text", "title", "body", "list"}


# A copy, so a page never shares its lists with the template.
def _said(node, ctx):
    if isinstance(node, dict):
        return {k: ctx.label(v) if k in SAID and isinstance(v, str) else _said(v, ctx) for k, v in node.items()}
    return [_said(v, ctx) for v in node] if isinstance(node, (list, tuple)) else node


# Widgets about one thing of the user: the setting that names it, and the Home Assistant domains it can be.
THINGS = {
    "habits.habit": ("habit", ()), "homeassistant.room": ("area", ()),
    "homeassistant.camera": ("entity", ("camera", "image")), "homeassistant.thermostat": ("entity", ("climate", "water_heater")),
    "homeassistant.alarm": ("entity", ("alarm_control_panel",)), "homeassistant.remote": ("entity", ("media_player",)),
    "homeassistant.player": ("entity", ("media_player",)), "homeassistant.todo": ("entity", ("todo",)),
}


def _things(kind, ctx):
    if kind == "habits.habit":
        return [habit["id"] for habit in (ctx.state.get("habits") or {}).get("list") or ()]
    # Read from the extension itself: its state only holds what the deck already shows.
    home = ctx.host.plugins.get("homeassistant")
    if kind == "homeassistant.room":
        rooms = getattr(home, "by_area", {})
        return sorted(rooms, key=lambda area: -len(rooms[area]))
    raw, registry, domains = getattr(home, "raw", {}), getattr(home, "registry", {}), THINGS[kind][1]
    found = [(eid.split(".")[0], eid) for eid in raw if eid.startswith(tuple(f"{domain}." for domain in domains)) and not (registry.get(eid) or {}).get("hb")]
    return [eid for _, eid in sorted(found, key=lambda x: (
        raw[x[1]]["state"] == "unavailable", domains.index(x[0]), raw[x[1]]["attributes"].get("device_class") != "tv"))]


class NothingFound(Exception):
    """The user has nothing the widget could be about."""


# A template cannot name the user's device: aim at the first one its extension lists, the same one for the whole page.
def _point(kind, args, ctx, aimed):
    pid, _, name = str(args.get("control" if kind == "control" else "do", "")).partition(".")
    plugin = ctx.host.plugins.get(pid)
    if plugin and (pid, kind) not in ctx.declared:
        ctx.declared[pid, kind] = plugin.declared(kind)
    meta = (ctx.declared[pid, kind].get(name) or ({},))[0] if plugin else {}
    fields, where = meta.get("fields", ()), meta.get("value") or meta.get("active") or ""
    # What the page already aims at comes first: an action that sets a colour does not say where its lights are listed.
    args = {**{f["key"]: aimed[pid, f["key"]] for f in fields if "default" not in f and (pid, f["key"]) in aimed},
            **{f["key"]: f["default"] for f in fields if "default" in f and f"{{{f['key']}}}" in where}, **args}
    path = re.fullmatch(r"([\w.]+)\.\{(\w+)\}", where)
    if not path or path[2] in args:
        return args
    known = logic.resolve(ctx.state, path[1])
    if not isinstance(known, dict) or not known:
        raise NothingFound
    return {**args, path[2]: aimed.setdefault((pid, path[2]), next((k for k, v in known.items() if v is not None), next(iter(known))))}


def _aim(kind, props, ctx, aimed):
    out = dict(props)
    if kind in THINGS and THINGS[kind][0] not in props:
        if kind not in ctx.things:
            ctx.things[kind] = _things(kind, ctx)
        thing = next((t for t in ctx.things[kind] if (kind, t) not in aimed), None)
        if thing is None:
            raise NothingFound
        aimed[kind, thing] = out[THINGS[kind][0]] = thing
    if props.get("control"):
        out = _point("control", out, ctx, aimed)
    if props.get("holdSlider"):
        out["holdSlider"] = _point("control", props["holdSlider"], ctx, aimed)
    for gesture in GESTURES:
        if props.get(gesture):
            out[gesture] = [_point("action", action, ctx, aimed) for action in props[gesture]]
    return out


# An extension may leave out a widget: Spotify only has the Jam through its desktop app, so not on Linux.
def _drawn(kind, ctx):
    plugin = ctx.host.plugins.get(kind.partition(".")[0])
    return plugin is None or any(w["type"] == kind for w in plugin.widgets)


def _pick(slot, ctx, aimed):
    while slot[0] == "opt":
        kind, *place, props = slot[1]
        slides = ("slider", props.get("control"))
        # The same slider twice on a page would be one too many.
        uses, other = _uses(kind, props), slot[2]
        # Between two widgets of the same extension, whether it is set up changes nothing.
        if _drawn(kind, ctx) and (all(pid in ctx.ready for pid in uses) or other[0] != "opt" and uses == _uses(other[0], other[5])) and not (kind == "slider" and slides in aimed):
            try:
                found = (kind, *place, _aim(kind, props, ctx, aimed))
                aimed[slides] = True
                return found
            except NothingFound:
                pass
        slot = slot[2]
    try:
        return (*slot[:5], _aim(slot[0], slot[5], ctx, aimed))
    except NothingFound:
        return slot


def _widget(kind, props, ctx, aimed, size=None, **box):
    """None when nothing installed can draw it."""
    uses = _uses(kind, props)
    if not all(ctx.installed(pid) for pid in uses):
        return None
    if kind.startswith("activity."):
        props = _activity(ctx, props)
    # Only English and French have the hour in words.
    if props.get("design") == "words" and i18n.current() not in ("en", "fr"):
        props = {k: v for k, v in props.items() if k != "design"}
    # A large key is read from further away. Three rows are too low for that.
    wide, high = size or (box["w"], box["h"])
    if kind == "button" and high > 3 and wide * high >= 12:
        props = {"textSize": "xl" if wide * high >= 36 else "l", **props}
    widget = {"type": kind, "id": deck.new_id(), **box, **({"requires": uses[0]} if uses else {}),
              **_said({k: v for k, v in props.items() if k != "children"}, ctx)}
    if kind == "stack":
        picked = [_pick(slot, ctx, aimed) for slot in props["children"]]
        widget["children"] = [child for slot in picked if (child := _widget(slot[0], slot[5], ctx, aimed, (wide, high)))]
        if not widget["children"]:
            return None
    return widget


def _slots(template, ctx):
    aimed = {}
    picked = [_pick(slot, ctx, aimed) for slot in template.slots]
    taken = {s[0] for s in picked}
    fallbacks = iter([(k, p) for k, p in FALLBACKS if k not in taken] + [FALLBACKS[1]] * len(picked))
    return [_widget(kind, props, ctx, aimed, x=x, y=y, w=w, h=h) or _widget(*next(fallbacks), ctx, aimed, x=x, y=y, w=w, h=h)
            for kind, x, y, w, h, props in picked]


def sonar_runs(ctx):
    return bool((ctx.state.get("sonar") or {}).get("monitoring"))


def offered(template, ctx):
    # The extension is always there, SteelSeries Sonar is not.
    return template.primary is None or (ctx.installed(template.primary) and (template.primary != "sonar" or sonar_runs(ctx)))


def build(template, ctx):
    if template.primary:
        # Adding the page turns its extension on.
        ctx = copy.copy(ctx)
        ctx.ready = ctx.ready | {template.primary}
    if template.kit:
        widgets = [w for w in template.kit(starters.Kit(ctx.ready, ctx.state, ctx.apps, ctx.chosen)) if w]
    else:
        widgets = _slots(template, ctx)
    page = deck.page(ctx.label(template.name), template.icon, widgets)
    # A page made only of one extension's widgets goes away with that extension, like each of its widgets.
    owners = {w.get("requires") for w in tiles.of(page) if w["type"] != "stack"}
    if template.primary or (len(owners) == 1 and None not in owners):
        page["requires"] = template.primary or owners.pop()
    needs = [template.primary] if template.primary else []
    off = {pid for pid, plugin in ctx.host.plugins.items() if pid in BUILTIN and not ctx.host.enabled(plugin)}
    # The last widget of a stack is what it shows when nothing else is up. The others stay hidden until their extension is on.
    for widget in (w for top in widgets for w in (top, *top.get("children", ())[-1:])):
        needs.extend(pid for pid in _uses(widget["type"], widget, off) if pid not in needs)
    if not template.kit:
        for slot in template.slots:
            if slot[0] != "opt":
                needs.extend(pid for pid in _uses(slot[0], slot[5]) if not ctx.installed(pid) and pid not in needs)
    return page, [ctx.need(pid) for pid in needs]


def _wish(build, wide=1, high=1, spare=False):
    """One item and its size in keys. A spare one is only laid out on a device without dials, where no dial does its job."""
    return (build, wide, high, spare)


def _pc_cpu(x, y, w, h):
    return tile("gauge", x, y, w, h, path="system.cpu", label="core.cpu", max=100, unit="%")


def _level(*box):
    return volume(*box, direction="h")


VOLUME_DIAL = {"mode": "control", "control": "windows.volume", "label": "core.pc_sound", "icon": "volume"}
LIGHT_DIAL = {"mode": "control", "control": "brightness.level", "display": "all", "label": "core.brightness", "icon": "sun"}
# id: (name, icon, extension it is about, wishes for the keys, jobs of the dials from the left)
DECK_PAGES = {
    "pc": ("core.tpl_pc_controls", "monitor", None, (
        _wish(_level, 2, spare=True), _wish(pc_mute), _wish(pc_mic), _wish(lambda *box: tile("media.player", *box), 3),
        _wish(lambda *box: tile("clock", *box), 2), _wish(_pc_cpu, 2), _wish(lambda *box: tile("rings", *box, metrics=["cpu", "ram", "gpu"]), 3)),
        (VOLUME_DIAL, {"mode": "media"}, LIGHT_DIAL, {"mode": "pages"})),
    "music": ("core.tpl_music", "music", "media", (
        _wish(lambda *box: tile("media.player", *box), 4, 2), _wish(_level, 2, spare=True), _wish(pc_mute), _wish(lambda *box: tile("clock", *box), 2)),
        ({"mode": "media"}, VOLUME_DIAL, {"mode": "follow"}, {"mode": "pages"})),
    "discord": ("core.tpl_discord_voice", "discord", "discord", (
        _wish(lambda *box: tile("discord.controls", *box), 3), _wish(lambda *box: tile("discord.voice", *box), 3), _wish(_level, 2, spare=True),
        _wish(lambda *box: tile("discord.soundboard", *box), 3), _wish(lambda *box: tile("discord.lobby", *box), 3)),
        (VOLUME_DIAL, {"mode": "media"}, {"mode": "follow"}, {"mode": "pages"})),
    "live": ("core.tpl_obs_live", "broadcast", "obs", (
        _wish(go_live), _wish(record), _wish(plain_mic), _wish(pc_mute), _wish(_level, 2, spare=True),
        _wish(lambda *box: tile("timer", *box, mode="up"), 2), _wish(_pc_cpu, 2), _wish(lambda *box: tile("media.player", *box), 3)),
        (VOLUME_DIAL, {"mode": "media"}, {"mode": "follow"}, {"mode": "pages"})),
    "health": ("core.tpl_pc_health", "cpu", None, (
        _wish(lambda *box: tile("rings", *box, metrics=["cpu", "ram", "gpu"]), 3), _wish(_pc_cpu, 2),
        _wish(lambda *box: tile("graph", *box, path="system.cpu", label="core.cpu", max=100, unit="%"), 3), _wish(lambda *box: tile("clock", *box), 2)),
        (VOLUME_DIAL, LIGHT_DIAL, {"mode": "follow"}, {"mode": "pages"})),
    "focus": ("core.tpl_focus", "target", None, (
        _wish(lambda *box: tile("pomodoro", *box), 2), _wish(lambda *box: tile("timer", *box, mode="down", minutes=5), 2),
        _wish(lambda *box: tile("clock", *box), 2), _wish(pc_mute), _wish(_level, 2, spare=True), _wish(lambda *box: tile("media.player", *box), 3)),
        (VOLUME_DIAL, {"mode": "media"}, {"mode": "follow"}, {"mode": "pages"})),
}


def deck_pages(ctx):
    return [{"id": pid, "name": i18n.t(page[0]), "icon": page[1]} for pid, page in DECK_PAGES.items() if not page[2] or page[2] in ctx.ready]


def deck_page(pid, ctx, cols, rows, dials=0):
    name, icon, _, wishes, jobs = DECK_PAGES[pid]
    taken, slots = set(), []
    for make, wide, high, spare in wishes:
        while wide and not (spare and dials):
            wide, high = min(wide, cols), min(high, rows)
            spot = next(((col, row) for row in range(rows - high + 1) for col in range(cols - wide + 1)
                         if not {(col + dx, row + dy) for dx in range(wide) for dy in range(high)} & taken), None)
            if spot:
                taken.update((spot[0] + dx, spot[1] + dy) for dx in range(wide) for dy in range(high))
                slots.append(make(spot[0] * 2, spot[1] * 2, wide * 2, high * 2))
                break
            wide -= 1
    page, _ = build(Template(pid, name, "", icon, tuple(slots)), ctx)
    # The last dial turns the pages whatever their number, the others take their jobs from the left.
    knobs = [jobs[-1] if cell == dials - 1 else jobs[cell] if cell < len(jobs) - 1 else {"mode": "follow"} for cell in range(dials)]
    page["widgets"] += [{"id": deck.new_id(), "type": "dial", "x": cell * 2, "y": rows * 2 + 1, "w": 2, "h": 1,
                         **{k: ctx.label(v) if k == "label" else v for k, v in job.items()}}
                        for cell, job in enumerate(knobs)]
    return {**page, "target": "streamdeck", "cols": cols, "rows": rows + bool(dials)}


def owned(pack, games):
    """The games of a launcher that point to the profile, in the order given."""
    plain = lambda name: re.sub(r"[^\w]+", " ", re.sub(r"[™®©]", "", name)).strip().casefold()
    return [name for name in games if pack.games and plain(name).startswith(pack.games)]


def match(pack, ctx, detected, games=()):
    plugins = sum(1 for pid in pack.plugins if pid in ctx.ready and (ctx.host.plugins[pid].opt_in or pid in starters.NEEDS_CONFIG))
    if "sonar" in pack.plugins and sonar_runs(ctx):
        plugins += 1
    plugins = min(plugins, 2)
    picked = {app_name(a.get("process")) for a in ctx.apps if a["path"] in ctx.chosen}
    plugins += 3 * bool(picked & {app_name(a) for a in pack.apps})
    # A program found on this PC says more than the number of extensions a profile can use, and a game says more than a program.
    return plugins + (4 if owned(pack, games) else 2 * bool(detected & {app_name(a) for a in pack.apps}))


def catalogue(ctx, detected=frozenset(), games=()):
    templates = [t for t in TEMPLATES if offered(t, ctx)]
    ids = {t.id for t in templates}
    out = {"profiles": [], "templates": []}
    for pack in PACKS:
        out["profiles"].append({
            "id": pack.id, "name": ctx.label(pack.name), "description": ctx.label(pack.hint), "icon": pack.icon,
            **({"autos": list(pack.autos)} if pack.autos else {}),
            **({"program": True} if pack.program else {}), **({"minimal": True} if pack.minimal else {}),
            **({"opens": {"text": i18n.t(pack.opens, name="{name}"), "names": [i18n.t(n) for n in pack.front]}} if pack.opens else {}),
            "pages": (first := first_pages(pack, ctx)), "more": [t for t in (*pack.pages, *pack.more) if t in ids and t not in first],
            "match": match(pack, ctx, detected, games), "found": owned(pack, games)[:3],
        })
    for template in templates:
        page, needs = build(template, ctx)
        out["templates"].append({"id": template.id, "name": page["name"], "description": ctx.label(template.hint),
                                 "icon": template.icon, "tags": tags(template.id), "needs": needs, "page": page})
    return out


def profile(name, icon, pages, pack=None):
    out = {"id": deck.new_id(), "name": str(name)[:80] or i18n.t("core.profile"), "icon": icon or "layers", "pages": pages, "apps": []}
    if pack and pack.switch:
        out["apps"] = [a.lower() for a in pack.apps]
    else:
        out["trigger"] = "manual"
    return {**out, **copy.deepcopy(pack.extra or {})} if pack else out
