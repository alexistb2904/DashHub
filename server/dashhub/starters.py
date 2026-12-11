from . import deck, i18n
from .focus import app_name

DISCORD = ("discord.exe", "discord", "discordptb.exe", "discordcanary.exe", "discord ptb", "discord canary", "com.discordapp.discord")
OBS = ("obs64.exe", "obs32.exe", "obs.exe", "obs", "OBS.app", "obs studio", "com.obsproject.Studio")
STREAMLABS = ("streamlabs obs.exe", "streamlabs desktop.exe", "streamlabs.exe", "streamlabs-desktop")
STEAM = ("steam.exe", "steam", "Steam.app")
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
}

NEEDS_CONFIG = {
    "discord": ("client_id",), "weather": ("city",), "streamlabs": ("token",),
    "twitch": ("client_id",), "youtube": ("client_id", "client_secret"), "spotify": ("client_id",),
    "homeassistant": ("token",),
}

# Sonar channels shown on the mixer page, in this order.
CHANNELS = (("master", "core.master", "volume"), ("game", "core.game", "gamepad"), ("chatRender", "core.chat", "chat"),
            ("chatCapture", "core.mic", "mic"), ("media", "core.media", "music"))


def available(host):
    return {
        p.id for p in host.plugins.values()
        if host.enabled(p) and all(p.config.get(k) for k in NEEDS_CONFIG.get(p.id, ()))
    }


def restore(current, defaults):
    return {**current, "pages": defaults["pages"], "profiles": defaults["profiles"],
            "defaultProfile": defaults.get("defaultProfile")}


class Kit:
    """The pages of the ready-made deck, one method per page. Each page uses the extensions in `enabled`
    and falls back to a clock or a system meter where one is missing, so it always fills the screen.
    The template catalogue builds some of its pages with the same methods."""

    def __init__(self, enabled, state, apps=()):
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

    def volume(self, x, y, width, height, control="windows.volume", label="core.pc_sound", icon="volume", **props):
        return self.w("slider", x, y, width, height, control=control, label=label, icon=icon,
                      requires=control.split(".")[0], **props)

    def player(self, x, y, width, height, fallback, **props):
        """Spotify's player when it is set up (it shows what the PC plays while Spotify is idle), the PC's, or `fallback`."""
        if self.spotify:
            return self.w("spotify.player", x, y, width, height, **props)
        return self.w("media.player", x, y, width, height, **props) if self.media else fallback

    def clock(self, x, y, width, height):
        return self.w("clock", x, y, width, height)

    def rings(self, x, y, width, height, *metrics, design="card"):
        return self.w("rings", x, y, width, height, metrics=list(metrics), design=design)

    def capture(self, x, y, width, height):
        return self.key(x, y, width, height, "core.screenshot", "camera", "windows.screenshot")

    def launch(self, x, y, width, height, processes, fallback, icon="app"):
        app = next((self.installed[name] for process in processes if (name := app_name(process)) in self.installed), None)
        if not app:
            return fallback
        label = "VSCode" if app_name(app["process"]) in ("code", "visual studio code", "com.microsoft.vscode") else app["name"]
        return self.key(x, y, width, height, label, icon, "windows.app",
                        path=app["path"], process=app["process"], mode="open")

    def home(self):
        pc, media, discord, w, key = self.pc, self.media, self.discord, self.w, self.key
        shortcut_width = 2 if discord else 5
        weather = "weather" in self.enabled
        widgets = [
            self.clock(0, 0, 6, 4 if weather else 6),
            w("weather.now", 0, 4, 6, 2) if weather else None,
            self.player(6, 0, 10, 4, self.rings(6, 0, 10, 6, "cpu", "ram", "gpu", "disk"), design="ambient"),
            w("battery.list", 0, 6, 5, 4) if (self.state.get("battery") or {}).get("devices") and "battery" in self.enabled
            else self.rings(0, 6, 5, 4, "cpu", "gpu", design="ring"),
            self.volume(5, 6, 2, 4, design="rail", direction="v") if pc else self.rings(5, 6, 2, 4, "ram", "disk"),
            key(7, 6, 4, 2, "core.mic", "mic", "discord.mute", active="discord.mute", icon_on="mic-off") if discord else
            key(7, 6, 4, 2, "core.mic", "mic", "windows.mic_mute", active="windows.mic_muted", icon_on="mic-off") if pc else None,
            key(7, 8, 4, 2, "core.headset", "headphones", "discord.deafen", active="discord.deaf", icon_on="headphones-off") if discord else
            key(7, 8, 4, 2, "core.pc_sound", "volume", "windows.mute", active="windows.muted", icon_on="volume-off") if pc else None,
            self.launch(11, 6, shortcut_width, 2, ("steam",),
                        key(11, 6, shortcut_width, 2, "core.file_explorer", "folder", "windows.explorer"), "steam") if pc else None,
            self.capture(11, 8, shortcut_width, 2) if pc else None,
        ]
        if not pc:
            widgets[-2:] = [w("timer", 11 if discord else 7, 6, 2 if discord else 9, 4,
                              label="core.focus", minutes=25, mode="down")]
        if media or self.spotify:
            widgets.append(w("media.lyrics", 6, 4, 10, 2, style="fill", requires="media") if media else self.clock(6, 4, 10, 2))
        if discord:
            widgets.append(w("discord.voice", 13, 6, 3, 4, compact=False))
        return widgets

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
        """Name, widgets and required extension of the music page: Spotify when it is set up, the media session otherwise."""
        if not self.spotify:
            return "core.music", [
                self.w("media.player", 0, 0, 7, 10, design="cover"),
                self.w("media.lyrics", 7, 0, 9, 8) if self.media else self.clock(7, 0, 9, 8),
                self.volume(7, 8, 9, 2, design="rail") if self.pc else self.clock(7, 8, 9, 2),
            ], "media"
        return "Spotify", [
            self.w("spotify.player", 0, 0, 7, 10, design="ambient", controls=["shuffle", "repeat", "like", "add"], details=["context"]),
            self.w("media.lyrics", 7, 0, 9, 6, requires="media") if self.media else self.w("spotify.library", 7, 0, 9, 6, view="recent"),
            self.w("spotify.queue", 7, 6, 9, 2, design="next"),
            self.volume(7, 8, 9, 2, "spotify.volume", label="Spotify", design="rail"),
        ], "spotify"

    def channels(self):
        sonar = (self.state.get("sonar") or {}).get("monitoring") or {}
        return [c for c in CHANNELS if c[0] in sonar and not sonar[c[0]].get("missing")]

    def mixer(self, channels=CHANNELS):
        rail = 12 // len(channels)
        edge = rail * len(channels)
        return [
            *(self.volume(i * rail, 0, rail, 10, "sonar.volume", label, icon, design="glass", direction="v", channel=channel)
              for i, (channel, label, icon) in enumerate(channels)),
            self.player(edge, 0, 16 - edge, 5, self.clock(edge, 0, 16 - edge, 5), design="minimal"),
            self.key(edge, 5, 16 - edge, 3, "core.mic", "mic", "sonar.mute", active="sonar.monitoring.chatCapture.muted",
                     icon_on="mic-off", channel="chatCapture", mix="both", op="toggle") if "chatCapture" in {c[0] for c in channels} else
            self.rings(edge, 5, 16 - edge, 3, "cpu", "ram", design="ring"),
            self.clock(edge, 8, 16 - edge, 2),
        ]

    def dev(self):
        w, key, agents = self.w, self.key, "agents" in self.enabled
        widgets = [
            w("agents.sessions", 0, 0, 10, 6) if agents else self.rings(0, 0, 10, 6, "cpu", "ram", "disk"),
            w("agents.usage", 10, 0, 6, 4) if agents else
            w("graph", 10, 0, 6, 4, label="core.cpu", path="system.cpu", max=100, unit="%"),
            w("timer", 10, 4, 6, 2, label="core.focus", minutes=25, mode="down"),
            w("notifications.list", 10, 6, 6, 4) if "notifications" in self.enabled else self.clock(10, 6, 6, 4),
            self.player(0, 8, 10, 2, self.clock(0, 8, 10, 2), design="bar", seek=False),
        ]
        if self.pc:
            widgets.extend([
                self.launch(0, 6, 4, 2, EDITORS, key(0, 6, 4, 2, "core.file_explorer", "folder", "windows.explorer")),
                key(4, 6, 3, 2, "core.task_manager_2", "cpu", "windows.task_manager"),
                key(7, 6, 3, 2, "core.pc_sound", "volume", "windows.mute", active="windows.muted", icon_on="volume-off"),
            ])
        else:
            widgets.append(self.rings(0, 6, 10, 2, "cpu", "ram", "disk", design="ring"))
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
            self.rings(8, 7, 8, 3, "ram", design="ring"),
        ]

    @staticmethod
    def studio_page(studio, record):
        """Name and icon of a studio page."""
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
