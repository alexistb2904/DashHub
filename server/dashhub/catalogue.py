import re
from dataclasses import dataclass

from . import deck, i18n, logic, starters
from .focus import app_name
from .paths import bundled

COLS, ROWS = 16, 10

BUILTIN = {"flow", "windows", "keyboard", "mouse", "sound", "system", "timer", "api", "brightness"}

# Swapped in, in this order, for a widget whose extension is not installed. A kind already on the page is skipped.
FALLBACKS = (
    ("clock", {"date": False}),
    ("rings", {"metrics": ["cpu", "ram"], "design": "ring"}),
    ("graph", {"path": "system.cpu", "label": "core.cpu", "max": 100, "unit": "%"}),
    ("timer", {"mode": "down", "minutes": 25}),
    ("value", {"label": "core.uptime", "icon": "clock", "text": "{system.uptime}"}),
)


def tile(kind, x, y, w, h, **props):
    return (kind, x, y, w, h, props)


def opt(primary, alternative):
    return ("opt", primary, alternative)


def key(x, y, w, h, action, label, icon, *, active=None, icon_on=None, label_on=None, **args):
    props = {"label": label, "icon": icon, "iconSize": "l", "actions": [{"do": action, **args}]}
    if active:
        props["rules"] = [{"name": label, "conds": [{"path": active, "op": "true"}], "active": True,
                           **({"icon": icon_on} if icon_on else {}), **({"label": label_on} if label_on else {})}]
    return tile("button", x, y, w, h, **props)


def slider(x, y, w, h, control, label, icon, **props):
    return tile("slider", x, y, w, h, control=control, label=label, icon=icon, **props)


def volume(x, y, w, h, **props):
    return slider(x, y, w, h, "windows.volume", "core.pc_sound", "volume", **props)


def brightness(x, y, w, h, **props):
    return slider(x, y, w, h, "brightness.level", "core.brightness", "sun", display="all", **props)


def report(x, y, w, h, name, kind="activity.summary"):
    return tile(kind, x, y, w, h, report=name)


def pc_mic(x, y, w, h):
    return key(x, y, w, h, "windows.mic_mute", "core.mic", "mic", active="windows.mic_muted", icon_on="mic-off")


def pc_mute(x, y, w, h):
    return key(x, y, w, h, "windows.mute", "core.pc_sound", "volume", active="windows.muted", icon_on="volume-off")


def discord_mic(x, y, w, h):
    return opt(key(x, y, w, h, "discord.mute", "core.mic", "mic", active="discord.mute", icon_on="mic-off"), pc_mic(x, y, w, h))


def discord_deafen(x, y, w, h):
    return opt(key(x, y, w, h, "discord.deafen", "core.headset", "headphones", active="discord.deaf", icon_on="headphones-off"),
               pc_mute(x, y, w, h))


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


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    hint: str
    icon: str
    slots: tuple = ()
    kit: object = None
    primary: str = None  # extension a kit page is about; the page is offered only when it is installed


def kit_page(id, name, hint, icon, build, primary=None):
    return Template(id, name, hint, icon, kit=build, primary=primary)


TEMPLATES = (
    kit_page("home", "core.tpl_home", "core.tpl_home_hint", "home", lambda k: k.home()),
    Template("morning", "core.tpl_morning", "core.tpl_morning_hint", "sun", (
        tile("clock", 0, 0, 6, 4),
        tile("weather.now", 6, 0, 5, 4),
        tile("weather.days", 11, 0, 5, 10),
        tile("calendar.agenda", 0, 4, 6, 6),
        tile("reminders.list", 6, 4, 5, 6),
    )),
    Template("pc_controls", "core.tpl_pc_controls", "core.tpl_pc_controls_hint", "monitor", (
        volume(0, 0, 3, 10, design="glass", direction="v"),
        brightness(3, 0, 3, 10, design="glass", direction="v"),
        tile("rings", 6, 0, 10, 4, metrics=["cpu", "ram", "gpu", "disk"], design="card"),
        pc_mute(6, 4, 2, 3), pc_mic(8, 4, 2, 3),
        key(10, 4, 2, 3, "windows.screenshot", "core.screenshot", "camera"),
        key(12, 4, 2, 3, "windows.explorer", "core.file_explorer", "folder"),
        key(14, 4, 2, 3, "windows.task_manager", "core.task_manager_2", "cpu"),
        key(6, 7, 2, 3, "windows.desktop", "core.desktop", "monitor"),
        key(8, 7, 2, 3, "windows.settings", "core.settings", "settings"),
        key(10, 7, 2, 3, "windows.screen_off", "core.screen_off", "eye-off"),
        key(12, 7, 2, 3, "windows.lock", "core.lock", "lock"),
        # A tap by mistake must not put the PC to sleep: only a long press does.
        tile("button", 14, 7, 2, 3, label="core.hold_to_sleep", icon="moon", iconSize="l", actions=[], holdActions=[{"do": "windows.sleep"}]),
    )),
    Template("weather", "core.tpl_weather", "core.tpl_weather_hint", "cloud-sun", (
        tile("weather.now", 0, 0, 6, 4),
        tile("weather.hours", 6, 0, 10, 4),
        tile("weather.days", 0, 4, 6, 6),
        tile("weather.details", 6, 4, 6, 6),
        tile("weather.sun", 12, 4, 4, 3),
        tile("weather.air", 12, 7, 4, 3),
    )),
    Template("game_hud", "core.tpl_game_hud", "core.tpl_game_hud_hint", "gamepad", (
        tile("rings", 0, 0, 8, 4, metrics=["cpu", "gpu", "vram", "ram"], design="card"),
        opt(tile("discord.voice", 8, 0, 8, 7), music(8, 0, 8, 7, "cover")),
        discord_mic(0, 4, 4, 3), discord_deafen(4, 4, 4, 3),
        key(0, 7, 4, 3, "windows.screenshot", "core.screenshot", "camera"),
        volume(4, 7, 4, 3, design="rail", direction="h"),
        music(8, 7, 8, 3, "bar", seek=False),
    )),
    Template("game_library", "core.tpl_game_library", "core.tpl_game_library_hint", "steam", (
        tile("games.library", 0, 0, 11, 8),
        tile("steam.friends", 11, 0, 5, 6),
        tile("rings", 11, 6, 5, 4, metrics=["cpu", "gpu"], design="ring"),
        volume(0, 8, 11, 2, design="rail", direction="h"),
    )),
    kit_page("discord_voice", "core.tpl_discord_voice", "core.tpl_discord_voice_hint", "discord", lambda k: k.voice(), "discord"),
    Template("discord_chat", "core.tpl_discord_chat", "core.tpl_discord_chat_hint", "chat", (
        tile("discord.channel", 0, 0, 10, 10),
        tile("discord.voice", 10, 0, 6, 6, design="grid"),
        tile("discord.controls", 10, 6, 6, 4),
    )),
    Template("party", "core.tpl_party", "core.tpl_party_hint", "group", (
        tile("discord.lobby", 0, 0, 8, 10),
        tile("discord.soundboard", 8, 0, 8, 6),
        tile("discord.controls", 8, 6, 8, 4),
    )),
    Template("performance", "core.tpl_performance", "core.tpl_performance_hint", "speed", (
        tile("rings", 0, 0, 16, 3, metrics=["cpu", "gpu", "ram", "vram"], design="card"),
        tile("graph", 0, 3, 8, 4, path="system.cpu", label="core.cpu", max=100, unit="%"),
        tile("graph", 8, 3, 8, 4, path="system.gpu", label="core.gpu", max=100, unit="%"),
        tile("gauge", 0, 7, 8, 3, path="system.cpu_temp", label="core.cpu_temperature", max=100, unit="°C", alert=85),
        tile("gauge", 8, 7, 8, 3, path="system.gpu_temp", label="core.gpu_temperature", max=100, unit="°C", alert=85),
    )),
    Template("gaming_stats", "core.tpl_gaming_stats", "core.tpl_gaming_stats_hint", "trophy", (
        report(0, 0, 5, 2, "gaming"), report(5, 0, 7, 2, "current_game", "activity.current"), report(12, 0, 4, 2, "gaming_limit"),
        report(0, 2, 16, 3, "gaming_history"),
        report(0, 5, 8, 5, "games"), report(8, 5, 8, 5, "gaming_vs_work"),
    )),
    kit_page("obs_live", "core.tpl_obs_live", "core.tpl_obs_live_hint", "video", lambda k: k.studio("obs", False), "obs"),
    kit_page("streamlabs_live", "core.tpl_streamlabs_live", "core.tpl_streamlabs_live_hint", "film",
             lambda k: k.studio("streamlabs", False), "streamlabs"),
    kit_page("stream_chat", "core.tpl_stream_chat", "core.tpl_stream_chat_hint", "twitch", lambda k: k.twitch(), "twitch"),
    kit_page("stream_standby", "core.tpl_stream_standby", "core.tpl_stream_standby_hint", "timer", lambda k: k.standby(False)),
    Template("stream_stats", "core.tpl_stream_stats", "core.tpl_stream_stats_hint", "pulse", (
        stat(0, 0, 5, 3, "{obs_time.stream}", "obs.stream_time", "broadcast"),
        stat(5, 0, 5, 3, "{twitch.viewers}", "twitch.viewers", "eye"),
        stat(10, 0, 6, 3, "{twitch.followers}", "twitch.followers", "heart"),
        tile("obs.status", 0, 3, 6, 7),
        tile("twitch.events", 6, 3, 10, 7),
    )),
    Template("program", "core.tpl_program", "core.tpl_program_hint", "monitor", (
        tile("obs.monitor", 0, 0, 11, 7, view="program", every="1"),
        tile("obs.status", 11, 0, 5, 4),
        go_live(11, 4, 5, 3),
        record(11, 7, 5, 3),
        tile("obs.scenes", 0, 7, 11, 3),
    )),
    Template("alerts", "core.tpl_alerts", "core.tpl_alerts_hint", "bell", (
        tile("twitch.events", 0, 0, 8, 10),
        tile("streamerbot.events", 8, 0, 8, 6),
        stat(8, 6, 8, 2, "{twitch.viewers}", "twitch.viewers", "eye"),
        stat(8, 8, 8, 2, "{twitch.uptime}", "twitch.uptime", "timer"),
    )),
    kit_page("youtube_live", "core.tpl_youtube_live", "core.tpl_youtube_live_hint", "youtube", lambda k: k.youtube(), "youtube"),
    Template("lights", "core.tpl_lights", "core.tpl_lights_hint", "lightbulb", (
        slider(0, 0, 4, 10, "elgato.brightness", "elgato.brightness", "lightbulb", design="glass", direction="v"),
        opt(slider(4, 0, 4, 10, "hue.brightness", "hue.brightness", "lightbulb", design="glass", direction="v"),
            brightness(4, 0, 4, 10, design="glass", direction="v")),
        key(8, 0, 8, 4, "elgato.light", "elgato.light_action", "lightbulb", mode="toggle"),
        opt(key(8, 4, 8, 3, "hue.light", "hue.light_action", "sun", mode="toggle"),
            key(8, 4, 8, 3, "brightness.up", "core.brightness_up", "sun")),
        tile("clock", 8, 7, 8, 3, date=False),
    )),
    kit_page("record_studio", "core.tpl_record_studio", "core.tpl_record_studio_hint", "record", lambda k: k.studio("obs", True), "obs"),
    kit_page("record_standby", "core.tpl_record_standby", "core.tpl_record_standby_hint", "timer", lambda k: k.standby(True)),
    Template("capture", "core.tpl_capture", "core.tpl_capture_hint", "camera", (
        tile("timer", 0, 0, 8, 4, mode="up", label="core.starter_elapsed"),
        tile("rings", 8, 0, 8, 4, metrics=["disk", "cpu", "gpu"], design="card"),
        record(0, 4, 4, 3),
        key(4, 4, 4, 3, "obs.pause", "core.starter_pause", "pause", active="obs.paused"),
        key(8, 4, 4, 3, "obs.chapter", "obs.chapter", "bookmark"),
        key(12, 4, 4, 3, "obs.split", "obs.split", "scissors"),
        key(0, 7, 4, 3, "obs.save_replay", "core.starter_save_replay", "download"),
        key(4, 7, 4, 3, "windows.screenshot", "core.screenshot", "camera"),
        key(8, 7, 4, 3, "windows.explorer", "core.file_explorer", "folder"),
        pc_mic(12, 7, 4, 3),
    )),
    Template("podcast", "core.tpl_podcast", "core.tpl_podcast_hint", "mic-wave", (
        tile("timer", 0, 0, 7, 4, mode="up", label="core.starter_elapsed"),
        opt(key(7, 0, 4, 4, "sonar.mute", "core.mic", "mic", active="sonar.monitoring.chatCapture.muted", icon_on="mic-off",
                channel="chatCapture", mix="both", op="toggle"), pc_mic(7, 0, 4, 4)),
        record(11, 0, 5, 4),
        opt(tile("discord.voice", 0, 4, 9, 6, design="spotlight"), tile("reminders.list", 0, 4, 9, 6)),
        tile("obs.mixer", 9, 4, 7, 6),
    )),
    Template("call", "core.tpl_call", "core.tpl_call_hint", "headphones", (
        tile("discord.voice", 0, 0, 10, 6, design="grid"),
        tile("discord.controls", 0, 6, 10, 4),
        tile("timer", 10, 0, 6, 4, mode="up", label="core.starter_elapsed"),
        tile("clock", 10, 4, 6, 2, date=False),
        tile("reminders.list", 10, 6, 6, 4),
    )),
    kit_page("mixer", "core.tpl_mixer", "core.tpl_mixer_hint", "sliders", lambda k: k.mixer(k.channels() or starters.CHANNELS), "sonar"),
    kit_page("dev_desk", "core.tpl_dev_desk", "core.tpl_dev_desk_hint", "terminal", lambda k: k.dev()),
    Template("agents", "core.tpl_agents", "core.tpl_agents_hint", "bot", (
        tile("agents.sessions", 0, 0, 10, 10),
        tile("agents.usage", 10, 0, 6, 6),
        tile("notifications.list", 10, 6, 6, 4),
    )),
    Template("github", "core.tpl_github", "core.tpl_github_hint", "branch", (
        tile("github.ci", 0, 0, 8, 6),
        tile("github.prs", 8, 0, 8, 10),
        tile("github.activity", 0, 6, 8, 4),
    )),
    Template("github_inbox", "core.tpl_github_inbox", "core.tpl_github_inbox_hint", "bell", (
        tile("github.inbox", 0, 0, 9, 10),
        tile("github.prs", 9, 0, 7, 6, show="issues"),
        stat(9, 6, 7, 2, "{github.to_review}", "github.reviews_waiting", "eye"),
        stat(9, 8, 7, 2, "{github.red}", "github.red_branches", "pulse"),
    )),
    Template("coding_stats", "core.tpl_coding_stats", "core.tpl_coding_stats_hint", "chart", (
        report(0, 0, 5, 2, "coding"), report(5, 0, 7, 2, "current_project", "activity.current"), report(12, 0, 4, 2, "ai_real"),
        report(0, 2, 16, 3, "coding_heatmap"),
        report(0, 5, 8, 5, "projects"), report(8, 5, 8, 5, "languages"),
    )),
    Template("deep_work", "core.tpl_deep_work", "core.tpl_deep_work_hint", "target", (
        tile("pomodoro", 0, 0, 8, 6),
        tile("agents.sessions", 8, 0, 8, 10),
        music(0, 6, 8, 4, "minimal"),
    )),
    Template("services", "core.tpl_services", "core.tpl_services_hint", "globe", (
        tile("websites.status", 0, 0, 9, 10),
        tile("network.monitor", 9, 0, 7, 6),
        tile("graph", 9, 6, 7, 4, path="system.cpu", label="core.cpu", max=100, unit="%"),
    )),
    Template("network", "core.tpl_network", "core.tpl_network_hint", "wifi", (
        tile("network.monitor", 0, 0, 8, 10),
        tile("network.latency", 8, 0, 4, 4),
        tile("network.loss", 12, 0, 4, 4),
        tile("graph", 8, 4, 8, 3, path="system.net_down", label="network.download", max=100, unit="Mb/s"),
        tile("graph", 8, 7, 8, 3, path="system.net_up", label="network.upload", max=100, unit="Mb/s"),
    )),
    Template("pc_health", "core.tpl_pc_health", "core.tpl_pc_health_hint", "cpu", (
        tile("rings", 0, 0, 8, 5, metrics=["cpu", "ram", "disk"], design="card"),
        tile("graph", 8, 0, 8, 5, path="system.cpu", label="core.cpu", max=100, unit="%"),
        tile("graph", 0, 5, 8, 3, path="system.ram", label="core.memory", max=100, unit="%"),
        stat(8, 5, 4, 3, "{system.uptime}", "core.uptime", "clock"),
        stat(12, 5, 4, 3, "{system.processes}", "core.processes", "app"),
        tile("gauge", 0, 8, 16, 2, path="system.cpu_temp", label="core.cpu_temperature", max=100, unit="°C", alert=85),
    )),
    Template("security", "core.tpl_security", "core.tpl_security_hint", "shield", (
        tile("homeassistant.camera", 0, 0, 10, 7),
        tile("homeassistant.alarm", 10, 0, 6, 4),
        tile("homeassistant.covers", 10, 4, 6, 6),
        tile("homeassistant.activity", 0, 7, 10, 3),
    )),
    Template("agenda", "core.tpl_agenda", "core.tpl_agenda_hint", "calendar", (
        tile("calendar.agenda", 0, 0, 10, 10),
        tile("calendar.month", 10, 0, 6, 6),
        tile("reminders.list", 10, 6, 6, 4),
    )),
    Template("meetings", "core.tpl_meetings", "core.tpl_meetings_hint", "group", (
        tile("calendar.next", 0, 0, 8, 3),
        pc_mic(0, 3, 4, 4), pc_mute(4, 3, 4, 4),
        volume(0, 7, 8, 3, design="rail", direction="h"),
        opt(tile("slack.mentions", 8, 0, 8, 6), tile("notifications.list", 8, 0, 8, 6)),
        opt(tile("mail.unread", 8, 6, 4, 4), tile("timer", 8, 6, 4, 4, mode="down", minutes=30)),
        tile("clock", 12, 6, 4, 4, date=False),
    )),
    Template("inbox", "core.tpl_inbox", "core.tpl_inbox_hint", "send", (
        tile("mail.unread", 0, 0, 6, 5),
        tile("slack.mentions", 6, 0, 10, 10),
        tile("notifications.list", 0, 5, 6, 5),
    )),
    Template("team", "core.tpl_team", "core.tpl_team_hint", "list", (
        tile("trello.board", 0, 0, 10, 10),
        stat(10, 0, 3, 3, "{trello.overdue}", "trello.overdue_cards", "alert"),
        stat(13, 0, 3, 3, "{trello.due_today}", "trello.due_today_cards", "clock"),
        opt(tile("slack.mentions", 10, 3, 6, 7), tile("notifications.list", 10, 3, 6, 7)),
    )),
    Template("time_zones", "core.tpl_time_zones", "core.tpl_time_zones_hint", "globe", (
        tile("worldclock", 0, 0, 10, 10, zones=["Europe/London", "America/New_York", "America/Los_Angeles", "Asia/Tokyo"]),
        tile("clock", 10, 0, 6, 6, design="analog"),
        opt(tile("calendar.next", 10, 6, 6, 4), tile("timer", 10, 6, 6, 4, mode="down", minutes=30)),
    )),
    Template("study", "core.tpl_study", "core.tpl_study_hint", "note", (
        tile("pomodoro", 0, 0, 9, 6),
        tile("reminders.list", 9, 0, 7, 10),
        music(0, 6, 9, 4, "minimal"),
    )),
    Template("week", "core.tpl_week", "core.tpl_week_hint", "calendar", (
        tile("calendar.month", 0, 0, 8, 10),
        tile("calendar.agenda", 8, 0, 8, 6),
        tile("habits.today", 8, 6, 8, 4),
    )),
    Template("screen_time", "core.tpl_screen_time", "core.tpl_screen_time_hint", "pie-chart", (
        report(0, 0, 6, 2, "screen"), report(6, 0, 6, 2, "current_activity", "activity.current"), report(12, 0, 4, 2, "daily_goal"),
        report(0, 2, 8, 4, "categories"), report(8, 2, 8, 4, "applications"),
        report(0, 6, 16, 4, "timeline", "activity.timeline"),
    )),
    Template("habits", "core.tpl_habits", "core.tpl_habits_hint", "fire", (
        tile("habits.calendar", 0, 0, 11, 6),
        tile("habits.today", 11, 0, 5, 10),
        tile("pomodoro", 0, 6, 6, 4),
        tile("clock", 6, 6, 5, 4),
    )),
    Template("home_overview", "core.tpl_home_overview", "core.tpl_home_overview_hint", "home", (
        tile("homeassistant.home", 0, 0, 10, 6),
        tile("homeassistant.thermostat", 10, 0, 6, 3),
        tile("weather.now", 10, 3, 6, 3),
        tile("homeassistant.scenes", 0, 6, 10, 4),
        tile("homeassistant.lights", 10, 6, 6, 4),
    )),
    Template("rooms", "core.tpl_rooms", "core.tpl_rooms_hint", "sofa", (
        tile("homeassistant.room", 0, 0, 8, 5), tile("homeassistant.room", 8, 0, 8, 5),
        tile("homeassistant.room", 0, 5, 8, 5), tile("homeassistant.room", 8, 5, 8, 5),
    )),
    Template("climate", "core.tpl_climate", "core.tpl_climate_hint", "thermometer", (
        tile("homeassistant.thermostat", 0, 0, 8, 4),
        tile("homeassistant.energy", 0, 4, 8, 6),
        tile("weather.details", 8, 0, 8, 6),
        tile("weather.hours", 8, 6, 8, 4),
    )),
    Template("google_home", "core.tpl_google_home", "core.tpl_google_home_hint", "speaker", (
        tile("googlehome.home", 0, 0, 10, 6),
        tile("googlehome.thermostat", 10, 0, 6, 3),
        tile("googlehome.scenes", 10, 3, 6, 3),
        tile("googlehome.speakers", 0, 6, 8, 4),
        tile("googlehome.lights", 8, 6, 8, 4),
    )),
    Template("living_room", "core.tpl_living_room", "core.tpl_living_room_hint", "tv", (
        tile("homeassistant.player", 0, 0, 10, 6),
        tile("homeassistant.remote", 10, 0, 6, 6),
        tile("homeassistant.scenes", 0, 6, 10, 4),
        tile("homeassistant.covers", 10, 6, 6, 4),
    )),
    kit_page("music", "core.tpl_music", "core.tpl_music_hint", "music", lambda k: k.music()[1], "media"),
    Template("lyrics", "core.tpl_lyrics", "core.tpl_lyrics_hint", "type", (
        tile("media.lyrics", 0, 0, 16, 7, style="karaoke"),
        music(0, 7, 16, 3, "bar"),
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
        tile("jellyfin.now", 0, 0, 10, 6),
        brightness(10, 0, 6, 3, design="rail", direction="h"),
        volume(10, 3, 6, 3, design="rail", direction="h"),
        tile("jellyfin.shelf", 0, 6, 16, 4, list="resume"),
    )),
    Template("printer", "core.tpl_printer", "core.tpl_printer_hint", "layers", (
        tile("printers.status", 0, 0, 10, 6),
        opt(tile("homeassistant.camera", 10, 0, 6, 6), tile("rings", 10, 0, 6, 6, metrics=["cpu", "ram"], design="card")),
        tile("timer", 0, 6, 6, 4, mode="up", label="core.starter_elapsed"),
        tile("reminders.list", 6, 6, 6, 4),
        tile("clock", 12, 6, 4, 4, date=False),
    )),
    Template("workbench", "core.tpl_workbench", "core.tpl_workbench_hint", "settings", (
        music(0, 0, 10, 6, "classic"),
        volume(10, 0, 6, 6, design="seg", direction="v"),
        tile("timer", 0, 6, 5, 4, mode="down", minutes=10),
        tile("timer", 5, 6, 5, 4, mode="up", label="core.starter_elapsed"),
        tile("clock", 10, 6, 6, 4),
    )),
    Template("focus", "core.tpl_focus", "core.tpl_focus_hint", "timer", (
        tile("pomodoro", 0, 0, 10, 7),
        tile("clock", 10, 0, 6, 4),
        tile("reminders.list", 10, 4, 6, 6),
        music(0, 7, 10, 3, "bar"),
    )),
    Template("wind_down", "core.tpl_wind_down", "core.tpl_wind_down_hint", "moon", (
        tile("clock", 0, 0, 8, 6, design="words"),
        tile("weather.sun", 8, 0, 8, 3),
        tile("weather.moon", 8, 3, 8, 3),
        brightness(0, 6, 8, 4, design="glass", direction="h"),
        music(8, 6, 8, 4, "minimal"),
    )),
    Template("nightstand", "core.tpl_nightstand", "core.tpl_nightstand_hint", "moon", (
        tile("clock", 0, 0, 16, 7),
        tile("weather.now", 0, 7, 8, 3),
        brightness(8, 7, 8, 3, design="rail", direction="h"),
    )),
    Template("low_light", "core.tpl_low_light", "core.tpl_low_light_hint", "sun", (
        brightness(0, 0, 8, 6),
        volume(8, 0, 8, 6),
        tile("clock", 0, 6, 16, 4, date=False),
    )),
    Template("big_clock", "core.tpl_big_clock", "core.tpl_big_clock_hint", "clock", (
        tile("clock", 0, 0, 10, 10, design="analog"),
        tile("weather.days", 10, 0, 6, 10),
    )),
)

BY_ID = {t.id: t for t in TEMPLATES}

# Template IDs of the first catalogue, still accepted by POST /api/admin/starter.
ALIASES = {"code": "github", "games": "game_library", "status": "services", "maker": "printer", "home": "home_overview"}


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


PACKS = (
    Pack("everyday", "core.pack_everyday", "core.pack_everyday_hint", "home",
         ("home", "music", "morning"), ("pc_controls", "weather", "agenda", "discord_voice", "focus", "nightstand", "screen_time")),
    Pack("gamer", "core.pack_gamer", "core.pack_gamer_hint", "gamepad",
         ("game_hud", "game_library", "discord_voice"),
         ("performance", "party", "discord_chat", "gaming_stats", "mixer", "music", "capture"),
         ("games", "steam"), (*starters.STEAM, *starters.DISCORD), True),
    Pack("streamer", "core.pack_streamer", "core.pack_streamer_hint", "broadcast",
         ("obs_live", "stream_chat", "stream_standby"),
         ("stream_stats", "program", "alerts", "streamlabs_live", "lights", "youtube_live", "mixer"),
         ("obs", "streamlabs", "twitch", "youtube", "streamerbot"), (*starters.OBS, *starters.STREAMLABS), True),
    Pack("creator", "core.pack_creator", "core.pack_creator_hint", "record",
         ("record_studio", "record_standby", "capture"), ("program", "youtube_live", "lights", "performance", "music"),
         ("obs", "youtube"), starters.OBS),
    Pack("podcast", "core.pack_podcast", "core.pack_podcast_hint", "mic-wave",
         ("podcast", "call", "mixer"), ("record_standby", "lights", "discord_voice", "agenda"), ("sonar", "voicemeeter")),
    Pack("developer", "core.pack_developer", "core.pack_developer_hint", "terminal",
         ("dev_desk", "agents", "github"), ("github_inbox", "coding_stats", "deep_work", "services", "pc_health", "inbox", "music"),
         ("github",), starters.EDITORS, True),
    Pack("homelab", "core.pack_homelab", "core.pack_homelab_hint", "devices",
         ("services", "network", "pc_health"), ("security", "github", "agents", "climate"), ("websites", "network")),
    Pack("office", "core.pack_office", "core.pack_office_hint", "send",
         ("agenda", "meetings", "inbox"), ("team", "time_zones", "focus", "screen_time", "morning"),
         ("calendar", "mail", "slack", "trello")),
    Pack("student", "core.pack_student", "core.pack_student_hint", "note",
         ("study", "week", "screen_time"), ("habits", "focus", "music", "agenda", "nightstand"), ("calendar", "activity")),
    Pack("smart_home", "core.pack_smart_home", "core.pack_smart_home_hint", "sofa",
         ("home_overview", "rooms", "climate"), ("security", "living_room", "google_home", "weather", "nightstand"),
         ("homeassistant", "googlehome", "hue")),
    Pack("media", "core.pack_media", "core.pack_media_hint", "film",
         ("music", "cinema", "lyrics"), ("spotify", "spotify_library", "living_room", "mixer", "low_light", "big_clock"),
         ("spotify", "jellyfin"), ("spotify",)),
    Pack("maker", "core.pack_maker", "core.pack_maker_hint", "layers",
         ("printer", "workbench"), ("focus", "security", "music", "pc_controls", "weather"), ("printers",)),
    Pack("focus", "core.pack_focus", "core.pack_focus_hint", "leaf",
         ("focus", "habits", "wind_down"), ("screen_time", "study", "deep_work", "nightstand", "music"), ("activity",)),
    Pack("minimal", "core.pack_minimal", "core.pack_minimal_hint", "moon",
         ("nightstand", "big_clock"), ("low_light", "wind_down", "weather", "morning")),
)

PACK_BY_ID = {p.id: p for p in PACKS}


def tags(template_id):
    return [p.id for p in PACKS if template_id in p.pages or template_id in p.more]


class Context:
    def __init__(self, host, apps=()):
        self.host = host
        self.apps = list(apps)
        self.ready = starters.available(host)
        self.state = host.state

    def installed(self, pid):
        return pid in BUILTIN or pid in self.host.plugins

    def plugin_name(self, pid):
        plugin = self.host.plugins.get(pid)
        if plugin:
            return i18n.t(plugin.name, plugin.folder / "locales" if plugin.folder else None)
        folder = bundled(pid) / "locales"
        name = i18n.t(f"{pid}.name", folder) if folder.is_dir() else pid
        return pid.capitalize() if name == f"{pid}.name" else name

    def label(self, text):
        if not isinstance(text, str) or "." not in text:
            return text
        plugin = self.host.plugins.get(text.split(".")[0])
        return i18n.t(text, plugin.folder / "locales" if plugin and plugin.folder else None)

    def need(self, pid):
        plugin = self.host.plugins.get(pid)
        return {"id": pid, "name": self.plugin_name(pid), "installed": plugin is not None,
                "enabled": bool(plugin and self.host.enabled(plugin)),
                "setup": bool(plugin and plugin.missing_settings())}


def _uses(kind, props, off=()):
    found = []
    if "." in kind:
        found.append(kind.split(".")[0])
    if props.get("control"):
        found.append(props["control"].split(".")[0])
    for action in deck.walk(props.get("actions")):
        if "." in str(action.get("do", "")):
            found.append(action["do"].split(".")[0])
    found.extend(re.findall(r"\{([a-z]+)[._]", str(props.get("text") or "")))
    return [pid for pid in dict.fromkeys(found) if pid not in BUILTIN or pid in off]


def _activity(ctx, props):
    plugin = ctx.host.plugins.get("activity")
    preset = next((p["widget"] for p in getattr(plugin, "presets", ()) if p["widget"].get("report") == props.get("report")), None)
    if not preset:
        return props
    return {**{k: v for k, v in preset.items() if k not in ("type", "w", "h", "x", "y", "id", "label")}, **props}


def _slots(template, ctx):
    picked = []
    for slot in template.slots:
        while slot[0] == "opt":
            primary, alternative = slot[1], slot[2]
            slot = primary if all(pid in ctx.ready for pid in _uses(primary[0], primary[5])) else alternative
        picked.append(slot)
    taken = {s[0] for s in picked}
    fallbacks = iter([(k, p) for k, p in FALLBACKS if k not in taken] + [FALLBACKS[1]] * len(picked))
    out, aimed = [], {}
    for kind, x, y, w, h, props in picked:
        if not all(ctx.installed(pid) for pid in _uses(kind, props)):
            kind, props = next(fallbacks)
        elif kind.startswith("activity."):
            props = _activity(ctx, props)
        widget = {"type": kind, "id": deck.new_id(), "x": x, "y": y, "w": w, "h": h,
                  **{k: ctx.label(v) if k in ("label", "name") else v for k, v in props.items()}}
        if uses := _uses(kind, props):
            widget.setdefault("requires", uses[0])
        _aim(widget, ctx, aimed)
        out.append(widget)
    for widget in out:
        for rule in widget.get("rules", ()):
            rule["name"] = ctx.label(rule["name"])
            if "label" in rule:
                rule["label"] = ctx.label(rule["label"])
    return out


# A template cannot name the user's device: aim the widget at the first one its extension lists, the same one for the whole page.
def _aim(widget, ctx, aimed):
    actions = widget.get("actions") or [None]
    kind, args = ("control", widget) if widget.get("control") else ("action", actions[0])
    if not isinstance(args, dict):
        return
    pid, _, name = (args["control"] if kind == "control" else args.get("do", "")).partition(".")
    plugin = ctx.host.plugins.get(pid)
    meta = (plugin.declared(kind).get(name) or ({},))[0] if plugin else {}
    path = re.fullmatch(r"([\w.]+)\.\{(\w+)\}", meta.get("value") or meta.get("active") or "")
    if not path or path[2] in args or any(f["key"] == path[2] and "default" in f for f in meta.get("fields", ())):
        return
    known = logic.resolve(ctx.state, path[1])
    if not isinstance(known, dict) or not known:
        return
    target = aimed.setdefault((pid, path[2]), next((k for k, v in known.items() if v is not None), next(iter(known))))
    if kind == "control":
        widget[path[2]] = target
    else:
        widget["actions"] = [{**args, path[2]: target}, *actions[1:]]


def offered(template, ctx):
    return template.kit is None or template.primary is None or ctx.installed(template.primary)


def build(template, ctx):
    if template.kit:
        enabled = ctx.ready | ({template.primary} if template.primary else set())
        widgets = [w for w in template.kit(starters.Kit(enabled, ctx.state, ctx.apps)) if w]
    else:
        widgets = _slots(template, ctx)
    page = deck.page(template.name, template.icon, widgets)
    # A page made only of one extension's widgets goes away with that extension, like each of its widgets.
    owners = {w.get("requires") for w in widgets}
    if template.primary or (len(owners) == 1 and None not in owners):
        page["requires"] = template.primary or owners.pop()
    needs = [template.primary] if template.primary else []
    off = {pid for pid, plugin in ctx.host.plugins.items() if pid in BUILTIN and not ctx.host.enabled(plugin)}
    for widget in widgets:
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
        _wish(go_live), _wish(record), _wish(discord_mic), _wish(pc_mute), _wish(_level, 2, spare=True),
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


def match(pack, ctx, detected):
    plugins = sum(1 for pid in pack.plugins if pid in ctx.ready and (ctx.host.plugins[pid].opt_in or pid in starters.NEEDS_CONFIG))
    if "sonar" in pack.plugins and (ctx.state.get("sonar") or {}).get("monitoring"):
        plugins += 1
    return plugins * 2 + (1 if detected & {app_name(a) for a in pack.apps} else 0)


def catalogue(ctx, detected=frozenset()):
    templates = [t for t in TEMPLATES if offered(t, ctx)]
    ids = {t.id for t in templates}
    out = {"profiles": [], "templates": []}
    for pack in PACKS:
        out["profiles"].append({
            "id": pack.id, "name": i18n.t(pack.name), "description": i18n.t(pack.hint), "icon": pack.icon,
            "pages": [t for t in pack.pages if t in ids], "more": [t for t in pack.more if t in ids],
            "match": match(pack, ctx, detected),
        })
    for template in templates:
        page, needs = build(template, ctx)
        out["templates"].append({"id": template.id, "name": page["name"], "description": i18n.t(template.hint),
                                 "icon": template.icon, "tags": tags(template.id), "needs": needs, "page": page})
    return out


def profile(name, icon, pages, pack=None):
    out = {"id": deck.new_id(), "name": str(name)[:80] or i18n.t("core.profile"), "icon": icon or "layers", "pages": pages, "apps": []}
    if pack and pack.switch:
        out["apps"] = [a.lower() for a in pack.apps]
    else:
        out["trigger"] = "manual"
    return out
