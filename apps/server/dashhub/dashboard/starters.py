"""The first deck, made from the extensions that are ready on this PC. The pages people add later are in catalogue.py."""
from . import deck
from ..core import i18n
from ..platform.focus import app_name

DISCORD = ("discord.exe", "discord", "discordptb.exe", "discordcanary.exe", "discord ptb", "discord canary", "com.discordapp.discord")
OBS = ("obs64.exe", "obs32.exe", "obs.exe", "obs", "OBS.app", "obs studio", "com.obsproject.Studio")
STREAMLABS = ("streamlabs obs.exe", "streamlabs desktop.exe", "streamlabs.exe", "streamlabs-desktop")
STEAM = ("steam.exe", "steam", "Steam.app")
# The launchers, each with the extension that reads its games.
STORES = {
    "steam": STEAM,
    "epic": ("epicgameslauncher.exe", "epic games launcher"),
    "gog": ("galaxyclient.exe", "gog galaxy"),
    "ea": ("ea app", "ea", "eadesktop.exe", "ealauncher.exe"),
    "ubisoft": ("ubisoft connect", "ubisoftconnect.exe", "upc.exe"),
    "battlenet": ("battle.net.exe", "battle.net", "battle.net launcher.exe"),
    "riot": ("riotclientservices.exe", "riot client"),
    "rockstar": ("rockstar games launcher",),
    "heroic": ("heroic", "heroic games launcher"),
    "lutris": ("lutris",),
    "amazon": ("amazon games",),
    "itch": ("itch",),
    "xbox": (),  # Windows comes with its app: only its games tell
}
LAUNCHERS = (*(name for names in STORES.values() for name in names), "playnite")
SLICERS = ("bambu-studio.exe", "bambu studio", "bambustudio.app", "orca-slicer.exe", "orcaslicer", "orcaslicer.app", "prusa-slicer.exe", "prusaslicer.app",
           "ultimaker-cura.exe", "ultimaker cura", "ultimaker cura.app", "creality print")
EDITORS = ("code.exe", "code", "Visual Studio Code.app", "com.microsoft.VSCode", "code - insiders.exe", "code-insiders",
           "Visual Studio Code - Insiders.app", "codium.exe", "vscodium", "cursor.exe", "Cursor.app", "windsurf.exe",
           "Windsurf.app", "idea64.exe", "idea", "IntelliJ IDEA.app", "pycharm64.exe", "pycharm", "PyCharm.app")

PROFILES = {
    "general": ("core.starter_general", "gamepad", (*STEAM, *DISCORD)),
    "dev": ("core.starter_dev", "terminal", EDITORS),
    "stream": ("core.starter_stream", "broadcast", (*OBS, *STREAMLABS)),
    "record": ("core.starter_record", "record", ()),
}

APPS = {
    "discord": DISCORD,
    "agents": ("claude", "codex", "opencode"),
    "obs": OBS,
    "streamlabs": STREAMLABS,
    "twitch": (),
    "youtube": (),
    "spotify": ("spotify",),
    "sonar": (),
    "homeassistant": (),
    "elgato": (),
    "hue": (),
    "weather": (),
    "streamdeck": ("streamdeck", "stream deck"),
    "games": LAUNCHERS,
    "simracing": (),
    "docker": ("docker desktop",),
    "github": ("githubdesktop", "github desktop"),
    "jellyfin": ("jellyfin media player", "jellyfinmediaplayer", "jellyfin server"),
    "kodi": ("kodi",),
    "linear": ("linear",),
    "meetings": ("zoom", "zoom workplace", "ms-teams", "teams", "microsoft teams"),
    "plex": ("plex", "plex media server"),
    "presentation": ("powerpnt", "powerpoint", "microsoft powerpoint"),
    "printers": SLICERS,
    "slack": ("slack",),
    "streamerbot": ("streamer.bot",),
    "tailscale": ("tailscale", "tailscale-ipn"),
    "todoist": ("todoist",),
    "torrents": ("qbittorrent", "transmission", "transmission-qt"),
    "trello": ("trello",),
    "voicemeeter": ("voicemeeter", "voicemeeterpro", "voicemeeter8"),
    **STORES,
}
# Found on the PC, but left for the owner to tick.
ASKED_FOR = {"obs", "streamlabs"}
# Useful to anyone, with no program to find first.
EVERYDAY = ("calendar", "websites", "weather", "reminders", "notes", "notifications", "battery", "radio")

NEEDS_CONFIG = {
    "discord": ("client_id",), "weather": ("city",), "streamlabs": ("token",),
    "twitch": ("client_id",), "youtube": ("client_id", "client_secret"), "spotify": ("client_id",),
    "homeassistant": ("token",),
}

# What people know and open every day, the names of a program on each system side by side. The first setup offers these before the rest of the PC.
POPULAR = (
    "spotify", "discord", "steam", "google chrome", "chrome", "google-chrome", "safari", "msedge", "microsoft edge", "firefox", "org.mozilla.firefox", "brave", "brave browser",
    "opera", "vivaldi", "arc", "zen", "whatsapp", "telegram", "messages", "slack", "ms-teams", "microsoft teams", "zoom", "zoom.us", "outlook", "olk", "microsoft outlook",
    "thunderbird", "mail", "winword", "microsoft word", "excel", "microsoft excel", "powerpnt", "microsoft powerpoint", "onenote", "notion", "obsidian", "claude", "chatgpt",
    "applemusic", "music", "deezer", "tidal", "vlc", "plex", "netflix", "obs64", "obs", "streamlabs obs", "code", "visual studio code", "cursor", "devenv", "idea64", "studio64",
    "zed", "githubdesktop", "github desktop", "docker desktop", "figma", "photoshop", "illustrator", "adobe premiere pro", "afterfx", "capcut", "resolve", "davinci resolve",
    "blender", "blender-launcher", "epicgameslauncher", "epic games launcher", "battle.net launcher", "battle.net", "ealauncher", "eadesktop", "ubisoftconnect", "galaxyclient",
    "riotclientservices", "launcherpatcher", "robloxplayerbeta", "roblox", "minecraftlauncher", "minecraft", "curseforge", "heroic", "lutris",
)

CHANNELS = (("master", "core.master", "volume"), ("game", "core.game", "gamepad"), ("chatRender", "core.chat", "chat"),
            ("chatCapture", "core.mic", "mic"), ("media", "core.media", "music"))


def programs(installed, running=frozenset()):
    """The programs of this PC, one entry each: those people know first, and among them those that run right now."""
    plain = lambda app, name: (not app["name"].casefold().startswith(name), len(app["name"]))
    rank = {name: i for i, name in enumerate(POPULAR)}
    extension = {app_name(alias): pid for pid, aliases in APPS.items() for alias in aliases}
    best = {}
    for app in installed:
        # A Mac app or a Flatpak runs as com.spotify.client: the name people read tells which one it is.
        names = [n for n in (app_name(app.get("process")), app_name(app["name"])) if n]
        name = next((n for n in names if n in rank or n in extension), names[0])
        # Several shortcuts can open one program: its own comes before its safe mode and its settings.
        if name not in best or plain(app, name) < plain(best[name], name):
            best[name] = app
    order = sorted(best, key=lambda name: (name not in rank, name in rank and name not in running, rank.get(name, 0), best[name]["name"].casefold()))
    return [{"name": best[n]["name"], "path": best[n]["path"], "process": best[n].get("process", ""), "icon": best[n].get("exe") or best[n]["path"], "known": n in rank,
             **({"plugin": extension[n]} if n in extension else {})} for n in order]


def _configured(plugin):
    if getattr(plugin, "desktop_mode", False):
        return True
    # Not every missing setting counts: some only matter to one widget. No required one, no call: a few extensions look on the disk to answer.
    required = {f["key"] for f in plugin.settings if f.get("required")}
    return all(plugin.config.get(k) for k in NEEDS_CONFIG.get(plugin.id, ())) and not (required and required.intersection(plugin.missing_settings()))


def available(host):
    return {p.id for p in host.plugins.values() if host.enabled(p) and _configured(p)}


def restore(current, defaults):
    kept = [p for p in current.get("pages", []) if p.get("target")]
    return {**current, "pages": [*defaults["pages"], *kept], "profiles": defaults["profiles"],
            "defaultProfile": defaults.get("defaultProfile")}


def when(path, op="true", value=None):
    return {"path": path, "op": op, **({} if value is None else {"value": value})}


def state(name, *conds, join="and", **props):
    """One more face of a button. The first one whose conditions hold is shown."""
    return {"name": name, "label": name, "join": join, "conds": list(conds), "active": True, **props}


class Kit:
    def __init__(self, enabled, state, apps=(), chosen=()):
        by_path = {app["path"]: app for app in apps}
        self.chosen = [by_path[path] for path in chosen if path in by_path]
        self.apps = apps
        self.enabled = set(enabled)
        self.state = state or {}
        self.installed = {}
        for app in apps:
            self.installed.setdefault(app_name(app.get("process")), app)
        self.pc = "windows" in self.enabled  # Linux exposes the portable PC actions under the same ID.
        self.media = "media" in self.enabled
        self.spotify = "spotify" in self.enabled
        self.discord = "discord" in self.enabled

    def w(self, kind, x, y, width, height, **props):
        if "label" in props:
            props["label"] = i18n.t(props["label"])
        if "." in kind:
            props.setdefault("requires", kind.split(".")[0])
        return {"id": deck.new_id(), "type": kind, "x": x, "y": y, "w": width, "h": height, **props}

    def key(self, x, y, width, height, label, icon, action, *, active=None, icon_on=None, label_on=None, **args):
        props = {"label": label, "icon": icon, "iconSize": "l", "requires": action.split(".")[0],
                 "actions": [{"do": action, **args}]}
        if active:
            props["rules"] = [{"name": i18n.t(label), "conds": [{"path": active, "op": "true"}], "active": True,
                               **({"icon": icon_on} if icon_on else {}), **({"label": i18n.t(label_on)} if label_on else {})}]
        return self.w("button", x, y, width, height, **props)

    def button(self, x, y, width, height, label, icon, *actions, rules=(), **props):
        said = [{k: i18n.t(v) if k in ("name", "label") else v for k, v in rule.items()} for rule in rules]
        return self.w("button", x, y, width, height, label=label, icon=icon, iconSize="l", requires=actions[0]["do"].split(".")[0],
                      actions=list(actions), **({"rules": said} if said else {}), **props)

    def stack(self, x, y, width, height, *kids, **props):
        """The first child whose condition holds is shown. With none, the neighbour named by giveTo takes the room."""
        kids = [kid for kid in kids if kid]
        if len(kids) == 1 and not kids[0][1]:
            return self.w(kids[0][0], x, y, width, height, **kids[0][2])
        children = [{"id": deck.new_id(), "type": kind, **({"requires": kind.split(".")[0]} if "." in kind else {}), **more, **({"showWhen": show} if show else {})}
                    for kind, show, more in kids]
        return self.w("stack", x, y, width, height, mode="first", children=children, **props)

    def volume(self, x, y, width, height, control="windows.volume", label="core.pc_sound", icon="volume", **props):
        return self.w("slider", x, y, width, height, control=control, label=label, icon=icon,
                      requires=control.split(".")[0], **props)

    def player(self, x, y, width, height, fallback, **props):
        if self.spotify:
            return self.w("spotify.player", x, y, width, height, **props)
        return self.w("media.player", x, y, width, height, **props) if self.media else fallback

    def clock(self, x, y, width, height):
        return self.w("clock", x, y, width, height)

    def rings(self, x, y, width, height, *metrics, design="large"):
        return self.w("rings", x, y, width, height, metrics=list(metrics), design=design)

    def capture(self, x, y, width, height):
        return self.key(x, y, width, height, "core.screenshot", "camera", "windows.screenshot")

    def launch(self, x, y, width, height, processes, fallback, icon="app"):
        app = next((self.installed[name] for process in processes if (name := app_name(process)) in self.installed), None)
        return self.open(x, y, width, height, app, icon) if app else fallback

    def open(self, x, y, width, height, app, icon="app"):
        label = "VSCode" if app_name(app["process"]) in ("code", "visual studio code", "com.microsoft.vscode") else app["name"]
        return self.key(x, y, width, height, label, icon, "windows.app",
                        path=app["path"], process=app["process"], mode="open")

    def favourites(self, count):
        """The apps picked in the first setup, else those most people would pick."""
        return (self.chosen or [app for app in programs(self.apps) if app["known"]])[:count]

    def shortcuts(self, y, height, count=3, width=4):
        """A row of apps. Without as many on this PC, keys that always work."""
        spare = [("core.file_explorer", "folder", "windows.explorer"), ("core.screenshot", "camera", "windows.capture"), ("core.lock", "lock", "windows.lock"), ("core.screen_off", "moon", "windows.screen_off")]
        apps = self.favourites(count)
        keys = [self.open(i * width, y, width, height, app) for i, app in enumerate(apps)]
        return [*keys, *(self.key(i * width, y, width, height, *spare[i - len(apps)]) for i in range(len(apps), count))]

    def programs(self, x, y, width, height, count, **props):
        """The apps picked in the first setup, in one tile. The library it opens them from is made when the page is added."""
        apps = self.favourites(count) if "games" in self.enabled else []
        return self.w("games.programs", x, y, width, height, tap="launch", count=20,
                      apps=[{"id": f"app:{i}", "name": app["name"], "path": app["path"], "process": app["process"], "state": "ready", "fit": "logo"}
                            for i, app in enumerate(apps)], **props) if len(apps) > 2 else None

    def dock(self, y):
        return self.programs(0, y, 16, 10 - y, 10, layout="dock", names=False)

    def my_apps(self):
        apps = self.favourites(12)
        if not apps:
            return [*(self.shortcuts(0, 5) if self.pc else [self.rings(0, 0, 12, 5, "cpu", "ram", "disk")]), self.clock(12, 0, 4, 5), self.player(0, 5, 16, 5, self.clock(0, 5, 16, 5))]
        rows = -(-len(apps) // 4)
        tops = [0, 5] if rows < 3 else [0, 4, 7]
        heights = [5, 5] if rows < 3 else [4, 3, 3]
        left = rows * 4 - len(apps)
        return [
            *(self.open(i % 4 * 4, tops[i // 4], 4, heights[i // 4], app) for i, app in enumerate(apps)),
            self.clock(16 - left * 4, tops[rows - 1], left * 4, heights[rows - 1]) if left else None,
            self.player(0, 5, 16, 5, self.clock(0, 5, 16, 5), design="ambient") if rows == 1 else None,
        ]

    def calm_home(self):
        dock = self.dock(7)
        room = 7 if dock else 6
        playing = {"join": "or", "conds": [when("media.has"), *([when("spotify.track")] if self.spotify else [])]}
        return [
            self.clock(0, 0, 9, room),
            # Who is in the call, else the song, else the weather. With none of them, the clock takes the whole page.
            self.stack(9, 0, 7, room,
                       ("discord.voice", when("discord.channel"), {"design": "faces", "names": True}) if self.discord else None,
                       ("spotify.player" if self.spotify else "media.player", playing, {"design": "ambient"}) if self.spotify or self.media else None,
                       ("weather.now", when("weather.icon"), {"textSize": "l"}) if "weather" in self.enabled else None)
            if self.discord or self.spotify or self.media or "weather" in self.enabled else self.rings(9, 0, 7, room, "cpu", "ram", design="lines"),
            *([dock] if dock else self.shortcuts(6, 4, 4) if self.pc else [self.w("timer", 0, 6, 16, 4, label="core.focus", minutes=25, mode="down")]),
        ]

    def calm_apps(self):
        grid = self.programs(0, 0, 16, 10, 15, layout="grid", names=True)
        return [grid] if grid else self.my_apps()

    def calm_music(self):
        if not self.media:
            return [self.player(0, 0, 16, 10, self.clock(0, 0, 16, 10), design="ambient")]
        playing = when("media.has")
        return [
            self.w("media.player", 0, 0, 6, 10, design="ambient", showWhen=playing, giveTo="right"),
            # Nothing plays: something to put on, or the time.
            self.stack(6, 0, 10, 10, ("media.lyrics", playing, {"style": "dynamic"}),
                       ("spotify.library", when("spotify.connected"), {"view": "recent"}) if self.spotify else None, ("clock", None, {})),
        ]

    def calm_controls(self):
        if not self.pc:
            return [self.rings(0, 0, 16, 10, "cpu", "ram", "disk", design="lines")]
        return [
            self.volume(0, 0, 8, 10, design="glass", direction="v"),
            self.button(8, 0, 4, 5, "core.mic", "mic", {"do": "windows.mic_mute"}, rules=[state("core.mic_muted", when("windows.mic_muted"), icon="mic-off")]),
            self.button(12, 0, 4, 5, "core.screenshot", "camera", {"do": "windows.capture"}),
            self.button(8, 5, 4, 5, "core.lock", "lock", {"do": "windows.lock"}),
            self.button(12, 5, 4, 5, "core.screen_off", "moon", {"do": "windows.screen_off"}),
        ]

    def calm_day(self):
        planned = "calendar" in self.enabled
        return [
            self.w("calendar.agenda" if planned else "reminders.list", 0, 0, 9, 10, textSize="l", **({} if planned else {"add": False})),
            self.w("reminders.list", 9, 0, 7, 6, add=False) if planned else self.clock(9, 0, 7, 6),
            # Without a wireless device, the tile above takes the room.
            self.w("battery.list", 9, 6, 7, 4, design="drawing", showWhen=when("battery.list.0"), giveTo="above"),
        ]

    def calm_agents(self):
        return [
            self.stack(0, 0, 9, 10, ("agents.sessions", when("agents.sessions.0"), {}), ("clock", None, {})),
            self.w("agents.usage", 9, 0, 7, 10),
        ]

    def calm_focus(self):
        dock = self.dock(7)
        room = 7 if dock else 6
        return [
            self.w("pomodoro", 0, 0, 10, room, textSize="l"),
            # Only there when something is planned. The timer takes the room the rest of the time.
            self.w("calendar.next", 10, 0, 6, room, textSize="l", showWhen=when("calendar.next"), giveTo="left") if "calendar" in self.enabled else self.clock(10, 0, 6, room),
            *([dock] if dock else self.shortcuts(6, 4, 4) if self.pc else [self.rings(0, 6, 16, 4, "cpu", "ram", "disk")]),
        ]

    def home(self):
        pc, discord, weather, media = self.pc, self.discord, "weather" in self.enabled, self.media or self.spotify
        silent = {"join": "and", "conds": [when("media.has", "false"), *([when("spotify.track", "false")] if self.spotify else [])]}
        voice = {"holdSlider": {"control": "discord.input", "direction": "h"}, "rules": [
            state("core.headset_muted", when("discord.deaf"), icon="headphones-off"), state("core.mic_muted", when("discord.mute"), icon="mic-off")]}
        return [
            self.clock(0, 0, 6, 4 if weather else 6),
            # Without a forecast yet, the clock takes the room.
            self.w("weather.now", 0, 4, 6, 2, showWhen=when("weather.icon"), giveTo="above") if weather else None,
            self.stack(6, 0, 10, 4 if self.media else 6,
                       ("weather.hours", {"join": "and", "conds": [*(silent["conds"] if media else ()), when("weather.icon")]}, {}) if weather else None,
                       ("rings", silent if media else None, {"metrics": ["ram", "disk"], "design": "large"}),
                       ("spotify.player" if self.spotify else "media.player", None, {"design": "ambient"}) if media else None),
            self.stack(6, 4, 10, 2,
                       ("calendar.next", {"join": "and", "conds": [when("media.playing", "false"), when("calendar.next")]}, {}) if "calendar" in self.enabled else None,
                       ("media.lyrics", when("media.playing"), {"style": "fill"}), giveTo="above") if self.media else None,
            self.stack(0, 6, 5, 4,
                       ("discord.voice", when("discord.channel"), {"design": "list"}) if discord else None,
                       ("battery.list", when("battery.list.0"), {"design": "drawing"}) if "battery" in self.enabled else None,
                       ("rings", None, {"metrics": ["cpu", "gpu"], "design": "lines"})),
            self.volume(5, 6, 3, 4, design="rail", direction="v") if pc else self.rings(5, 6, 3, 4, "ram", "disk"),
            self.button(8, 6, 4, 2, "core.mic", "mic", {"do": "discord.mute"}, **voice) if discord else
            self.button(8, 6, 4, 2, "core.mic", "mic", {"do": "windows.mic_mute"}, rules=[state("core.mic_muted", when("windows.mic_muted"), icon="mic-off")]) if pc else None,
            self.button(8, 8, 4, 2, "core.headset", "headphones", {"do": "discord.deafen"}, holdSlider={"control": "discord.output", "direction": "h"},
                        rules=[state("core.headset_muted", when("discord.deaf"), icon="headphones-off")]) if discord else
            self.button(8, 8, 4, 2, "core.lock", "lock", {"do": "windows.lock"}) if pc else None,
            self.launch(12, 6, 4, 2, ("steam",), self.button(12, 6, 4, 2, "core.file_explorer", "folder", {"do": "windows.explorer"}), "steam") if pc else None,
            self.button(12, 8, 4, 2, "core.screenshot", "camera", {"do": "windows.capture"}, holdActions=[{"do": "windows.explorer"}]) if pc else None,
            None if pc else self.w("timer", 12 if discord else 8, 6, 4 if discord else 8, 4, label="core.focus", minutes=25, mode="down"),
        ]

    def voice(self):
        key = self.key
        return [
            self.w("discord.voice", 0, 0, 11, 6),
            self.player(11, 0, 5, 6, self.clock(11, 0, 5, 6), design="cover"),
            key(0, 6, 4, 4, "core.mic", "mic", "discord.mute", active="discord.mute", icon_on="mic-off"),
            key(4, 6, 4, 4, "core.headset", "headphones", "discord.deafen", active="discord.deaf", icon_on="headphones-off"),
            self.volume(8, 6, 8, 2, "discord.output", "core.discord", "headphones", design="rail"),
            self.volume(8, 8, 8, 2, "discord.input", "core.mic", "mic", design="rail"),
        ]

    def music(self):
        if not self.spotify:
            return "core.music", [
                self.w("media.player", 0, 0, 7, 10, design="cover"),
                self.stack(7, 0, 9, 8, ("radio.stations", when("media.has", "false"), {}) if "radio" in self.enabled else None, ("media.lyrics", None, {})),
                self.volume(7, 8, 9, 2, design="rail", direction="h") if self.pc else self.clock(7, 8, 9, 2),
            ], "media"
        silent = {"join": "and", "conds": [when("spotify.track", "false"), when("media.has", "false")]}
        return "Spotify", [
            self.w("spotify.player", 0, 0, 7, 10, design="ambient", controls=["shuffle", "repeat", "like", "add"], details=["context"]),
            self.stack(7, 0, 9, 5, ("spotify.library", silent, {"view": "recent"}), ("media.lyrics", None, {})) if self.media else
            self.w("spotify.library", 7, 0, 9, 5, view="recent"),
            self.w("spotify.queue", 7, 5, 9, 3, design="next"),
            self.volume(7, 8, 9, 2, "spotify.volume", label="Spotify", design="rail", direction="h"),
        ], "spotify"

    def channels(self):
        sonar = (self.state.get("sonar") or {}).get("monitoring") or {}
        return [c for c in CHANNELS if c[0] in sonar and not sonar[c[0]].get("missing")]

    def mixer(self, channels=CHANNELS):
        rail = 12 // len(channels)
        edge = rail * len(channels)
        side = 16 - edge
        return [
            *(self.volume(i * rail, 0, rail, 10, "sonar.volume", label, icon, design="glass", direction="v", channel=channel, mix="monitoring")
              for i, (channel, label, icon) in enumerate(channels)),
            self.player(edge, 0, side, 5, self.clock(edge, 0, side, 5), design="classic" if side > 4 else "cover"),
            self.button(edge, 5, side, 3, "core.mic", "mic", {"do": "sonar.mute", "channel": "chatCapture", "mix": "both", "op": "toggle"},
                        rules=[state("core.mic_muted", when("sonar.monitoring.chatCapture.muted"), icon="mic-off")])
            if "chatCapture" in {c[0] for c in channels} else self.rings(edge, 5, side, 3, "cpu", "ram", design="lines"),
            self.button(edge, 8, side, 2, "core.headset", "headphones", {"do": "discord.deafen"}, holdSlider={"control": "discord.output", "direction": "h"},
                        rules=[state("core.headset_muted", when("discord.deaf"), icon="headphones-off")]) if self.discord else self.clock(edge, 8, side, 2),
        ]

    def dev(self):
        w, key, agents = self.w, self.key, "agents" in self.enabled
        ci = next((kind for kind in ("github.ci", "gitlab.pipelines", "forgejo.ci") if kind.split(".")[0] in self.enabled), None)
        widgets = [
            self.stack(0, 0, 10, 6, ("agents.sessions", when("agents.sessions.0"), {}) if agents else None,
                       ("rings", None, {"metrics": ["cpu", "ram", "disk"], "design": "large"})),
            w("agents.usage", 10, 0, 6, 4) if agents else
            w("graph", 10, 0, 6, 4, label="core.cpu", path="system.cpu", max=100, unit="%"),
            w("timer", 10, 4, 6, 2, label="core.focus", minutes=25, mode="down"),
            w(ci, 10, 6, 6, 4) if ci else w("notifications.list", 10, 6, 6, 4) if "notifications" in self.enabled else self.clock(10, 6, 6, 4),
            self.player(0, 8, 10, 2, self.clock(0, 8, 10, 2), design="bar", seek=False),
        ]
        if self.pc:
            widgets.extend([
                self.launch(0, 6, 5, 2, EDITORS, key(0, 6, 5, 2, "core.file_explorer", "folder", "windows.explorer")),
                key(5, 6, 5, 2, "core.task_manager_2", "cpu", "windows.task_manager"),
            ])
        else:
            widgets.append(self.rings(0, 6, 10, 2, "cpu", "ram", "disk", design="lines"))
        return widgets

    def standby(self, record):
        w, key, pc = self.w, self.key, self.pc
        wide = 10 if record else 8
        return [
            w("timer", 0, 0, wide, 7, label="core.starter_elapsed" if record else "core.starter_countdown",
              mode="up" if record else "down", minutes=5),
            self.rings(wide, 0, 16 - wide, 4, "cpu", "disk" if record else "gpu"),
            self.volume(wide, 4, 16 - wide, 3, design="rail" if record else "seg", direction="h") if pc else self.clock(wide, 4, 16 - wide, 3),
            self.player(0, 7, 8, 3, self.clock(0, 7, 8, 3), design="bar", seek=False),
            self.capture(8, 7, 4, 3) if pc else None,
            key(12, 7, 4, 3, "core.file_explorer", "folder", "windows.explorer") if pc and record else
            key(12, 7, 4, 3, "core.task_manager_2", "cpu", "windows.task_manager") if pc else
            self.rings(8, 7, 8, 3, "ram", design="lines"),
        ]

    @staticmethod
    def studio_page(studio, record):
        obs_recording = record and studio == "obs"
        return "OBS" if studio == "obs" else "Streamlabs", "monitor" if obs_recording else "video" if studio == "obs" else "film"

    def studio(self, studio, record):
        w, key = self.w, self.key
        mode = "record" if record else "stream"
        icon = PROFILES[mode][1]
        obs_recording = record and studio == "obs"
        return [
            w(f"{studio}.monitor", 0, 0, 10, 6, view="program", every="2") if obs_recording else
            w(f"{studio}.scenes", 0, 0, 10, 6),
            w(f"{studio}.status", 10, 0, 6, 4),
            key(10, 4, 6, 2, "core.starter_start_record" if record else "core.starter_start_live", icon,
                f"{studio}.{mode}", active=f"{studio}.{'recording' if record else 'streaming'}", icon_on="stop",
                label_on="core.starter_stop_record" if record else "core.starter_stop_live"),
            key(0, 6, 4, 4, "core.mic", "mic", f"{studio}.mic", active=f"{studio}.mic_muted", icon_on="mic-off"),
            key(4, 6, 6, 2, "core.starter_pause" if obs_recording else "core.starter_replay_buffer",
                "pause" if obs_recording else "repeat", f"{studio}.pause" if obs_recording else f"{studio}.replay",
                active="obs.paused" if obs_recording else f"{studio}.replay"),
            key(4, 8, 6, 2, "core.screenshot" if obs_recording else "core.starter_save_replay",
                "camera" if obs_recording else "bookmark", f"{studio}.screenshot" if obs_recording else f"{studio}.save_replay"),
            w(f"{studio}.mixer", 10, 6, 6, 4),
        ]

    def twitch(self):
        return [
            self.w("twitch.chat", 0, 0, 10, 10), self.w("twitch.events", 10, 0, 6, 6),
            self.w("value", 10, 6, 6, 2, label="core.starter_viewers", icon="eye", text="{twitch.viewers}"),
            self.key(10, 8, 3, 2, "core.starter_clip", "scissors", "twitch.clip"),
            self.key(13, 8, 3, 2, "core.starter_marker", "bookmark", "twitch.marker"),
        ]

    def youtube(self):
        w = self.w
        return [
            w("value", 0, 0, 10, 6, label="YouTube", icon="video", text="{youtube.title}"),
            w("value", 10, 0, 6, 6, label="core.starter_viewers", icon="eye", text="{youtube.viewers}"),
            w("value", 0, 6, 8, 4, label="core.starter_subscribers", icon="user", text="{youtube.subscribers}"),
            self.clock(8, 6, 8, 4),
        ]

    def lights(self, lights):
        data = self.state.get(lights) or {}
        targets = [(key, label) for key, label in (data.get("names") or {}).items() if (data.get("brightness") or {}).get(key) is not None][:4]
        if lights not in self.enabled or not targets:
            return None
        width = 16 // len(targets)
        return [self.volume(i * width, 0, width, 10, f"{lights}.brightness", label, "lightbulb", design="glass", direction="v", light=key)
                for i, (key, label) in enumerate(targets)]

    def homeassistant(self):
        return [
            self.w("homeassistant.activity", 0, 0, 10, 10),
            self.w("value", 10, 0, 6, 4, label="core.starter_lights_on", icon="lightbulb", text="{homeassistant.lights_on}"),
            self.clock(10, 4, 6, 6),
        ]


def build(enabled, state, landing="general", apps=()):
    kit = Kit(enabled, state, apps)
    pages = []
    profiles = []

    def add_page(name, icon, widgets, requires=None):
        page = deck.page(name, icon, widgets)
        if requires:
            page["requires"] = requires
        pages.append(page)
        return page["id"]

    def profile(key, page_ids):
        name, icon, programs = PROFILES[key]
        profiles.append({"id": deck.new_id(), "name": i18n.t(name), "icon": icon, "pages": page_ids, "apps": list(programs)})

    general = [add_page("core.starter_general", "home", kit.home())]
    if kit.discord:
        general.append(add_page("core.starter_voice", "discord", kit.voice(), "discord"))
    if kit.media or "spotify" in enabled:
        name, widgets, requires = kit.music()
        general.append(add_page(name, "music", widgets, requires))
    channels = kit.channels()
    if "sonar" in enabled and channels:
        general.append(add_page("core.mixer", "sliders", kit.mixer(channels), "sonar"))
    profile("general", general)

    dev_page = add_page("core.starter_dev", "terminal", kit.dev())
    general.append(dev_page)
    profile("dev", [dev_page])

    for mode in ("stream", "record"):
        record = mode == "record"
        name = PROFILES[mode][0]
        start = len(pages)
        connected, disconnected = [], []
        for studio in ("obs", "streamlabs"):
            if studio not in enabled:
                continue
            pid = add_page(*Kit.studio_page(studio, record), kit.studio(studio, record), studio)
            (connected if (state.get(studio) or {}).get("connected") else disconnected).append(pid)
        tools = add_page("core.starter_tools" if connected else name, "timer", kit.standby(record))
        screens = [*connected, tools, *disconnected]
        order = {pid: i for i, pid in enumerate(screens)}
        pages[start:] = sorted(pages[start:], key=lambda p: order[p["id"]])
        if not record and "twitch" in enabled:
            screens.append(add_page("Twitch", "chat", kit.twitch(), "twitch"))
        if not record and "youtube" in enabled:
            screens.append(add_page("YouTube", "video", kit.youtube(), "youtube"))
        if not record:
            for lights in ("hue", "elgato"):
                widgets = kit.lights(lights)
                if widgets:
                    screens.append(add_page("Philips Hue" if lights == "hue" else "Elgato", "lightbulb", widgets, lights))
        profile(mode, screens)

    if "homeassistant" in enabled:
        general.append(add_page("Home Assistant", "home", kit.homeassistant(), "homeassistant"))

    default_profile = profiles[list(PROFILES).index(landing)]["id"]
    return {**deck.empty(), "pages": pages, "profiles": profiles, "defaultProfile": default_profile}
