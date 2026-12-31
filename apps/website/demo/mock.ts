// A fake DashHub server that lives in the page: the real Hub and editor bundles run unchanged,
// and every request they make to the PC is answered here from the fictional data set of capture/data.mjs.
import deckFile from "./capture/deck.json";
import { T0, cover, initialState } from "./capture/data.mjs";
import { lyricsUrl, readLrc, SONGS, track } from "./songs";
import { HOUSE, LAMP, REEL_PAGES, STAGE_PAGES, WIDE_PAGES } from "./stage";
import { lang, words } from "./words";
import { lookup, pathOf } from "../../ui/src/core/logic";
import qr from "./qr.svg";
import { actionMeta, controlMeta, now, setIn, type Deck, type Widget } from "../../ui/src/core/store";

// Each language is a file of its own, so a visitor only loads theirs.
const manifests = import.meta.glob<{ default: any }>("./capture/manifest.*.json");
const sharedFiles = import.meta.glob<{ default: Record<string, string> }>("../../../plugins/_shared/locales/{en,fr,es}.json");
const [{ default: manifestFile }, { default: sharedStrings }] = await Promise.all([
	(manifests[`./capture/manifest.${lang}.json`] ?? manifests["./capture/manifest.en.json"])(),
	sharedFiles[`../../../plugins/_shared/locales/${lang}.json`](),
]);

const KEY = "dashhub-demo-deck-2";
const channel = new BroadcastChannel("dashhub-demo");

const files = import.meta.glob(["../../../plugins/*/widget.{js,css}", "../../../plugins/_shared/*.{js,css}"], { query: "?url", import: "default", eager: true }) as Record<
	string,
	string
>;
const ext = (url: string | null) => url && files[`../../../plugins/${url.replace(/^\/ext\//, "").replace(/^games\//, "game_launcher/")}`];
const shared = Object.entries(files).filter(([path]) => path.includes("/_shared/"));
// ?shot=obs shows only shots/obs.json: one page, the state it needs, answers to its /p/ requests ("/p/x?panel=2" for one query) and pictures for its <img> URLs. The site only ships the one the landing page uses.
type Shot = { page: any; state?: Record<string, any>; routes?: Record<string, unknown>; images?: Record<string, string> };
const shots = (
	import.meta.env.DEV
		? import.meta.glob("./shots/*.json", { eager: true, import: "default" })
		: import.meta.glob("./shots/homeassistant.json", { eager: true, import: "default" })
) as Record<string, Shot>;
const shot = shots[`./shots/${new URLSearchParams(location.search).get("shot")}.json`];
// ?stage: the deck beside the PC on the landing page.
export const stage = new URLSearchParams(location.search).has("stage");
// Everywhere else every extension is on, with data to play with.
const samples = shot || stage ? null : await import("./samples");
const START = samples?.START ?? T0;
const freshState = (): Record<string, any> => (samples ? { ...samples.base(initialState()), weather: samples.state.weather } : initialState());
const manifest = {
	...manifestFile,
	shared: shared.map(([, url]) => url),
	strings: sharedStrings,
	plugins: manifestFile.plugins.map((p: any) => ({
		...p,
		script: ext(p.script),
		style: ext(p.style),
		enabled: !stage || p.enabled || ["obs", "twitch", "homeassistant"].includes(p.id),
		config: p.id === "weather" ? { ...p.config, city: initialState().weather.city } : p.config,
		adds: p.adds ?? { widgets: p.widgets.length, presets: p.presets.length, actions: p.actions.filter((a: any) => !a.hidden).length, controls: p.controls.length },
	})),
};

let coded: Set<string> | null = null;
export const onlyCodeOf = (ids: Iterable<string>) => (coded = new Set(ids));
const manifestNow = () =>
	coded
		? {
				...manifest,
				shared: manifest.plugins.some((p: any) => p.script && coded!.has(p.id)) ? manifest.shared : [],
				plugins: manifest.plugins.map((p: any) => (coded!.has(p.id) ? p : { ...p, script: null, style: null })),
			}
		: manifest;

const savedDeck = () => {
	try {
		return JSON.parse(localStorage.getItem(KEY) ?? "null");
	} catch {
		return null;
	}
};
const key = (id: string, x: number, y: number, w: number, h: number, label: string, icon: string, action: Record<string, any>, rule?: [string, string, string]) => ({
	id,
	type: "button",
	x,
	y,
	w,
	h,
	label,
	icon,
	iconSize: "l",
	requires: action.do.split(".")[0],
	actions: [action],
	...(rule && { rules: [{ name: label, conds: [{ path: rule[0], op: "true" }], active: true, icon: rule[1], label: rule[2] }] }),
});
const STREAM_PAGES = [
	{
		id: "obs",
		name: "OBS",
		icon: "video",
		cols: 8,
		rows: 5,
		requires: "obs",
		widgets: [
			{ id: "obs-scenes", type: "obs.scenes", x: 0, y: 0, w: 10, h: 6, requires: "obs" },
			{ id: "obs-status", type: "obs.status", x: 10, y: 0, w: 6, h: 4, requires: "obs" },
			key("obs-live", 10, 4, 6, 2, "Go live", "broadcast", { do: "obs.stream" }, ["obs.streaming", "stop", "End stream"]),
			key("obs-mic", 0, 6, 4, 4, "Mic", "mic", { do: "obs.mic" }, ["obs.mic_muted", "mic-off", "Mic muted"]),
			key("obs-replay", 4, 6, 6, 2, "Replay buffer", "repeat", { do: "obs.replay" }, ["obs.replay", "repeat", "Replay buffer"]),
			key("obs-brb", 4, 8, 6, 2, "Be right back", "pause", { do: "flow.call", sequence: "brb" }),
			{ id: "obs-mixer", type: "obs.mixer", x: 10, y: 6, w: 6, h: 4, requires: "obs" },
		],
	},
	{
		id: "twitch",
		name: "Twitch",
		icon: "chat",
		cols: 8,
		rows: 5,
		requires: "twitch",
		widgets: [
			{ id: "tw-chat", type: "twitch.chat", x: 0, y: 0, w: 10, h: 10, requires: "twitch" },
			{ id: "tw-events", type: "twitch.events", x: 10, y: 0, w: 6, h: 6, requires: "twitch" },
			{ id: "tw-viewers", type: "value", x: 10, y: 6, w: 6, h: 2, label: "Viewers", icon: "eye", text: "{twitch.viewers}" },
			key("tw-clip", 10, 8, 3, 2, "Clip", "scissors", { do: "twitch.clip" }),
			key("tw-marker", 13, 8, 3, 2, "Marker", "bookmark", { do: "twitch.marker" }),
		],
	},
];
const startDeck = () => {
	const film = structuredClone(deckFile.pages);
	const id = (name: string) => film.find((p: any) => p.name === name)!.id;
	const { pages, profileList, TEAM, LIVE } = structuredClone({ pages: samples!.pages, profileList: samples!.profileList, TEAM: samples!.TEAM, LIVE: samples!.LIVE });
	return {
		...deckFile,
		pages: [...film, ...structuredClone(STREAM_PAGES), ...pages, { id: "sandbox", name: "Sandbox", icon: "star", cols: 8, rows: 5, widgets: [] }],
		profiles: [
			{ id: "general", name: "General", icon: "gamepad", pages: [...film.map((p: any) => p.id), "sandbox"], apps: ["steam.exe", "discord.exe"] },
			{ id: "dev", name: "Development", icon: "terminal", pages: [id("Work"), ...TEAM.map((p) => p.id)], apps: ["code.exe", "cursor.exe"] },
			{ id: "stream", name: "Streaming", icon: "broadcast", pages: ["obs", "twitch", ...LIVE.map((p) => p.id)], apps: ["obs64.exe"] },
			...profileList,
		],
		defaultProfile: "general",
		sequences: [
			{ id: "brb", name: "Be right back", actions: [{ do: "obs.scene", scene: "Be right back" }, { do: "obs.mic" }] },
			{ id: "start", name: "Start the show", actions: [{ do: "obs.scene", scene: "Starting soon" }, { do: "obs.stream" }] },
		],
	};
};
const stageDeck = () => ({ ...deckFile, pages: innerWidth < 300 ? REEL_PAGES : innerWidth > innerHeight ? WIDE_PAGES : STAGE_PAGES });
let deck: any = shot
	? { ...deckFile, pages: [shot.page], profiles: [{ id: "shot", name: shot.page.name, icon: shot.page.icon, pages: [shot.page.id] }], defaultProfile: "shot" }
	: stage
		? stageDeck()
		: (savedDeck() ?? startDeck());
const dismissed = new Set<string>();
let state: Record<string, any> = structuredClone(samples?.state ?? {});
// The pages of the start deck are drawn on this set: it wins, and the samples add what it leaves out.
merge(state, freshState());
if (samples) merge(state, structuredClone(samples.patch));
state.media = { ...state.media, ...track(0), playing: true, pos: 45, at: START };

const SCENES = ["Starting soon", "Gameplay", "Just chatting", "Be right back"];
let liveSince = START - 4352;
const span = (seconds: number) => {
	const s = Math.max(0, Math.floor(seconds));
	const two = (n: number) => String(n).padStart(2, "0");
	return s >= 3600 ? `${Math.floor(s / 3600)}:${two(Math.floor((s % 3600) / 60))}:${two(s % 60)}` : `${two(Math.floor(s / 60))}:${two(s % 60)}`;
};
const CHAT = [
	["pixelmoth", "#e57175", "that dodge was clean"],
	["neonfox", "#7aa2f7", "what headset is that?"],
	["quietkeys", "#9ece6a", "gg"],
	["lumen_ok", "#e0af68", "first time here, love the overlay"],
	["harborlight", "#bb9af7", "lyrics on stream when?"],
	["pixelmoth", "#e57175", "clip it!"],
	["tidewalker", "#7dcfff", "back from dinner, did I miss the boss?"],
	["neonfox", "#7aa2f7", "the mixer page is so smooth"],
	["quietkeys", "#9ece6a", "hydrate check"],
];
let chatAt = 5;
merge(state, {
	obs: {
		connected: true,
		status: "ready",
		scene: "Gameplay",
		scenes: SCENES,
		current: { Gameplay: true },
		previous: "Starting soon",
		streaming: true,
		recording: false,
		paused: false,
		reconnecting: false,
		replay: true,
		virtualcam: false,
		studio: false,
		preview: "",
		previewing: {},
		muted: { "Desktop audio": false, Mic: false, Music: false },
		volume: { "Desktop audio": 0.72, Mic: 0.86, Music: 0.38 },
		inputs: ["Desktop audio", "Mic", "Music"],
		mixer: ["Desktop audio", "Mic", "Music"],
		monitored: {},
		visible: {},
		filters: {},
		playing: {},
		profile: "Main",
		profile_on: { Main: true },
		collection: "Main",
		collection_on: { Main: true },
		transition: "Fade",
		transition_on: { Fade: true },
		transition_ms: 300,
		meters: false,
		mic: "Mic",
		mic_muted: false,
	},
	obs_stats: { cpu: 6.4, memory: 418, fps: 60, frame_ms: 2.1, disk: 214.6, low_disk: false, bitrate: 6040, dropped: 12, dropped_pct: 0.02, dropping: 0, dropping_now: false },
	obs_time: { stream: span(START - liveSince), record: "" },
	twitch: { connected: true, events: true, viewers: 128 },
	twitch_chat: CHAT.slice(0, chatAt).map(([name, color, text], i) => ({ id: `c${i}`, name, color, text })),
	twitch_feed: [
		{ id: "f1", icon: "heart", title: "harborlight followed", time: START - 1260 },
		{ id: "f2", icon: "star", title: "lumen_ok subscribed", body: "Tier 1, 3 months", time: START - 640 },
		{ id: "f3", icon: "users", title: "Raid from tidewalker", body: "24 viewers", time: START - 210 },
	],
});
const STEPS: Record<string, string[]> = {
	s1: [words.step_read, words.step_found, words.step_edited, words.step_next],
	s2: ["Read UsageTile.js", "Added the warning under each meter", "Checked it in light and dark"],
	s3: ["Read the install page", "Fixed 3 broken links", "Built the site"],
	s4: ["Waiting for the next task"],
};
function sessions() {
	return freshState()
		.agents.sessions.filter((s: any) => !dismissed.has(s.id))
		.map((s: any) => ({ ...s, log: stage ? STEPS[s.id].map((text, i, all) => ({ t: START - 60 * (all.length - i), text, status: "done" })) : s.log }));
}

if (shot?.state) merge(state, structuredClone(shot.state));
if (stage) {
	merge(state, structuredClone(shots["./shots/homeassistant.json"].state));
	for (const [id, name] of Object.entries(HOUSE)) state.homeassistant_entities[0][id].name = name;
	state.homeassistant_rooms.living_room.name = words.living_room;
	state.homeassistant_rooms.living_room.devices.length = 2;
	// One player for the whole house: the speaker plays what the PC plays, and the door reads as on while it is open.
	Object.assign(state.homeassistant_entities[0]["media_player.living_speaker"], { title: SONGS[0].title, artist: SONGS[0].artist, source: "Bluetooth" });
	Object.assign(state.homeassistant_entities[0]["cover.living_blinds"], { stop: false });
	Object.assign(state.weather, {
		city: words.city,
		temp: 8,
		high: 11,
		low: 5,
		condition: words.clear,
		icon: new Date().getHours() >= 8 && new Date().getHours() < 18 ? "sun" : "moon",
	});
	// Each session has a few steps to read once it is opened.
	state.agents.sessions = sessions();
	// The film's clock stands still in December 2026: the usage meters count from today.
	for (const plan of [state.agents.claude, state.agents.codex]) {
		plan.five_hour.resets_at += Date.now() / 1000 - T0;
		plan.seven_day.resets_at += Date.now() / 1000 - T0;
	}
}

const svg = (text: string) => `data:image/svg+xml,${encodeURIComponent(text)}`;
// The app icons of the stage are files of the site.
const shotImage = (asked: string) => {
	const url = samples?.samePicture(asked) ?? asked;
	return Object.entries(shot?.images ?? samples?.images ?? {}).find(([path]) => url.startsWith(path))?.[1] ?? (url === asked ? undefined : url);
};
const asset = (url: string) =>
	shotImage(url) ??
	(stage && url.startsWith("/icons/")
		? `/home/logos/${url.slice(7)}`
		: url.startsWith("/p/media/art")
			? (state.media.art ?? svg(cover))
			: url.startsWith("/__avatar/")
				? `/home/avatars/${url.match(/\d/)?.[0] ?? 0}.webp`
				: null);

// Images ask for /p/media/art and /__avatar/ directly, without fetch.
const src = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src")!;
Object.defineProperty(HTMLImageElement.prototype, "src", {
	...src,
	set(value: string) {
		src.set!.call(this, asset(String(value)) ?? value);
	},
});

class FakeSource extends EventTarget {
	static CLOSED = 2;
	readyState = 1;
	onopen: (() => void) | null = null;
	onerror: (() => void) | null = null;
	constructor(url: string) {
		super();
		if (!url.startsWith("/api/events")) return;
		sources.add(this);
		setTimeout(() => {
			this.onopen?.();
			for (const [type, data] of [
				["time", shot ? Date.now() / 1000 : START],
				["build", "demo"],
				["deck", deck],
				["state", state],
			] as const)
				this.emit(type, data);
			startClock();
		});
	}
	emit(type: string, data: unknown) {
		this.dispatchEvent(new MessageEvent(type, { data: typeof data === "string" ? data : JSON.stringify(data) }));
	}
	close() {
		sources.delete(this);
	}
}
const sources = new Set<FakeSource>();
const publish = (type: string, data: unknown) => sources.forEach((s) => s.emit(type, data));
(window as any).EventSource = FakeSource;

function merge(into: any, patch: any) {
	for (const [k, v] of Object.entries(patch)) {
		if (v === null) delete into[k];
		else if (v && typeof v === "object" && !Array.isArray(v) && into[k] && typeof into[k] === "object" && !Array.isArray(into[k])) merge(into[k], v);
		else into[k] = v;
	}
}

let watcher = (_slice: Record<string, any>) => {};
export function watchState(fn: typeof watcher) {
	watcher = fn;
	fn(state);
}

export function setState(patch: Record<string, any>) {
	merge(state, structuredClone(patch));
	const slice = Object.fromEntries(Object.keys(patch).map((k) => [k, state[k] ?? null]));
	publish("state", slice);
	watcher(slice);
}

export function setTheme(theme: { accent?: string; mode?: string }) {
	deck = { ...deck, theme: { ...deck.theme, ...theme } };
	publish("deck", deck);
}

function setEntity(id: string, patch: Record<string, any>) {
	const [all] = state.homeassistant_entities;
	const next = { ...all[id], ...patch };
	const [kind, name] = id.split(".");
	setState({ homeassistant_entities: [{ ...all, [id]: next }], homeassistant: { on: { [kind]: { [name]: next.on } } } });
}

export const setPath = (parts: string[], value: unknown) =>
	// Its entities are held in a list, which a path would replace.
	parts[0] === "homeassistant_entities"
		? setEntity(parts[2], parts[3] === "level" ? { level: value, on: Number(value) > 0 } : { [parts[3]]: value })
		: setState(setIn({}, parts, value));

const media = (patch: Record<string, any>) => {
	setState({ media: { ...patch, at: now() } });
	if (samples) {
		const { pos, dur, playing } = state.media;
		setState(Object.fromEntries(samples.MUSIC_APPS.map((app) => [app, { ...samples.tune(app, song), pos, dur, playing, at: now(), rev: state[app].rev + 1 }])));
	}
	const speaker = state.homeassistant_entities?.[0]["media_player.living_speaker"];
	if (stage && speaker)
		setEntity("media_player.living_speaker", {
			title: state.media.title,
			artist: state.media.artist,
			on: state.media.playing,
			state: state.media.playing ? "playing" : "paused",
		});
};
const songPos = () => (state.media.playing ? state.media.pos + now() - state.media.at : state.media.pos);
let song = 0;
const skip = (by: number) => {
	song = (song + by + SONGS.length) % SONGS.length;
	media({ ...track(song), pos: 0, playing: true });
};
const PLAYER = new RegExp(`^(${["media", ...(samples?.MUSIC_APPS ?? [])].join("|")})\\.(toggle|next|prev|seek|play|pause|resume|playlist|liked_songs)$`);
function runPlayer(what: string, a: Record<string, any>) {
	if (what === "next" || what === "prev") skip(what === "next" ? 1 : -1);
	else if (what === "seek") media({ pos: a.pos });
	else if (what === "toggle" || what === "pause" || what === "resume") media({ pos: songPos(), playing: what === "toggle" ? !state.media.playing : what === "resume" });
	else skip(samples!.songOf(a.uri ?? a.playlist) - song);
}
// "Set the brightness to 40" moves what the slider of the same extension shows.
function runLevel(a: Record<string, any>) {
	const [id, what] = a.do.split(".");
	if (!/^(set_brightness|set_volume|volume_to|volume_step)$/.test(what)) return false;
	const control = [...controlMeta.value.values()].find((c) => c.id.startsWith(`${id}.`) && c.value);
	if (!control) return false;
	const path = pathOf(control.value!, a);
	const was = Number(lookup(state, control.value!, a)) || 0;
	const asked = a.percent ?? a.level ?? a.value;
	const level = what === "volume_step" ? was + (Number(a.step) || 0) / 100 : a.relative ? was + asked / 100 : asked / 100;
	if (!Number.isFinite(level)) return false;
	setPath(path, Math.min(1, Math.max(0, level)));
	return true;
}
const liveClock = () => setState({ obs_time: { stream: state.obs.streaming ? span(now() - liveSince) : "" } });

// What the PC on the landing page is asked to do: lock, sleep, open a window.
let asked = 0;
const ask = (what: string) => setState({ pc: { do: what, n: ++asked } });
const LIGHTS = [LAMP, "light.shelf_strip", "light.ceiling"];
const light = (id: string, level: number) => setEntity(id, { on: level > 0, level, state: level > 0 ? "on" : "off" });
const blinds = (level: number) => setEntity("cover.living_blinds", { on: level > 0, level, state: level > 0 ? "open" : "closed" });

function runInHouse(a: Record<string, any>) {
	const id = a.entity ?? a.light;
	const e = state.homeassistant_entities[0][id];
	const kind = String(id).split(".")[0];
	const on = a.mode === "on" || (a.mode !== "off" && !e?.on);
	switch (a.do.slice("homeassistant.".length)) {
		case "light":
			return light(id, on ? e.level || 0.8 : 0);
		case "entity":
			if (kind === "media_player") return media({ pos: songPos(), playing: on });
			return kind === "light" ? light(id, on ? 0.8 : 0) : setEntity(id, { on, state: on ? "on" : "off" });
		case "command": {
			const open = a.command === "open" || a.command === "unlock" || (a.command === "toggle" && !e.on);
			if (kind === "lock") return setEntity(id, { on: open, state: open ? "unlocked" : "locked" });
			if (kind === "cover") return setEntity(id, { on: open, level: open ? 1 : 0, state: open ? "open" : "closed" });
			if (kind !== "media_player") return setEntity(id, { on: a.command === "start" });
			if (a.command === "next") return skip(1);
			if (a.command === "previous") return skip(-1);
			if (a.command === "play_pause") return media({ pos: songPos(), playing: !state.media.playing });
			if (a.command === "mute") return setEntity(id, { muted: !e.muted });
			return setEntity(id, { level: Math.min(1, Math.max(0, e.level + (a.command === "volume_up" ? 0.05 : -0.05))) });
		}
		case "set_level":
			return kind === "light" ? light(id, a.percent / 100) : kind === "cover" ? blinds(a.percent / 100) : setEntity(id, { level: a.percent / 100, muted: false });
		case "temperature": {
			const target = Math.min(e.max, Math.max(e.min, a.kind === "step" ? e.target + a.value : a.value));
			return setEntity(id, { target, doing: e.state === "off" ? "off" : target > e.current ? "heating" : "idle" });
		}
		case "option": {
			const [what, value] = [a.option.slice(0, a.option.indexOf(":")), a.option.slice(a.option.indexOf(":") + 1)];
			return setEntity(
				id,
				what === "mode" ? { state: value, on: value !== "off", doing: value === "off" ? "off" : e.target > e.current ? "heating" : "idle" } : { [what]: value }
			);
		}
		case "color":
			return setEntity(id, { on: true, state: "on", level: e.level || 0.8, ...(a.kind === "white" ? { kelvin: a.kelvin } : { rgb: a.color }) });
		case "scene":
		case "script":
			LIGHTS.forEach((x) => light(x, x === LAMP ? 0.2 : 0));
			return blinds(0);
		case "area":
		case "area_lights": {
			if (a.color) return;
			const lit = LIGHTS.some((x) => state.homeassistant_entities[0][x].on);
			const level = a.percent != null ? a.percent / 100 : a.mode === "off" || (a.mode === "toggle" && lit) ? 0 : 0.8;
			LIGHTS.forEach((x) => light(x, level));
		}
	}
}
function runOnStage(a: Record<string, any>) {
	if (/^windows\.(lock|sleep)$/.test(a.do)) ask(a.do.slice(8));
	else if (a.do === "windows.open") ask(`app:${a.path}`);
	else if (a.do === "discord.open_call" || a.do === "discord.open_channel") ask(a.do.slice(8));
	else if (a.do.startsWith("homeassistant.")) runInHouse(a);
	else if (a.do === "agents.refresh_usage") {
		const { pct } = state.agents.claude.five_hour;
		setState({ agents: { claude: { five_hour: { pct: Math.min(100, pct + 1) } } } });
	} else return false;
	return true;
}

const findWidget = (id: string): Widget | undefined => deck.pages.flatMap((p: any) => p.widgets).find((w: Widget) => w.id === id);

export function run(actions: Record<string, any>[], w: Record<string, any> = {}) {
	const out: { client: any[]; errors: string[] } = { client: [], errors: [] };
	for (const a of actions) {
		const params = { ...w, ...a };
		const meta = actionMeta.value.get(a.do);
		if (stage && runOnStage(params)) continue;
		else if (a.do === "flow.page") out.client.push(a);
		else if (a.do === "flow.call") {
			const sequence = deck.sequences?.find((x: any) => x.id === a.sequence);
			const inner = run(sequence?.actions ?? [], w);
			out.client.push(...inner.client);
			out.errors.push(...inner.errors);
		} else if (a.do === "obs.scene" && state.obs.scenes.includes(a.scene)) {
			setState({ obs: { previous: state.obs.scene, scene: a.scene, current: Object.fromEntries(SCENES.map((x) => [x, x === a.scene ? true : null])) } });
		} else if (a.do === "obs.mic") {
			const muted = !state.obs.mic_muted;
			setState({ obs: { mic_muted: muted, muted: { Mic: muted } } });
		} else if (a.do === "obs.mute") {
			const muted = !state.obs.muted[params.input];
			setState({ obs: { muted: { [params.input]: muted }, ...(params.input === "Mic" && { mic_muted: muted }) } });
		} else if (a.do === "obs.stream") {
			liveSince = now();
			setState({ obs: { streaming: !state.obs.streaming } });
			liveClock();
		} else if (a.do === "obs.set_volume") setState({ obs: { volume: { [a.input]: a.level / 100 } } });
		else if (PLAYER.test(a.do)) runPlayer(a.do.split(".")[1], params);
		else if (a.do === "discord.user_volume" || a.do === "discord.user_mute") {
			const patch = a.do === "discord.user_mute" ? { local_mute: a.mute } : { volume: a.volume };
			setState({ discord: { members: state.discord.members.map((m: any) => (m.id === a.user ? { ...m, ...patch } : m)) } });
		} else if (a.do === "discord.set_volume") setState({ discord: { [a.side]: a.value, [`${a.side}_ratio`]: a.value / 100 } });
		else if (samples?.ACTS[a.do]) setState(samples.ACTS[a.do](state, params, now()));
		else if (samples && /^homeassistant\.(light|entity|command|set_level|temperature|option|color|scene|script|area|area_lights)$/.test(a.do)) runInHouse(params);
		else if (samples && runLevel(params)) continue;
		else if (meta?.active && typeof (lookup(state, meta.active, params) ?? false) === "boolean") {
			setPath(pathOf(meta.active, params), !lookup(state, meta.active, params));
		} else out.errors.push(`Demo: on your PC, this would run “${meta?.label ?? a.do}”.`);
	}
	return out;
}

export function requestApproval() {
	dismissed.delete("s1");
	setState({
		pc: { agent: "ask" },
		agents_approvals: {
			a1: {
				id: "a1",
				app: "Claude Code",
				project: "storefront",
				cwd: "~/code/storefront",
				tool: "Bash",
				detail: "pnpm test --filter checkout",
				options: [{ id: "allow", label: words.allow }, { id: "deny", label: words.deny }, ...(stage ? [] : [{ id: "session", label: words.session }])],
			},
		},
		agents: { attention: 1, working: 1, sessions: sessions().map((s: any) => (s.id !== "s1" ? s : { ...s, status: "approval", detail: "Bash", approvals: ["a1"] })) },
	});
	if (!stage) publish("notify", { id: "b1", app: "Claude Code", title: "Permission needed", body: "storefront · Bash", time: now(), sticky: true, approval_id: "a1" });
}

export function dropApproval() {
	const { attention, working } = freshState().agents;
	setState({ pc: { agent: "" }, agents_approvals: { a1: null }, agents: { sessions: sessions(), attention, working } });
}

function decide(choice: string) {
	const allowed = choice !== "deny";
	setState({
		pc: { agent: choice },
		agents_approvals: { a1: null },
		agents: {
			attention: 0,
			working: 2,
			sessions: sessions().map((s: any) => (s.id !== "s1" ? s : { ...s, detail: allowed ? "Bash, pnpm test --filter checkout" : "Waiting for you", approvals: [] })),
		},
	});
}

/* The tests take a moment, then the session is over on both screens. */
function finish(choice: string) {
	if (state.pc?.agent !== choice) return;
	setState({
		pc: { agent: "done" },
		agents: { working: 1, sessions: sessions().map((s: any) => (s.id !== "s1" ? s : { ...s, status: "done", detail: "" })) },
	});
}

const AGENTS_ON_PC = ["claude", "codex", "copilot", "gemini", "cursor"];
const hooks = Object.fromEntries(
	(manifestFile as any).hook_agents.map((id: string) => [
		id,
		{ found: AGENTS_ON_PC.includes(id), state: id === "claude" ? "installed" : "absent", statusline: id === "claude" ? "dashhub" : "none", path: `~/.${id}/settings.json` },
	])
);

// The server's own defaults, from the manifest build, so a new setting shows up here without touching the demo.
let settings = {
	...manifestFile.settings,
	hub_ip: "192.168.1.42",
	pc_ip: "auto",
	port: 47615,
	onboarded: true,
	disabled: [] as string[],
	clients: [{ ip: "192.168.1.63", name: "Kitchen tablet", can: "view" }],
	casts: [{ ip: "192.168.1.42", name: "Desk display", show: "" }],
};
const settingsView = () => ({
	settings,
	running: { port: settings.port, pc_ip: "192.168.1.20", hub_ip: settings.hub_ip },
	language: "en",
	languages: { en: "English", fr: "Français" },
	system_language: "en",
	managed: true,
	log: "",
	restart: false,
});

const APPS = [
	["Steam", "steam.exe"],
	["Discord", "Discord.exe"],
	["Spotify", "Spotify.exe"],
	["Visual Studio Code", "Code.exe"],
	["Windows Terminal", "WindowsTerminal.exe"],
	["Firefox", "firefox.exe"],
	["OBS Studio", "obs64.exe"],
].map(([name, process]) => ({ name, process, path: `C:\\Program Files\\${name}\\${process}` }));

const NO_PC = "The demo has no PC behind it: download DashHub to do this for real.";

// The made-up forecast is in Celsius, like Open-Meteo answers by default.
function weatherIn(unit: string) {
	const w = { ...state.weather, ...structuredClone(freshState().weather) };
	if (unit !== "fahrenheit") return w;
	const f = (c: number) => Math.round((c * 9) / 5 + 32);
	return {
		...w,
		temp: f(w.temp),
		feels: f(w.feels),
		high: f(w.high),
		low: f(w.low),
		hours: w.hours.map((h: any) => ({ ...h, temp: f(h.temp) })),
		days: w.days.map((d: any) => ({ ...d, high: f(d.high), low: f(d.low) })),
	};
}

// Every list an extension's fields ask the PC for answers here: made-up entries for the extensions the demo shows,
// an empty list for the rest, so a field added to any extension works in the demo without touching it.
const LISTS_FROM_PC = new Set([...JSON.stringify(manifestFile).matchAll(/"url":\s*"(\/p\/[^"?]+)/g)].map((m) => m[1]));
const options = (icon: string, names: string[]) => names.map((x) => ({ value: x, label: x, icon }));
const OBS_SOURCES = ["Camera", "Game capture", "Overlay", "Alerts"];
const DEMO_LISTS: Record<string, () => unknown[]> = {
	"/p/obs/sources": () => options("image", OBS_SOURCES),
	"/p/obs/all": () => [...options("video", SCENES), ...options("image", OBS_SOURCES), ...options("mic", state.obs.inputs)],
	"/p/obs/filtered": () => options("image", ["Camera", "Mic"]),
	"/p/obs/filters": () => options("sliders", ["Color correction", "Noise suppression"]),
	"/p/obs/transitions": () => options("repeat", ["Fade", "Cut", "Stinger"]),
	"/p/obs/collections": () => options("folder", ["Main"]),
	"/p/obs/profiles": () => options("user", ["Main"]),
	"/p/obs/media": () => options("play", ["Intro video"]),
	"/p/obs/browsers": () => options("globe", ["Alerts"]),
	"/p/obs/texts": () => options("type", ["Now playing", "Sub goal"]),
	"/p/habits/list": () => [
		{ value: "water", label: "Drink water" },
		{ value: "stretch", label: "Stretch" },
		{ value: "read", label: "Read 20 pages" },
	],
	"/p/twitch/categories": () => options("gamepad", ["Just Chatting", "Music", "Software and Game Development"]),
};

const INSTALLS = new Set(
	(manifestFile as any).plugins
		.flatMap((x: any) => x.settings ?? [])
		.filter((f: any) => f.kind === "installs")
		.map((f: any) => f.url)
);
const PHONE = "0123456789abcdef01234567";
const SCREENS = [
	{ id: "c:192.168.1.42", name: "Desk display", kind: "cast", can: "control", sizes: { l: [1024, 600, 1], now: "l" } },
	{ id: "b:192.168.1.63", name: "Kitchen tablet", kind: "browser", can: "view", sizes: { p: [800, 1280, 1.5], l: [1280, 800, 1.5], now: "l" } },
	{ id: `a:${PHONE}`, name: "Phone", kind: "android", can: "control", sizes: { p: [412, 915, 2.6], l: [915, 412, 2.6], now: "l" } },
];
const DAYS: Record<string, number> = { day: 1, week: 5, month: 21, year: 230 };
function activityReport(period: string) {
	const n = DAYS[period] ?? 1;
	const midnight = new Date().setHours(0, 0, 0, 0) / 1000;
	const rows = (all: [string, number][]) => all.map(([label, value]) => ({ label, value: value * n }));
	return {
		screen: 412 * n,
		coding: 188 * n,
		gaming: 64 * n,
		ai_assistance: 71 * n,
		away: 58 * n,
		unknown: 0,
		ai_added: 940 * n,
		ai_removed: 310 * n,
		ai_unmeasured: 0,
		day_bounds: n === 1 ? { arrival: midnight + 32700, departure: null, breaks: 4, break_seconds: 3480 } : null,
		applications: rows([
			["Visual Studio Code", 188],
			["Google Chrome", 97],
			["Steam", 64],
			["Discord", 41],
			["Spotify", 22],
		]),
		projects: rows([
			["website", 121],
			["overlay", 67],
		]),
	};
}

// What the page reports on its own, without a button behind it.
const SILENT = new Set(["/api/client-error", "/api/screen", "/p/spotify/seen"]);
const newId = () => crypto.randomUUID().replaceAll("-", "").slice(0, 12);

const found = new Map<string, [number, string][]>();
async function lyricsOf(asked: (typeof SONGS)[number]) {
	const key = `${asked.title}|${asked.artist}`;
	try {
		if (!found.has(key)) found.set(key, readLrc((await (await realFetch(lyricsUrl(asked), { signal: AbortSignal.timeout(6000) })).json()).syncedLyrics));
	} catch {
		// Offline, or LRCLIB is busy: the demo goes on with the line it has.
	}
	return { lines: found.get(key)?.length ? found.get(key) : asked.lines, synced: true, key };
}

async function route(method: string, url: URL, body: any): Promise<unknown> {
	const p = url.pathname;
	const id = p.split("/").pop()!;
	const told = Object.entries(shot?.routes ?? {}).find(([key]) => key.split("?")[0] === p && url.search.includes(key.split("?")[1] ?? ""));
	if (told) return told[1];
	if (p === "/api/manifest") return manifestNow();
	if (p === "/api/ping") return {};
	if (p === "/api/admin/deck" || p === "/api/admin/deck/restore") {
		const restoring = p.endsWith("/restore");
		if (restoring) {
			const { pages, profiles, defaultProfile } = startDeck() as Deck;
			deck = { ...deck, pages, profiles, defaultProfile };
		} else {
			deck = body;
		}
		localStorage.setItem(KEY, JSON.stringify(deck));
		channel.postMessage(deck);
		return restoring ? { deck } : {};
	}
	if (p.startsWith("/api/press/")) {
		const w = findWidget(id);
		const gesture = url.searchParams.get("gesture");
		return run((gesture === "hold" ? w?.holdActions : gesture === "double" ? w?.doubleActions : w?.actions) ?? [], w);
	}
	if (p.startsWith("/api/tap/")) {
		const w = findWidget(id);
		const tap = controlMeta.value.get(w?.control)?.tap;
		return run(tap ? [{ do: tap }] : [], w);
	}
	if (p.startsWith("/api/do/")) return run([body], findWidget(id));
	if (p.startsWith("/api/control/")) {
		const w = findWidget(id);
		const meta = controlMeta.value.get(w?.control);
		if (stage && w?.control === "homeassistant.brightness") setEntity(w.light, { on: body.value > 0, level: body.value });
		else if (meta?.value) {
			setPath(pathOf(meta.value, w!), body.value);
			if (stage && meta.muted) setPath(pathOf(meta.muted, w!), false);
		}
		return {};
	}
	if (p === "/api/admin/run") return run(body.actions ?? []);
	if (p === "/api/admin/sequences") return (deck.sequences ?? []).map((x: any) => ({ value: x.id, label: x.name, icon: "play" }));
	if (p === "/api/admin/export") {
		const profile = deck.profiles?.find((x: any) => x.id === url.searchParams.get("profile")) ?? deck.profiles?.[0];
		return { version: 1, profile, pages: deck.pages.filter((x: any) => profile?.pages.includes(x.id)), sequences: deck.sequences ?? [], automations: [] };
	}
	if (p.startsWith("/api/admin/import")) throw new Error(NO_PC);
	if (p === "/p/obs/scenes") return SCENES.map((x) => ({ value: x, label: x, icon: "video" }));
	if (p === "/p/obs/inputs") return state.obs.inputs.map((x: string) => ({ value: x, label: x, icon: "mic" }));
	if (p === "/p/obs/levels") return {};
	if (p.startsWith("/api/admin/automation/")) return { errors: [`Demo: ${NO_PC}`] };
	if (p === "/api/admin/settings") {
		if (method === "PUT") settings = { ...settings, ...body };
		return settingsView();
	}
	if (p === "/api/admin/access") return { refused: ["192.168.1.77"], connected: [settings.hub_ip] };
	if (p === "/api/admin/canvases") return SCREENS.map(({ id, name, kind, sizes }) => ({ id, name, kind, owner: "", sizes }));
	if (p === "/api/admin/hosting") {
		const screens = SCREENS.map(({ id, name, kind, can }) => ({ id, name, kind, ip: id.slice(2), can, online: true, pages: "pc", own: false }));
		return { mode: "local", link: { ...(manifestFile as any).link, screens } };
	}
	if (p === "/api/admin/companion")
		return {
			devices: [
				{
					id: PHONE,
					name: "Phone",
					model: "Pixel 9",
					transport: "wifi",
					online: true,
					lastSeen: now(),
					revision: 1,
					ack: 1,
					screen: { can: "control" },
					settings: { fullScreen: true, awake: "charging", idleMinutes: 5, activeBrightness: 80, idleBrightness: 10, idleStyle: "clock" },
					state: { battery: 82, charging: true, internet: true, network: "wifi", ringer: "vibrate", mediaVolume: 40 },
				},
			],
		};
	if (p === "/api/admin/catalogue") return (await import("./capture/catalogue.en.json")).default;
	if (p === "/api/admin/catalogue/apply") {
		const { templates, made } = (await import("./capture/catalogue.en.json")).default as any;
		const pages = body.templates.map((x: string) => ({ ...structuredClone(templates.find((y: any) => y.id === x).page), id: newId() }));
		const pack = made[body.profile?.pack];
		const profile = body.profile && {
			apps: [],
			trigger: "manual",
			...pack,
			id: newId(),
			name: body.profile.name || pack?.name,
			icon: body.profile.icon || pack?.icon,
			pages: pages.map((x: any) => x.id),
		};
		return { pages, profile: profile ?? null, enabled: [] };
	}
	if (p === "/api/admin/network") return { detected: "192.168.1.20", interfaces: [{ name: "Ethernet", ip: "192.168.1.20" }], addresses: ["192.168.1.20"] };
	if (p === "/api/admin/discover") {
		await new Promise((r) => setTimeout(r, 900));
		return {
			devices: [
				{ name: "Desk display", model: "Google Nest Hub", ip: "192.168.1.42", screen: true, touch: true },
				{ name: "Living room TV", model: "Chromecast with Google TV", ip: "192.168.1.57", screen: true, touch: false },
			],
		};
	}
	if (p === "/api/admin/port") return { port: Number(url.searchParams.get("port")) || 47615, free: true };
	if (p === "/api/admin/cast") {
		if (method !== "GET") return { ok: true };
		const url = "http://192.168.1.20:47615/";
		return {
			url,
			casts: settings.casts.map((c) => ({
				...c,
				url,
				phase: "showing",
				error: null,
				failures: 0,
				last_ok: now(),
				reason: null,
				busy: null,
				page: true,
				confirmed: true,
				lost: false,
				can: "control",
				reachable: true,
			})),
		};
	}
	if (p === "/api/admin/themes") return (await import("../../server/dashhub/assets/themes.json")).default;
	if (p === "/api/admin/speakers")
		return [
			{ value: "screens", label: "Every screen", icon: "monitor" },
			...SCREENS.map((x) => ({ value: `screen:${x.id.slice(2)}`, label: x.name, group: "One screen", icon: "tv" })),
		];
	if (p === "/api/admin/restart" || p === "/api/admin/icon" || p === "/api/admin/browse") throw new Error(NO_PC);
	if (p === "/api/admin/updates") return { supported: true, reason: "", status: "up_to_date", automatic: true, current: manifestFile.version, latest: null, checked: now() };
	if (p === "/api/admin/market") {
		const { extensions } = await (await realFetch("/api/v1/extensions")).json();
		return { extensions: extensions.map((e: any) => ({ ...e, installed: manifest.plugins.some((x: any) => x.id === e.slug) })) };
	}
	if (p === "/api/admin/shares") return (await realFetch(`/api/v1/shares${url.search}`)).json();
	if (p.startsWith("/api/admin/shares/")) {
		const res = await realFetch(`/api/v1/shares/${encodeURIComponent(id)}`);
		if (!res.ok) throw new Error(NO_PC);
		return (await res.json()).data;
	}
	if (p === "/api/admin/market/install") throw new Error(NO_PC);
	if (p.startsWith("/api/admin/market/")) {
		const res = await realFetch(`/api/v1/extensions/${encodeURIComponent(id)}?dashhub=${manifestFile.version}`);
		if (!res.ok) throw new Error(NO_PC);
		const info = await res.json();
		const installed = manifest.plugins.some((x: any) => x.id === id);
		return { ...info, app_version: manifestFile.version, builtin: installed, installed, installed_tag: null };
	}
	if (p === "/api/admin/agents/hooks") return hooks;
	if (p === "/api/admin/agents/install") {
		for (const agent of body.agents) hooks[agent] = { ...hooks[agent], state: body.remove ? "absent" : "installed" };
		return { hooks, errors: {} };
	}
	if (p.startsWith("/api/admin/plugin/")) {
		const plugin = manifest.plugins.find((x: any) => x.id === id);
		if (plugin) Object.assign(plugin, "enabled" in body ? { enabled: body.enabled } : {}, body.config ? { config: { ...plugin.config, ...body.config } } : {});
		if (id === "weather" && body.config?.unit) setState({ weather: weatherIn(body.config.unit) });
		publish("manifest", "");
		return {};
	}
	if (p === "/api/admin/apps") return { running: APPS.slice(0, 4), installed: APPS };
	if (p === "/api/admin/processes") return APPS.map((a, i) => ({ name: a.process, count: 1 + (i % 3) }));
	if (p === "/api/admin/icons") return [];
	if (p === "/p/discord/guilds") return [{ value: "g1", label: "Night Owls" }];
	if (p === "/p/discord/channels") return url.searchParams.get("kind") === "voice" ? [{ value: "v1", label: "Squad voice" }] : [{ value: "c1", label: "squad" }];
	if (p === "/p/sonar/settings") return [];
	if (p === "/p/pet/sync") return body.now;
	if (p === "/p/media/lyrics") return lyricsOf(SONGS[song]);
	if (p === "/api/admin/automations/activity") return { runs: [], running: [] };
	if (p === "/api/admin/push/calls") return [];
	if (p === "/p/activity/metrics") return { ...(samples?.routes[p] as object), ...activityReport(url.searchParams.get("period") ?? "day") };
	if (p === "/p/games/libraries") return { libraries: [], games: [] };
	if (INSTALLS.has(p)) return { rows: [], empty: NO_PC };
	if (p === "/p/agents/decide") {
		decide(body.choice);
		if (stage && body.choice !== "deny") setTimeout(finish, 4200, body.choice);
		return {};
	}
	if (p === "/p/agents/dismiss") {
		dismissed.add(body.id);
		return (setState({ agents: { sessions: state.agents.sessions.filter((x: any) => x.id !== body.id) } }), {});
	}
	if (p === "/api/audio") return ((tuned = body.spectrum ?? []), {});
	const extra = samples?.extraRoutes[p];
	if (extra) return extra(url.searchParams, state);
	const sampled = Object.entries(samples?.routes ?? {}).find(([key]) => key.split("?")[0] === p && url.search.includes(key.split("?")[1] ?? ""));
	if (sampled && !DEMO_LISTS[p]) return sampled[1];
	if (LISTS_FROM_PC.has(p)) return DEMO_LISTS[p]?.() ?? [];
	if (import.meta.env.DEV) console.warn("Demo: no answer for", method, p);
	if (SILENT.has(p)) return {};
	// An empty answer would crash a window that expects a list. Every window can show an error.
	throw new Error(NO_PC);
}

// A QR code is a picture the PC draws, so here it always fails. This one leads to the download page.
document.addEventListener(
	"error",
	(e) => {
		const img = e.target;
		if (img instanceof HTMLImageElement && /\/(api\/admin\/(qr|companion\/(download-)?qr)|p\/spotify\/jam_code)\b/.test(img.src)) img.src = qr;
	},
	true
);

const realFetch = window.fetch.bind(window);
window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
	const url = new URL(input instanceof Request ? input.url : String(input), location.href);
	if (url.origin !== location.origin || !/^\/(api|p|__)\//.test(url.pathname)) return realFetch(input, init);
	const image = asset(url.pathname + url.search);
	if (image) return realFetch(image);
	try {
		const body = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
		// Not Response.json(): Safari has it from 17 only.
		return new Response(JSON.stringify(await route(init?.method ?? "GET", url, body)), { headers: { "Content-Type": "application/json" } });
	} catch (e) {
		return new Response((e as Error).message, { status: 400 });
	}
};

if (stage)
	matchMedia("(orientation: portrait)").addEventListener("change", () => {
		deck = stageDeck();
		publish("deck", deck);
	});
else
	channel.onmessage = (e) => {
		deck = e.data;
		publish("deck", deck);
	};

export function resetDemo() {
	localStorage.removeItem(KEY);
	channel.postMessage(startDeck());
	location.reload();
}

let paused = false;
export const pause = (on: boolean) => (paused = on);
if (!shot)
	setInterval(() => {
		if (paused) return;
		const drift = (v: number, lo: number, hi: number) => Math.round(Math.min(hi, Math.max(lo, v + (Math.random() - 0.5) * 8)));
		const s = state.system;
		const gpu = drift(s.gpu, 20, 60);
		setState({ system: { cpu: drift(s.cpu, 9, 48), gpu, gpus: [{ ...s.gpus[0], gpu }], net_down: Math.round(Math.random() * 60) / 10 } });
		setState({
			obs_stats: { bitrate: state.obs.streaming ? drift(6040, 5900, 6200) : 0, cpu: drift(6, 4, 9) },
			twitch: { viewers: drift(state.twitch.viewers, 110, 150) },
		});
		if (Math.random() < 0.35) {
			const [name, color, text] = CHAT[chatAt++ % CHAT.length];
			setState({ twitch_chat: [...state.twitch_chat, { id: `c${chatAt}`, name, color, text }].slice(-30) });
		}
	}, 2000);

// What the visualizers hear: a beat every half second, louder in the low bands. They only ask while one is on screen.
let tuned: string[] = [];
if (samples)
	setInterval(() => {
		if (paused || !tuned.length || !state.media.playing) return;
		const t = performance.now() / 1000;
		const beat = Math.exp(-(t % 0.5) * 7);
		const bands = Array.from({ length: 48 }, (_, i) => {
			const wave = 0.5 + 0.5 * Math.sin(t * (1.7 + i * 0.13) + i * 1.9) * Math.sin(t * 0.9 + i * 0.4);
			return Math.round(1000 * Math.min(1, (i < 9 ? 0.35 + 0.6 * beat : 0.15) + wave * (0.55 - i * 0.006))) / 1000;
		});
		for (const source of tuned) publish("spectrum", [source, ...bands]);
	}, 33);

// One tick a second, on the second of the stream itself: a plain interval drifts and shows a second twice, or skips one.
// It starts with the first connection, which sets the clock.
let ticking = !!shot;
function startClock() {
	if (ticking) return;
	ticking = true;
	tick();
}
function tick() {
	setTimeout(tick, 1005 - (((now() - liveSince) * 1000) % 1000));
	if (paused) return;
	if (state.obs.streaming) liveClock();
	if (state.media.playing && songPos() >= state.media.dur) skip(1);
	const heat = state.homeassistant_entities?.[0]["climate.living"];
	if (stage && heat?.doing === "heating" && Math.random() < 0.2) {
		const current = Math.min(heat.target, Math.round((heat.current + 0.1) * 10) / 10);
		setEntity("climate.living", { current, doing: current < heat.target ? "heating" : "idle" });
	}
}
