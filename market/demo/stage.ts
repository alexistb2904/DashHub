// The deck of the landing page: one page per chapter, laid out for a phone held upright. It never reads or saves the visitor's own demo deck.
const tile = (id: string, type: string, x: number, y: number, w: number, h: number, rest: Record<string, any> = {}) => ({ id, type, x, y, w, h, ...rest });
const key = (id: string, x: number, y: number, w: number, label: string, icon: string, action: Record<string, any>, rest: Record<string, any> = {}) =>
  tile(id, "button", x, y, w, 2, { label, icon, actions: [action], ...rest });
const when = (path: string, icon: string, label: string) => ({ rules: [{ name: label, conds: [{ path, op: "true" }], active: true, icon, label }] });
const mic = (id: string, x: number, y: number, w = 2) => key(id, x, y, w, "Mic", "mic", { do: "discord.mute" }, when("discord.mute", "mic-off", "Mic muted"));
const headset = (id: string, x: number, y: number, w = 2) => key(id, x, y, w, "Headset", "headphones", { do: "discord.deafen" }, when("discord.deaf", "headphones-off", "Deafened"));
const fader = (channel: string, x: number, label: string, icon: string) =>
  tile(`fader-${channel}`, "slider", x, 0, 2, 9, { control: "sonar.volume", channel, mix: "monitoring", label, icon });
const page = (id: string, name: string, icon: string, widgets: object[]) => ({ id, name, icon, cols: 4, rows: 7, widgets });

export const LAMP = "light.floor_lamp";
export const DOOR = "lock.front_door";
export const GAME = "game_launcher.launch";

export const STAGE_PAGES = [
  page("music", "Music", "music", [
    tile("m-player", "media.player", 0, 0, 8, 7, { design: "cover" }),
    tile("m-lyrics", "media.lyrics", 0, 7, 8, 5),
    tile("m-volume", "slider", 0, 12, 8, 2, { control: "windows.volume", label: "PC sound", icon: "volume" }),
  ]),
  page("discord", "Discord", "discord", [
    tile("d-voice", "discord.voice", 0, 0, 8, 6),
    mic("d-mic", 0, 6, 4),
    headset("d-headset", 4, 6, 4),
    tile("d-output", "slider", 0, 8, 8, 2, { control: "discord.output", label: "Discord", icon: "headphones" }),
    tile("d-chat", "discord.channel", 0, 10, 8, 4, { channels: [{ value: "c1", label: "squad" }] }),
  ]),
  page("mixer", "Mixer", "sliders", [
    fader("master", 0, "Master", "volume"),
    fader("game", 2, "Game", "gamepad"),
    fader("chatRender", 4, "Chat", "chat"),
    fader("media", 6, "Media", "music"),
    tile("x-player", "media.player", 0, 9, 8, 3),
    mic("x-mic", 0, 12),
    headset("x-headset", 2, 12),
    tile("x-volume", "slider", 4, 12, 4, 2, { control: "windows.volume", label: "PC sound", icon: "volume" }),
  ]),
  page("agents", "AI agents", "terminal", [
    tile("a-sessions", "agents.sessions", 0, 0, 8, 8),
    tile("a-usage", "agents.usage", 0, 8, 8, 4),
    tile("a-player", "media.player", 0, 12, 8, 2, { design: "bar" }),
  ]),
  page("stream", "Stream", "broadcast", [
    tile("o-scenes", "obs.scenes", 0, 0, 8, 5),
    key("o-live", 0, 5, 4, "Go live", "broadcast", { do: "obs.stream" }, when("obs.streaming", "stop", "End stream")),
    key("o-mic", 4, 5, 4, "Mic", "mic", { do: "obs.mic" }, when("obs.mic_muted", "mic-off", "Mic muted")),
    tile("o-status", "obs.status", 0, 7, 8, 2),
    tile("o-mixer", "obs.mixer", 0, 9, 8, 5),
  ]),
  page("pc", "Your PC", "monitor", [
    key("p-lock", 0, 0, 2, "Lock", "lock", { do: "windows.lock" }),
    key("p-sleep", 2, 0, 2, "Sleep", "moon", { do: "windows.sleep" }),
    key("p-off", 4, 0, 4, "Screen off", "monitor", { do: "windows.screen_off" }),
    key("p-game", 0, 2, 4, "Play", "gamepad", { do: GAME }),
    key("p-files", 4, 2, 2, "Files", "folder", { do: "windows.explorer" }),
    key("p-tasks", 6, 2, 2, "Tasks", "cpu", { do: "windows.task_manager" }),
    tile("p-volume", "slider", 0, 4, 8, 2, { control: "windows.volume", label: "PC sound", icon: "volume" }),
    tile("p-load", "rings", 0, 6, 8, 4, { metrics: ["cpu", "ram", "gpu", "disk"] }),
    tile("p-battery", "battery.list", 0, 10, 8, 2),
    tile("p-player", "media.player", 0, 12, 8, 2, { design: "bar" }),
  ]),
  page("home", "Smart home", "home", [
    tile("h-lamp", "slider", 0, 0, 8, 2, { control: "homeassistant.brightness", light: LAMP, label: "Desk light", icon: "lightbulb" }),
    key("h-toggle", 0, 2, 2, "Desk light", "lightbulb", { do: "homeassistant.light", light: LAMP, mode: "toggle" }, when(`homeassistant.on.${LAMP}`, "lightbulb", "Desk light")),
    key("h-movie", 2, 2, 2, "Movie mode", "film", { do: "homeassistant.scene", scene: "scene.movie_mode" }),
    key("h-off", 4, 2, 4, "Lights off", "lightbulb", { do: "homeassistant.area", area: "living_room", what: "lights", mode: "off" }),
    tile("h-room", "homeassistant.room", 0, 4, 8, 5, { area: "living_room" }),
    tile("h-heat", "homeassistant.thermostat", 0, 9, 8, 3, { entity: "climate.living" }),
    key("h-door", 0, 12, 4, "Door locked", "lock", { do: "homeassistant.command", entity: DOOR, command: "toggle" }, when(`homeassistant.on.${DOOR}`, "lock-open", "Door unlocked")),
    tile("h-out", "homeassistant.entity", 4, 12, 4, 2, { entity: "sensor.outside_temp" }),
  ]),
];

// A small phone shows the PC and the whole deck at once, so its deck keeps what fits in ten half rows.
const FITS = 10;
export const SHORT_PAGES = STAGE_PAGES.map((p) => ({
  ...p,
  widgets: p.widgets.filter((w: any) => w.y + w.h <= FITS || w.type === "media.lyrics").map((w: any) => ({ ...w, h: Math.min(w.h, FITS - w.y) })),
}));
