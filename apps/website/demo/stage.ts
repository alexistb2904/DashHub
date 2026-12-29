import { words } from "./words";

// The deck of the landing page: one page per chapter, laid out for a phone held upright. It never reads or saves the visitor's own demo deck.
const tile = (id: string, type: string, x: number, y: number, w: number, h: number, rest: Record<string, any> = {}) => ({ id, type, x, y, w, h, ...rest });
const key = (id: string, x: number, y: number, w: number, label: string, icon: string, action: Record<string, any>, rest: Record<string, any> = {}) =>
  tile(id, "button", x, y, w, 2, { label, icon, actions: [action], ...rest });
const when = (path: string, icon: string, label: string) => ({ rules: [{ name: label, conds: [{ path, op: "true" }], active: true, icon, label }] });
const mic = (id: string, x: number, y: number, w: number) => key(id, x, y, w, words.mic, "mic", { do: "discord.mute" }, when("discord.mute", "mic-off", words.mic_muted));
const headset = (id: string, x: number, y: number, w: number) => key(id, x, y, w, words.headset, "headphones", { do: "discord.deafen" }, when("discord.deaf", "headphones-off", words.deafened));
const sound = (id: string, y: number) => tile(id, "slider", 0, y, 8, 2, { control: "windows.volume", label: words.sound, icon: "volume" });
const page = (id: string, name: string, icon: string, widgets: object[]) => ({ id, name, icon, cols: 4, rows: 7, widgets });

export const LAMP = "light.floor_lamp";
export const DOOR = "lock.front_door";

/* The icons are the ones in public/home/logos. */
const APPS: [string, string][] = [
  ["Spotify", "spotify.svg"],
  ["Discord", "discord.svg"],
  ["Steam", "steam.svg"],
  ["Elden Ring", "elden-ring.webp"],
  ["VS Code", "vs-code.svg"],
  ["YouTube", "youtube.svg"],
  ["Figma", "figma.svg"],
  ["Photoshop", "photoshop.svg"],
];

const app = (id: string, [name, icon]: [string, string], x: number, y: number) =>
  tile(id, "button", x, y, 2, 3, { label: name, icon: `img:${icon}`, iconSize: "l", actions: [{ do: "windows.open", path: icon }] });

export const STAGE_PAGES = [
  page("start", words.start, "home", [
    tile("s-clock", "clock", 0, 0, 8, 3),
    tile("s-weather", "weather.now", 0, 3, 8, 2, { expand: false }),
    ...APPS.slice(0, 4).map((a, i) => app(`s-${i}`, a, i * 2, 5)),
    sound("s-volume", 8),
    tile("s-player", "media.player", 0, 10, 8, 2, { design: "ambient" }),
    tile("s-lamp", "slider", 0, 12, 8, 2, { control: "homeassistant.brightness", light: LAMP, label: words.desk_light, icon: "lightbulb" }),
  ]),
  page("music", words.music, "music", [tile("m-player", "media.player", 0, 0, 8, 8, { design: "ambient" }), tile("m-lyrics", "media.lyrics", 0, 8, 8, 4), sound("m-volume", 12)]),
  page("apps", words.apps, "apps", [
    ...APPS.map((a, i) => app(`p-${i}`, a, (i % 4) * 2, i < 4 ? 0 : 3)),
    sound("p-volume", 6),
    tile("p-load", "rings", 0, 8, 8, 4, { metrics: ["cpu", "ram", "gpu", "disk"] }),
    key("p-lock", 0, 12, 4, words.lock, "lock", { do: "windows.lock" }),
    key("p-sleep", 4, 12, 4, words.sleep, "moon", { do: "windows.sleep" }),
  ]),
  page("home", words.home, "lightbulb", [
    tile("h-lamp", "slider", 0, 0, 8, 2, { control: "homeassistant.brightness", light: LAMP, label: words.desk_light, icon: "lightbulb" }),
    key("h-movie", 0, 2, 4, words.movie, "film", { do: "homeassistant.scene", scene: "scene.movie_mode" }),
    key("h-off", 4, 2, 4, words.lights_off, "lightbulb", { do: "homeassistant.area", area: "living_room", what: "lights", mode: "off" }),
    tile("h-room", "homeassistant.room", 0, 4, 8, 5, { area: "living_room" }),
    tile("h-heat", "homeassistant.thermostat", 0, 9, 8, 3, { entity: "climate.living" }),
    key("h-door", 0, 12, 4, words.door_locked, "lock", { do: "homeassistant.command", entity: DOOR, command: "toggle" }, when(`homeassistant.on.${DOOR}`, "lock-open", words.door_unlocked)),
    tile("h-out", "homeassistant.entity", 4, 12, 4, 2, { entity: "sensor.outside_temp" }),
  ]),
  page("agents", words.agents, "terminal", [
    tile("a-sessions", "agents.sessions", 0, 0, 8, 8),
    tile("a-usage", "agents.usage", 0, 8, 8, 4),
    tile("a-player", "media.player", 0, 12, 8, 2, { design: "ambient" }),
  ]),
  page("discord", words.discord, "discord", [
    tile("d-voice", "discord.voice", 0, 0, 8, 6),
    mic("d-mic", 0, 6, 4),
    headset("d-headset", 4, 6, 4),
    tile("d-output", "slider", 0, 8, 8, 2, { control: "discord.output", label: "Discord", icon: "headphones" }),
    tile("d-chat", "discord.channel", 0, 10, 8, 4, { channels: [{ value: "c1", label: "squad" }] }),
  ]),
];

/* The names of the house, in the language of the deck. */
export const HOUSE: Record<string, string> = {
  [LAMP]: words.desk_light,
  "light.shelf_strip": words.shelf,
  "light.ceiling": words.ceiling,
  "media_player.living_speaker": words.speaker,
  "cover.living_blinds": words.blinds,
  "climate.living": words.living_room,
  "sensor.outside_temp": words.outside,
};

// The same pages for a screen wider than it is tall: a tablet on its side, a second monitor.
const wide = (id: string, name: string, icon: string, widgets: object[]) => ({ ...page(id, name, icon, widgets), cols: 8, rows: 5 });
const lamp = (id: string, x: number, y: number, w: number, h: number) =>
  tile(id, "slider", x, y, w, h, { control: "homeassistant.brightness", light: LAMP, label: words.desk_light, icon: "lightbulb" });
const pcSound = (id: string, x: number, y: number, w: number, h: number) => tile(id, "slider", x, y, w, h, { control: "windows.volume", label: words.sound, icon: "volume" });
const player = (id: string, x: number, y: number, w: number, h: number) => tile(id, "media.player", x, y, w, h, { design: "ambient" });

export const WIDE_PAGES = [
  wide("start", words.start, "home", [
    tile("s-clock", "clock", 0, 0, 8, 3),
    tile("s-weather", "weather.now", 0, 3, 8, 2),
    ...APPS.slice(0, 4).map((a, i) => app(`s-${i}`, a, i * 2, 5)),
    lamp("s-lamp", 0, 8, 8, 2),
    player("s-player", 8, 0, 8, 5),
    tile("s-voice", "discord.voice", 8, 5, 8, 3),
    pcSound("s-volume", 8, 8, 8, 2),
  ]),
  wide("music", words.music, "music", [player("m-player", 0, 0, 8, 10), tile("m-lyrics", "media.lyrics", 8, 0, 8, 8), pcSound("m-volume", 8, 8, 8, 2)]),
  wide("apps", words.apps, "apps", [
    ...APPS.map((a, i) => app(`p-${i}`, a, (i % 4) * 2, i < 4 ? 0 : 3)),
    pcSound("p-volume", 0, 6, 8, 2),
    key("p-lock", 0, 8, 4, words.lock, "lock", { do: "windows.lock" }),
    key("p-sleep", 4, 8, 4, words.sleep, "moon", { do: "windows.sleep" }),
    tile("p-load", "rings", 8, 0, 8, 6, { metrics: ["cpu", "ram", "gpu", "disk"] }),
    player("p-player", 8, 6, 8, 4),
  ]),
  wide("home", words.home, "lightbulb", [
    lamp("h-lamp", 0, 0, 8, 3),
    key("h-movie", 0, 3, 4, words.movie, "film", { do: "homeassistant.scene", scene: "scene.movie_mode" }),
    key("h-off", 4, 3, 4, words.lights_off, "lightbulb", { do: "homeassistant.area", area: "living_room", what: "lights", mode: "off" }),
    tile("h-room", "homeassistant.room", 0, 5, 8, 5, { area: "living_room" }),
    tile("h-heat", "homeassistant.thermostat", 8, 0, 8, 5, { entity: "climate.living" }),
    key("h-door", 8, 5, 4, words.door_locked, "lock", { do: "homeassistant.command", entity: DOOR, command: "toggle" }, when(`homeassistant.on.${DOOR}`, "lock-open", words.door_unlocked)),
    tile("h-out", "homeassistant.entity", 12, 5, 4, 2, { entity: "sensor.outside_temp" }),
    player("h-player", 8, 7, 8, 3),
  ]),
  wide("agents", words.agents, "terminal", [tile("a-sessions", "agents.sessions", 0, 0, 9, 10), tile("a-usage", "agents.usage", 9, 0, 7, 5), player("a-player", 9, 5, 7, 5)]),
  wide("discord", words.discord, "discord", [
    tile("d-voice", "discord.voice", 0, 0, 7, 6),
    mic("d-mic", 0, 6, 7),
    headset("d-headset", 0, 8, 7),
    tile("d-chat", "discord.channel", 7, 0, 9, 8, { channels: [{ value: "c1", label: "squad" }] }),
    tile("d-output", "slider", 7, 8, 9, 2, { control: "discord.output", label: "Discord", icon: "headphones" }),
  ]),
];

// The pictures of the phone hero: the same deck with fewer, larger tiles, so it still reads at the size of a stamp. Taken by demo/capture/hero.py.
export const REEL_PAGES = [
  page("start", words.start, "home", [
    tile("s-clock", "clock", 0, 0, 8, 3),
    ...[APPS[3], APPS[0], APPS[1], APPS[2]].map((a, i) => ({ ...app(`s-${i}`, a, (i % 2) * 4, i < 2 ? 3 : 7), w: 4, h: 4 })),
    tile("s-volume", "slider", 0, 11, 8, 3, { control: "windows.volume", label: words.sound, icon: "volume" }),
  ]),
  page("music", words.music, "music", [
    tile("m-player", "media.player", 0, 0, 8, 11, { design: "ambient" }),
    tile("m-volume", "slider", 0, 11, 8, 3, { control: "windows.volume", label: words.sound, icon: "volume" }),
  ]),
  page("home", words.home, "lightbulb", [
    tile("h-lamp", "slider", 0, 0, 8, 4, { control: "homeassistant.brightness", light: LAMP, label: words.desk_light, icon: "lightbulb" }),
    { ...key("h-movie", 0, 4, 4, words.movie, "film", { do: "homeassistant.scene", scene: "scene.movie_mode" }), h: 3 },
    { ...key("h-off", 4, 4, 4, words.lights_off, "lightbulb", { do: "homeassistant.area", area: "living_room", what: "lights", mode: "off" }), h: 3 },
    tile("h-heat", "homeassistant.thermostat", 0, 7, 8, 4, { entity: "climate.living" }),
    { ...key("h-door", 0, 11, 8, words.door_locked, "lock", { do: "homeassistant.command", entity: DOOR, command: "toggle" }), h: 3 },
  ]),
  page("agents", words.agents, "terminal", [tile("a-sessions", "agents.sessions", 0, 0, 8, 10), tile("a-player", "media.player", 0, 10, 8, 4, { design: "ambient" })]),
  page("discord", words.discord, "discord", [
    tile("d-voice", "discord.voice", 0, 0, 8, 7),
    { ...mic("d-mic", 0, 7, 4), h: 4 },
    { ...headset("d-headset", 4, 7, 4), h: 4 },
    tile("d-output", "slider", 0, 11, 8, 3, { control: "discord.output", label: "Discord", icon: "headphones" }),
  ]),
];
