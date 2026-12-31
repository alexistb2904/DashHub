// The made-up data of every extension, for the demo editor, its Hub and the widget previews. It loads apart from the landing page, which only needs a few.
import { T0 } from "./capture/data.mjs";
import { extraPatch, extraState } from "./extras";
export { ACTS, extraRoutes, MUSIC_APPS, samePicture, songOf, tune } from "./extras";

type Sample = { page: any; state?: Record<string, any>; routes?: Record<string, unknown>; images?: Record<string, string> };
const files = import.meta.glob("./shots/*.json", { eager: true, import: "default" }) as Record<string, Sample>;
const samples = Object.fromEntries(Object.entries(files).map(([path, sample]) => [path.slice("./shots/".length, -".json".length), sample]));

// The samples were written at two moments: most of them on December 4 at 22:54 in Paris, these on the evening before.
const WRITTEN = 1796421240;
const DAY_BEFORE = 1796330040;
const FROM_DAY_BEFORE = new Set([
	"adblock",
	"network",
	"agents",
	"discord",
	"media",
	"push",
	"reminders",
	"rss",
	"slack",
	"streamerbot",
	"streamlabs",
	"tailscale",
	"trello",
	"uptimekuma",
	"websites",
]);

export const START = new Date("2026-12-04T22:54:00").getTime() / 1000;

// Widgets read the time from the Hub or from the browser. Both say the evening of the samples, or "today" would be another day.
const RealDate = Date;
const skew = START * 1000 - RealDate.now();
window.Date = class extends RealDate {
	constructor(...args: any[]) {
		super(...((args.length ? args : [RealDate.now() + skew]) as [number]));
	}
	static now() {
		return RealDate.now() + skew;
	}
} as DateConstructor;

const nextDay = (day: string) => new RealDate(RealDate.parse(day) + 86400_000).toISOString().slice(0, 10);
export function shift(value: any, by: number, days = 0): any {
	if (typeof value === "number") return value > 1.7e9 && value < 1.9e9 ? value + by : value;
	if (typeof value === "string") {
		if (/^\d{4}-\d\d-\d\dT[\d:.]+Z$/.test(value)) return new RealDate(RealDate.parse(value) + by * 1000).toISOString();
		return days && /^\d{4}-\d\d-\d\d$/.test(value) ? nextDay(value) : value;
	}
	if (Array.isArray(value)) return value.map((x) => shift(x, by, days));
	if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, shift(v, by, days)]));
	return value;
}
export const base = (value: any) => shift(value, START - T0);

export const state: Record<string, any> = {};
export const routes: Record<string, unknown> = {};
export const images: Record<string, string> = {};
for (const [id, sample] of Object.entries(samples)) {
	const before = FROM_DAY_BEFORE.has(id);
	const moved = (value: unknown) => shift(value, START - (before ? DAY_BEFORE : WRITTEN), before ? 1 : 0);
	// Several pages show the same tile, such as the calendar: the page of the extension itself has the fullest data.
	for (const [key, value] of Object.entries(sample.state ?? {})) if (!(key in state) || key.split("_")[0] === id) state[key] = moved(value);
	for (const [key, value] of Object.entries(sample.routes ?? {})) if (!(key in routes) || key.split("/")[2] === id) routes[key] = moved(value);
	Object.assign(images, sample.images);
}
Object.assign(state, extraState(START));
const watts = (name: string, value: number) => ({ name, state: value, on: false, unit: "W", cls: "power", icon: "bolt" });
Object.assign(state.homeassistant_entities[0], {
	"scene.movie_mode": { name: "Movie mode", state: "", on: false, icon: "star" },
	"script.goodnight": { name: "Goodnight", state: "off", on: false, icon: "play" },
	"sensor.desk_power": watts("Desk", 184),
	"sensor.fridge_power": watts("Fridge", 92),
	"sensor.washer_power": watts("Washing machine", 460),
});
state.homeassistant_meters = ["sensor.desk_power", "sensor.fridge_power", "sensor.washer_power"];
state.soundboard_files = (routes["/p/soundboard/sounds"] as any[]).map((x) => ({ name: x.value, label: x.label }));
export const patch = extraPatch(START);

const page = (id: string) => {
	const { page } = structuredClone(samples[id]);
	return { ...page, id: `x-${id}`, requires: id, widgets: page.widgets.map((w: any) => ({ ...w, id: `x-${id}-${w.id}` })) };
};
const PROFILES: [string, string, string, string[]][] = [
	["daily", "Day to day", "calendar", ["calendar", "todoist", "mail", "weather", "notes", "habits", "rss"]],
	["music", "Music and films", "music", ["spotify", "radio", "sonos", "plex", "jellyfin"]],
	["house", "Smart home", "home", ["homeassistant", "googlehome", "hue", "lights", "wled"]],
	["gaming", "Gaming", "gamepad", ["games", "gamestate", "simracing", "hwinfo", "gameservers"]],
	["lab", "Home lab", "server", ["docker", "proxmox", "nas", "uptimekuma", "network", "grafana", "torrents"]],
];
export const TEAM = ["github", "gitlab", "jira", "linear", "slack"].map(page);
export const LIVE = ["youtube", "streamerbot", "soundboard"].map(page);
const lounge = {
	id: "x-lounge",
	name: "Lounge",
	icon: "tv",
	cols: 8,
	rows: 5,
	widgets: [
		{ id: "x-lounge-remote", type: "remotes.remote", x: 0, y: 0, w: 5, h: 10, requires: "remotes" },
		{ id: "x-lounge-sound", type: "visualizer.sound", x: 5, y: 0, w: 11, h: 5, requires: "visualizer" },
		{ id: "x-lounge-walls", type: "wallpaperengine.library", x: 5, y: 5, w: 11, h: 5, requires: "wallpaperengine" },
	],
};
const profiles = PROFILES.map(([id, name, icon, ids]) => ({ id, name, icon, apps: [], pages: [...ids.map(page), ...(id === "music" ? [lounge] : [])] }));
export const pages = [...profiles.flatMap((p) => p.pages), ...TEAM, ...LIVE];
export const profileList = profiles.map((p) => ({ ...p, pages: p.pages.map((x) => x.id) }));
