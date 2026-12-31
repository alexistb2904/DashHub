// What the pages of ./shots do not show: the music apps, remotes, instruments and wallpapers, the lists behind the fields of the editor,
// and what a press changes in the extensions that hold lists.
import { SONGS, track } from "./songs";

type State = Record<string, any>;
type Item = Record<string, any>;
const ALBUMS = ["÷", "Viva la Vida", "Spider-Verse", "Random Access Memories", "Harry's House"];
const PLAYLISTS = ["Late night drive", "Focus", "Sunday morning", "Road trip", "Throwbacks"];
const AVATARS = ["Nova", "Mika", "Juno", "Rafa"].map((name, i) => ({ id: `u${i}`, name, art: `/home/avatars/${i}.webp`, me: i === 0 }));

export const MUSIC_APPS = ["spotify", "applemusic", "deezer", "youtubemusic"];
const uri = (app: string, type: string, i: number) => (app === "spotify" ? `spotify:${type}:demo${type}${i}` : `${type}:${i}`);
const card = (app: string, type: string, i: number): Item => {
	const s = SONGS[i];
	const name = { track: s.title, album: ALBUMS[i], artist: s.artist, playlist: PLAYLISTS[i] }[type];
	const sub = type === "artist" ? "" : type === "playlist" ? "Nova" : s.artist;
	return {
		uri: uri(app, type, i),
		type,
		name,
		sub,
		art: s.art,
		...(type === "track" && { dur: s.dur, album: uri(app, "album", i), artist: uri(app, "artist", i) }),
		...(type === "playlist" && { count: 5, owner: "me" }),
	};
};
const cards = (app: string, type: string) => SONGS.map((_, i) => card(app, type, i));

/** What each music app says of the song that plays. */
export function tune(app: string, index: number) {
	const { title, artist, art, dur } = track(index);
	const own = app === "spotify" ? { album_uri: uri(app, "album", index), artist_uri: uri(app, "artist", index) } : {};
	return { track: title, artist, album: ALBUMS[index], art, dur, uri: uri(app, "track", index), ...own };
}
/** The song an address stands for. An album, an artist or a playlist starts with its own. */
export const songOf = (address: unknown) => Number(String(address ?? "").match(/(\d+)$/)?.[1] ?? 0) % SONGS.length;

const WALLPAPERS = [
	["w1", "Evening hills", "/home/wallpaper.webp"],
	["w2", "Elden Ring", "/home/elden-ring.webp"],
	["w3", "Forza Horizon", "/home/apps/forza.webp"],
	["w4", "Counter-Strike 2", "/home/apps/counter-strike-2.webp"],
	["w5", "Assetto Corsa", "/home/apps/assetto-corsa.webp"],
	["w6", "Dota 2", "/home/apps/dota-2.webp"],
];
const wall = (id: string, title: string) => ({
	wallpaper: id,
	title,
	on: { [id]: true },
	screens: [{ monitor: "m1", name: "Main monitor", wallpaper: id, title, v: id }],
});

const TV_KEYS =
	"power up down left right ok back home menu volume_up volume_down mute channel_up channel_down play_pause rewind forward red green yellow blue 0 1 2 3 4 5 6 7 8 9".split(" ");
const TV_LISTS = {
	sources: ["HDMI 1", "HDMI 2", "Live TV"].map((name, i) => ({ id: `s${i}`, name })),
	apps: ["Netflix", "YouTube", "Plex", "Spotify", "Disney+"].map((name) => ({ id: name.toLowerCase().replace(/\W/g, ""), name })),
};
const tv = {
	name: "Living room TV",
	kind: "webos",
	icon: "tv",
	problem: null,
	online: true,
	power: true,
	volume: 0.24,
	muted: false,
	source: null,
	app: "netflix",
	playing: true,
	title: null,
	keys: TV_KEYS,
	can: ["volume", "sources", "apps", "text", "off"],
	on: { netflix: true },
};
const phone = { name: "Phone", ready: true, why: "", connected: true, host: "Living room TV", on: { tv: true } };
const synth = { name: "Desk synth", online: true, input: true, notes: {}, cc: {}, pitch: {}, program: {}, on: {} };

const RUNNING: [string, string, string, number, number, number][] = [
	["obs64.exe", "OBS Studio", "Gameplay", 18.4, 612, 0],
	["chrome.exe", "Google Chrome", "DashHub on GitHub", 9.2, 3480, 0.55],
	["code.exe", "Visual Studio Code", "retry.ts, storefront", 6, 1290, 0],
	["discord.exe", "Discord", "#squad", 3.1, 702, 0.8],
	["spotify.exe", "Spotify", "Late night drive", 1.8, 410, 0.64],
	["steam.exe", "Steam", "Library", 0.9, 940, 0.42],
];
const audible = RUNNING.filter((x) => x[5]);
const processes = RUNNING.map(([name, , , cpu, ram_mb], i) => ({ name, cpu, ram_mb, count: [1, 34, 12, 6, 4, 9][i] }));
const SOUNDS = [
	["🎺", "Air horn"],
	["👏", "Applause"],
	["🥁", "Drum roll"],
	["🦆", "Quack"],
	["🎉", "Party"],
	["🦗", "Crickets"],
];

export const extraState = (now: number): State => ({
	windows: {
		apps: Object.fromEntries(audible.map((x) => [x[0], x[5]])),
		app_muted: Object.fromEntries(audible.map((x) => [x[0], false])),
		mixer: audible.map(([app, name, , , , volume]) => ({ app, name, volume, muted: false })),
	},
	windows_open: { list: RUNNING.map(([app, name, title], i) => ({ id: `${1000 + i}`, app, name, title, min: i === 5, active: i === 2 })) },
	system: {
		cpu_temp: 58,
		gpu_temp: 63,
		fan_rpm: 780,
		vram: 37,
		top_cpu: processes,
		top_ram: [...processes].sort((a, b) => b.ram_mb - a.ram_mb),
		cores_load: [12, 64, 8, 41, 33, 5, 47, 22, 18, 56, 9, 3, 35, 14, 29, 40],
	},
	discord_dms: AVATARS.slice(1).map(({ id, name }) => ({ id: `dm-${id}`, name, last: id })),
	discord_lobby: {
		g1: [
			{ id: "v1", name: "Squad voice", limit: 0, members: AVATARS.map(({ id, name, art }) => ({ id, name, avatar: art })) },
			{ id: "v2", name: "Chill", limit: 5, members: [] },
			{ id: "v3", name: "Streaming", limit: 0, members: [] },
		],
	},
	discord_sounds: { sounds: SOUNDS.map(([emoji, name], i) => ({ key: `s${i}`, name, emoji, guild: "g1" })) },
	games_disks: [
		{ drive: "C:", total_gb: 960, free_gb: 374, games_gb: 212 },
		{ drive: "D:", total_gb: 2000, free_gb: 820, games_gb: 934 },
	],
	...Object.fromEntries(
		MUSIC_APPS.map((app) => [
			app,
			{
				connected: true,
				problem: null,
				playing: true,
				...tune(app, 0),
				pos: 45,
				at: now,
				liked: true,
				shuffle: false,
				repeat: "off",
				volume: 0.64,
				rev: 1,
				...(app === "spotify"
					? {
							kind: "track",
							premium: true,
							stale: false,
							smart: false,
							saved: true,
							following: true,
							device: "Studio desktop",
							device_id: "d0",
							device_type: "computer",
							context: { uri: uri(app, "playlist", 0), type: "playlist", name: PLAYLISTS[0] },
							can: { prev: true, next: true, seek: true, shuffle: true, repeat: true },
						}
					: { can: ["like", "repeat", "seek", "shuffle", "volume", ...(app === "youtubemusic" ? ["dislike", "queue"] : [])] }),
				...(app === "youtubemusic" && { disliked: false, views: 6_400_000_000, published: "2017-01-30T00:00:00Z" }),
			},
		])
	),
	wallpaperengine: { running: true, paused: false, muted: false, ...wall("w1", "Evening hills") },
	remotes: { count: 1, devices: { default: tv, tv } },
	remotes_lists: { default: TV_LISTS, tv: TV_LISTS },
	midi: { count: 1, devices: { default: synth, synth } },
	bthid: { count: 1, phones: { auto: phone, phone } },
	clips: { recording: true, on: true, problem: "", seconds: 60, saving: 0, width: 2560, height: 1440, fps: 60, last: {} },
	osc: { apps: 1, values: { default: {} }, levels: { default: {} }, on: { default: {} } },
});

// What the samples hold, with more in it. Added last, over the state they make.
export const extraPatch = (now: number): State => ({
	discord: { channel_id: "v1", guild_id: "g1" },
	lights: { on: { all: true }, brightness: { all: 0.8 }, colors: { all: true }, whites: { all: true } },
	discord_chat: Object.fromEntries(
		AVATARS.slice(1).map(({ id, name }, i) => [
			`dm-${id}`,
			{
				name,
				messages: [
					{
						id: `${i + 1}`,
						author: name,
						time: new Date((now - 600 * (i + 1)) * 1000).toISOString(),
						text: ["are we still on for tonight?", "sent you the clip, look at the end", "thanks for the help earlier!"][i],
					},
				],
			},
		])
	),
	weather: {
		units: { wind: "km/h" },
		wind_dir: 210,
		gusts: 27,
		place: { name: "Rome", country: "Italy", lat: 41.9, lon: 12.5, timezone: "Europe/Rome", offset: 3600 },
		sky: { rise: now - 55_500, set: now - 22_500, next_rise: now + 30_960, daylight: 33_000 },
		air: { eu: 32, us: 44, pm2_5: 8, pm10: 15, ozone: 41, no2: 18, pollen: {} },
	},
});

const pick = (names: Record<string, string>, icon?: string) => Object.entries(names).map(([value, label]) => ({ value, label, ...(icon && { icon }) }));
const named = (list: string[], icon?: string) => list.map((label) => ({ value: label, label, ...(icon && { icon }) }));
const heard = (q: string) => (item: Item) => `${item.name} ${item.sub}`.toLowerCase().includes(q.toLowerCase());

const TRACKS = /track|song|liked|recent|queue|history/;
function browse(app: string, view: string) {
	const type = TRACKS.test(view) ? "track" : /artist/.test(view) ? "artist" : /album/.test(view) ? "album" : "playlist";
	return { items: cards(app, type).map((x, spot) => (view === "queue" ? { ...x, spot } : x)), next: null };
}
function search(app: string, q: string) {
	const kinds = ["track", "artist", "album", "playlist"];
	const found = Object.fromEntries(kinds.map((kind) => [kind, cards(app, kind).filter(heard(q))]));
	const groups = kinds.some((kind) => found[kind].length) ? found : Object.fromEntries(kinds.map((kind) => [kind, cards(app, kind)]));
	return { best: kinds.flatMap((kind) => groups[kind])[0], groups, next: null };
}

type Answer = (url: URLSearchParams, state: State) => unknown;
const music = (app: string): Record<string, Answer> => ({
	[`/p/${app}/browse`]: (q) => browse(app, q.get("view") ?? ""),
	[`/p/${app}/search`]: (q) => search(app, q.get("q") ?? ""),
	[`/p/${app}/find`]: (q) =>
		cards(app, (q.get("kinds") ?? "track").split(",")[0])
			.filter(heard(q.get("q") ?? ""))
			.map((x) => ({ value: x.uri, label: x.name, sub: x.sub })),
	[`/p/${app}/item`]: (q) => {
		const at = songOf(q.get("uri"));
		const type = q.get("uri")?.split(":").at(-2) ?? "playlist";
		return { head: { ...card(app, TYPES.has(type) ? type : "playlist", at), description: "" }, items: cards(app, "track"), next: null, saved: true, total: SONGS.length };
	},
});
const TYPES = new Set(["track", "album", "artist", "playlist"]);
const pictures = Object.fromEntries(WALLPAPERS.map(([id, , file]) => [id, file]));

/** The address of the sample that holds the picture another address asks for, or the file of the site that does. */
export function samePicture(url: string) {
	const asked = new URLSearchParams(url.split("?")[1]);
	if (url.startsWith("/p/wallpaperengine/")) return pictures[asked.get(url.includes("/thumb") ? "id" : "v") ?? ""] ?? url;
	if (url.startsWith("/p/games/cover?free=")) return `/p/games/cover?id=g${9 + Number(asked.get("free"))}x`;
	return url.replace("/p/homeassistant/live?", "/p/homeassistant/camera?");
}

export const extraRoutes: Record<string, Answer> = {
	...Object.assign({}, ...MUSIC_APPS.map(music)),
	"/p/spotify/queue": (_, s) => {
		const at = songOf(s.spotify.uri);
		return { current: card("spotify", "track", at), items: SONGS.slice(1).map((_x, i) => card("spotify", "track", (at + 1 + i) % SONGS.length)) };
	},
	"/p/spotify/connect": (_, s) =>
		["computer", "speaker", "smartphone", "tv"].map((type, i) => ({
			id: `d${i}`,
			name: SPEAKERS[i],
			type,
			active: s.spotify.device_id === `d${i}`,
			volume: 64 - i * 12,
			volume_ok: true,
			restricted: false,
		})),
	"/p/spotify/devices": () => SPEAKERS.map((label, i) => ({ value: `d${i}`, label })),
	"/p/spotify/playlists": () => cards("spotify", "playlist").map((x) => ({ value: x.uri, label: x.name, icon: "list" })),
	"/p/spotify/jam": () => ({ active: true, link: "https://getdashhub.app/", owner: true, queue_only: false, volume_control: true, members: AVATARS }),
	"/p/spotify/taste": () => ({ identity: "You are a **night owl** who comes back to **big choruses**.", artists: cards("spotify", "artist") }),
	"/p/spotify/contains": () => ({}),
	"/p/spotify/about": (_, s) => {
		const at = songOf(s.spotify.uri);
		return {
			track: {
				...card("spotify", "track", at),
				explicit: false,
				lossless: true,
				year: [2017, 2008, 2018, 2013, 2022][at],
				bpm: [96, 138, 90, 116, 174][at],
				key: 1,
				mode: "minor",
				camelot: "12A",
				plays: 4_200_000_000,
			},
			artist: { ...card("spotify", "artist", at), verified: true, listeners: 92_000_000, genres: ["pop"], bio: "" },
		};
	},
	"/p/wallpaperengine/library": () => WALLPAPERS.map(([value, label]) => ({ value, label, v: 1 })),
	"/p/wallpaperengine/monitors": () => pick({ "": "Every monitor", m1: "Main monitor" }),
	"/p/wallpaperengine/playlists": () => named(["Games", "Calm evenings"], "list"),
	"/p/wallpaperengine/profiles": () => named(["Work", "Play"], "monitor"),
	"/p/visualizer/sources": () => pick({ all: "Everything", "app:spotify": "Spotify", "app:chrome": "Google Chrome" }),
	"/p/remotes/devices": () => pick({ default: "First device", tv: "Living room TV" }, "tv"),
	"/p/remotes/keys": () => named(TV_KEYS),
	"/p/remotes/apps": () => TV_LISTS.apps.map((x) => ({ value: x.id, label: x.name })),
	"/p/remotes/sources": () => TV_LISTS.sources.map((x) => ({ value: x.id, label: x.name })),
	"/p/midi/devices": () => pick({ default: "First instrument", synth: "Desk synth" }, "piano"),
	"/p/midi/inputs": () => pick({ synth: "Desk synth" }, "piano"),
	"/p/midi/notes": () =>
		Array.from({ length: 49 }, (_, i) => ({ value: 36 + i, label: `${["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][i % 12]}${Math.floor(i / 12) + 2}` })),
	"/p/bthid/phones": () => pick({ auto: "Any connected phone", phone: "Phone" }, "phone"),
	"/p/bthid/hosts": () => pick({ tv: "Living room TV" }, "tv"),
	"/p/clips/screens": () => pick({ m1: "Main monitor" }, "monitor"),
	"/p/clips/microphones": () => pick({ "input:default": "Default microphone" }, "mic"),
	"/p/clips/sources": () => pick({ "output:default": "Everything this PC plays", "app:discord": "Discord" }, "volume"),
	"/p/games/games": (_, s) => s.games_library.map((x: Item) => ({ value: x.id, label: x.name, icon: "gamepad" })),
	"/p/games": (_, s) => s.games_library.map((x: Item) => ({ value: x.id, label: x.name, icon: "gamepad" })),
	"/p/games/free": (_, s) =>
		s.games_library.slice(-3).map((g: Item, i: number) => ({ title: g.name, when: i < 2 ? "now" : "next", start: day(i < 2 ? -2 : 4), end: day(i < 2 ? 5 : 11) })),
	"/p/games/steam_list": (_, s) =>
		s.games_library
			.slice(1, 9)
			.map((g: Item, i: number) => ({ id: g.id, name: g.name, owned: false, currency: "EUR", was: 3999, discount: 25 + i * 5, price: Math.round(3999 * (0.75 - i * 0.05)) })),
	"/p/games/discover": (q, s) => {
		const from = Math.floor(Math.random() * s.games_library.length);
		return Array.from({ length: Number(q.get("count")) || 3 }, (_, i) => s.games_library[(from + i * 5) % s.games_library.length]).map((g: Item) => ({
			id: g.id,
			name: g.name,
			score: 90,
			price: 1999,
			currency: "EUR",
		}));
	},
	"/p/homeassistant/entities": (q, s) => {
		const kinds = (q.get("d") ?? "").split(",").filter(Boolean);
		return kinds.includes("scene") ? SCENES : ofKind(s, ...kinds);
	},
	"/p/homeassistant/history": (q, s) => {
		const hours = Number(q.get("hours")) || 24;
		const level = Number(s.homeassistant_entities[0][q.get("entity") ?? ""]?.state) || 20;
		const end = Date.now() / 1000;
		return { points: Array.from({ length: 49 }, (_, i) => [end - (hours * 3600 * (48 - i)) / 48, Math.round((level + Math.sin(i / 5) * level * 0.08) * 10) / 10]) };
	},
	"/p/homeassistant/watch": () => ({}),
	"/p/googlehome/rooms": (_, s) => rows(s.googlehome_home.rooms, "home"),
	"/p/googlehome/thermostats": (_, s) => rows(s.googlehome_nest, "thermometer"),
	"/p/network/targets": (_, s) => rows(s.network.targets, "wifi"),
	"/p/grafana/dashboards": () => pick({ home: "Home server" }, "grafana"),
	"/p/grafana/panels": () => pick({ 1: "CPU", 2: "Memory", 3: "Temperature", 4: "Requests" }),
	"/p/mqtt/devices": (_, s) => rows(s.mqtt_cards ?? {}, "home"),
	"/p/lights/effects": () => named(["Aurora", "Rainbow", "Fireplace", "Ocean", "Candle", "Party"], "sparkle"),
	"/p/lights/profiles": () => named(["Work", "Gaming", "Night"], "layers"),
	"/p/discord/sounds": () => SOUNDS.map(([, label], i) => ({ value: `s${i}`, label })),
	"/p/homeassistant/light": (_, s) => ofKind(s, "light"),
	"/p/homeassistant/script": () => pick({ "script.goodnight": "Goodnight" }, "moon"),
	"/p/homeassistant/scene": () => SCENES,
	"/p/homeassistant/areas": (_, s) => Object.entries(s.homeassistant_rooms).map(([value, r]) => ({ value, label: (r as Item).name })),
	"/p/lights/lights": (_, s) => pick({ all: "All the lights", ...s.lights.names }, "lightbulb"),
	"/p/googlehome/casts": (_, s) => rows(s.googlehome_casts, "speaker"),
	"/p/googlehome/things": (q, s) => {
		const kinds = (q.get("kinds") ?? "").split(",").filter(Boolean);
		return [
			...rows(Object.fromEntries(Object.entries(s.googlehome_home.things).filter(([, x]) => !kinds.length || kinds.includes((x as Item).kind))), "home"),
			...(kinds.includes("cast") ? rows(s.googlehome_casts, "speaker").map((x) => ({ ...x, value: `c:${x.value}` })) : []),
		];
	},
	"/p/streamlabs/scenes": (_, s) => named(s.streamlabs.scenes, "video"),
	"/p/streamlabs/inputs": (_, s) => named(s.streamlabs.inputs, "mic"),
	"/p/github/repos": () => named(["storefront", "dashboard", "docs-site"], "github"),
	"/p/github/branches": () => named(["main", "develop"]),
	"/p/calendar/calendars": (_, s) => pick(Object.fromEntries(s.calendar_events.map((x: Item) => [x.calendar_id, x.calendar])), "calendar"),
	"/p/trello/boards": (_, s) => rows(s.trello?.boards ?? {}, "list"),
	"/p/windows/apps": () => pick({ "chrome.exe": "Google Chrome", "discord.exe": "Discord", "spotify.exe": "Spotify", "steam.exe": "Steam" }, "app"),
	"/p/windows/window_apps": () => pick({ "chrome.exe": "Google Chrome", "discord.exe": "Discord", "code.exe": "Visual Studio Code" }, "app"),
	"/p/windows/audio_devices": () => named(["Headset", "Speakers"], "headphones"),
	"/p/windows/window_screens": () => pick({ 1: "Main monitor", 2: "Second monitor" }, "monitor"),
	"/p/brightness/displays": () => pick({ 1: "Main monitor", 2: "Second monitor" }, "monitor"),
	"/p/weather/cities": (q) => named(["Paris", "London", "New York", "Rome", "Madrid", "Tokyo"]).filter((x) => x.label.toLowerCase().includes((q.get("q") ?? "").toLowerCase())),
};
const SCENES = pick({ "scene.movie_mode": "Movie mode", "script.goodnight": "Goodnight" }, "star");
const rows = (of: Record<string, Item>, icon: string) => Object.entries(of).map(([value, x]) => ({ value, label: x.name, icon }));
const ofKind = (s: State, ...kinds: string[]) =>
	Object.entries(s.homeassistant_entities[0])
		.filter(([id]) => !kinds.length || kinds.includes(id.split(".")[0]))
		.map(([value, e]) => ({ value, label: (e as Item).name }));
const day = (from: number) => new Date(Date.now() + from * 86400_000).toISOString();

const wanted = (mode: unknown, was: boolean) => (mode === "on" ? true : mode === "off" ? false : !was);
const swap = (list: Item[], id: unknown, change: (x: Item) => Item) => list.map((x) => (x.id === id ? change(x) : x));
let added = 0;

function reminders(items: Item[]) {
	const open = items.filter((x) => !x.done);
	const due = open.filter((x) => x.overdue);
	return { reminders: { items, count: open.length, next: open[0] ?? {}, due_count: due.length } };
}
function noted(s: State, list: unknown, change: (x: Item) => Item) {
	const key = String(list || "")
		.toLowerCase()
		.replace(/\W+/g, "_");
	const id = key in s.notes.lists ? key : Object.keys(s.notes.lists)[0];
	const next = change(s.notes.lists[id]);
	return { notes: { lists: { [id]: { ...next, left: next.items.filter((x: Item) => !x.done).length } } } };
}
const finish = (s: State, id: unknown, done: boolean) => ({
	todoist: { done_today: s.todoist.done_today + (done ? 1 : -1) },
	todoist_views: Object.fromEntries(Object.entries(s.todoist_views).map(([key, view]) => [key, { rows: swap((view as Item).rows, id, (x) => ({ ...x, done })) }])),
});
const playing = (command: string, was: boolean) =>
	command === "play_pause" || command === "toggle" ? !was : command === "play" ? true : command === "pause" || command === "stop" ? false : was;
const played = (x: Item, now: number, on: boolean) => ({ pos: x.playing ? Math.min(x.dur, x.pos + now - x.at) : x.pos, at: now, playing: on });

/** What a press changes, by action. An action that is not here falls back to what its switch or its slider shows. */
export const ACTS: Record<string, (s: State, a: Item, now: number) => State> = {
	"wallpaperengine.set": (s, a) => showWall(s, a.wallpaper),
	"wallpaperengine.random": (s) => showWall(s, WALLPAPERS.filter(([id]) => id !== s.wallpaperengine.wallpaper)[Math.floor(Math.random() * (WALLPAPERS.length - 1))][0]),
	"wallpaperengine.next": (s) => showWall(s, WALLPAPERS[(WALLPAPERS.findIndex(([id]) => id === s.wallpaperengine.wallpaper) + 1) % WALLPAPERS.length][0]),
	"remotes.key": (s, a) => {
		const d = s.remotes.devices.default;
		if (a.key === "mute") return remote({ muted: !d.muted });
		if (a.key === "volume_up" || a.key === "volume_down")
			return remote({ volume: Math.min(1, Math.max(0, Math.round(d.volume * 100 + (a.key === "volume_up" ? 1 : -1)) / 100)), muted: false });
		if (a.key === "power") return remote({ power: !d.power });
		return a.key === "play_pause" ? remote({ playing: !d.playing }) : {};
	},
	"remotes.mute": (s) => remote({ muted: !s.remotes.devices.default.muted }),
	"remotes.power": (s, a) => remote({ power: wanted(a.mode, s.remotes.devices.default.power) }),
	"remotes.open_app": (s, a) => remote({ app: a.app, source: null, on: { ...off(s.remotes.devices.default.on), [a.app]: true } }),
	"remotes.source": (s, a) => remote({ source: a.source, app: null, on: { ...off(s.remotes.devices.default.on), [a.source]: true } }),
	"remotes.text": () => ({}),
	"midi.hold": (_, a) => ({ midi: { devices: Object.fromEntries(["default", "synth"].map((id) => [id, { notes: { [a.channel]: { [a.note]: a.down ? 1 : null } } }])) } }),
	"midi.bend": () => ({}),
	"habits.tick": (s, a) => ({ habits: { list: swap(s.habits.list, a.habit, (x) => ({ ...x, done: !x.done, streak: x.streak + (x.done ? -1 : 1) })) } }),
	"notes.toggle": (s, a) => noted(s, a.list, (x) => ({ ...x, items: swap(x.items, a.item, (i) => ({ ...i, done: !i.done })) })),
	"notes.add": (s, a) => noted(s, a.list, (x) => ({ ...x, items: [...x.items, { id: `new${++added}`, text: a.text, done: false }] })),
	"notes.clear_done": (s, a) => noted(s, a.list, (x) => ({ ...x, items: x.items.filter((i: Item) => !i.done) })),
	"notes.set_note": (s, a) => noted(s, a.list, (x) => ({ ...x, note: a.text })),
	"reminders.add": (s, a, now) => {
		const when = a.at ? new Date(String(a.at).replace(" ", "T")).getTime() / 1000 : now + (Number(a.minutes) || 10) * 60;
		const item = {
			id: `new${++added}`,
			text: a.text || "Reminder",
			when,
			offset: s.reminders.offset,
			snoozed: false,
			repeat: a.repeat ?? "none",
			done: false,
			overdue: false,
			from_list: false,
		};
		return reminders([...s.reminders.items, item].sort((x, y) => x.when - y.when));
	},
	"reminders.done": (s, a) => reminders(swap(s.reminders.items, a.id, (x) => ({ ...x, done: !x.done }))),
	"reminders.done_next": (s) => reminders(swap(s.reminders.items, s.reminders.next.id, (x) => ({ ...x, done: true }))),
	"reminders.snooze": (s, a, now) => reminders(swap(s.reminders.items, a.id, (x) => ({ ...x, when: now + (a.minutes || 10) * 60, snoozed: true, overdue: false }))),
	"reminders.snooze_next": (s, a, now) =>
		reminders(swap(s.reminders.items, s.reminders.next.id, (x) => ({ ...x, when: now + (a.minutes || 10) * 60, snoozed: true, overdue: false }))),
	"reminders.clear_done": (s) => reminders(s.reminders.items.filter((x: Item) => !x.done)),
	"todoist.complete": (s, a) => finish(s, a.id, true),
	"todoist.undo": (s, a) => finish(s, a.id, false),
	"homeassistant.todo_check": (s, a) => ({
		homeassistant_todo: { [a.entity]: s.homeassistant_todo[a.entity].map((x: Item) => (x.uid === a.uid ? { ...x, done: a.done ?? !x.done } : x)) },
	}),
	"homeassistant.todo_add": (s, a) => ({ homeassistant_todo: { [a.entity]: [...s.homeassistant_todo[a.entity], { uid: `new${++added}`, summary: a.item, done: false }] } }),
	"radio.play": (s, a) => {
		const station = s.radio.favorites.find((x: Item) => x.id === a.station) ?? s.radio.station;
		return { radio: { playing: true, station, title: station.name, on: { ...off(s.radio.on), [station.id]: true } } };
	},
	"radio.stop": (s) => ({ radio: { playing: false, on: off(s.radio.on) } }),
	"docker.power": (s, a) => ({
		docker: {
			containers: s.docker.containers.map((x: Item) => (x.name === a.container || x.id === a.container ? { ...x, state: a.what === "stop" ? "exited" : "running" } : x)),
		},
	}),
	"proxmox.power": (s, a) => ({
		proxmox: { guests: swap(s.proxmox.guests, String(a.guest).split("/").at(-1), (x) => ({ ...x, status: /stop|shutdown/.test(a.what) ? "stopped" : "running" })) },
	}),
	"plex.command": (s, a, now) => {
		const id = a.player in s.plex_players ? a.player : Object.keys(s.plex_players)[0];
		return { plex_players: { [id]: played(s.plex_players[id], now, playing(a.command, s.plex_players[id].playing)) } };
	},
	"plex.seek": (s, a, now) => ({ plex_players: { [a.player in s.plex_players ? a.player : Object.keys(s.plex_players)[0]]: { pos: a.pos, at: now } } }),
	"kodi.command": (s, a, now) => ({ kodi: played(s.kodi, now, playing(a.command, s.kodi.playing)) }),
	"kodi.seek": (_, a, now) => ({ kodi: { pos: a.pos, at: now } }),
	"sonos.command": (s, a, now) => {
		const group = s.sonos_rooms[a.room]?.group ?? Object.keys(s.sonos_groups)[0];
		const on = playing(a.command, s.sonos_groups[group].playing);
		const members = Object.entries(s.sonos_rooms).filter(([, x]) => (x as Item).group === group);
		return { sonos_groups: { [group]: played(s.sonos_groups[group], now, on) }, sonos_rooms: Object.fromEntries(members.map(([id]) => [id, { playing: on }])) };
	},
	"googlehome.media": (s, a, now) =>
		s.googlehome_casts[a.device]?.has
			? { googlehome_casts: { [a.device]: played(s.googlehome_casts[a.device], now, playing(a.command, s.googlehome_casts[a.device].playing)) } }
			: {},
	"hue.scene": () => ({ hue: { on: { "room-1": true, "light-1": true, "light-2": true }, brightness: { "room-1": 0.4, "light-1": 0.4, "light-2": 0.6 } } }),
	"hue.color": (s, a) => lampOn(s, "hue", a.light),
	"hue.white": (s, a) => lampOn(s, "hue", a.light),
	"elgato.color": (s, a) => lampOn(s, "elgato", a.light),
	"elgato.temperature": (s, a) => ({ elgato: { ...lampOn(s, "elgato", a.light).elgato, temperature: { [a.light]: a.kelvin } } }),
	"lights.light": (s, a) => {
		const on = a.mode === "on" || (a.mode !== "off" && !s.lights.on[a.light]);
		return { lights: { on: Object.fromEntries(lampsOf(s, a.light).map((id) => [id, on])) } };
	},
	"lights.set_brightness": (s, a) => ({
		lights: {
			brightness: Object.fromEntries(lampsOf(s, a.light).map((id) => [id, a.percent / 100])),
			on: Object.fromEntries(lampsOf(s, a.light).map((id) => [id, a.percent > 0])),
		},
	}),
	"lights.color": (s, a) => ({
		lights: { on: Object.fromEntries(lampsOf(s, a.light).map((id) => [id, true])), looks: Object.fromEntries(lampsOf(s, a.light).map((id) => [id, [a.color]])) },
	}),
	"lights.white": (s, a) => ({
		lights: { on: Object.fromEntries(lampsOf(s, a.light).map((id) => [id, true])), looks: Object.fromEntries(lampsOf(s, a.light).map((id) => [id, ["#ffd9a8"]])) },
	}),
	"lights.openrgb_profile": (_, a) => ({ lights: { profile: a.profile } }),
	"todoist.complete_next": (s) => {
		const next = s.todoist_views.today.rows.find((x: Item) => !x.done);
		return next ? finish(s, next.id, true) : {};
	},
	"todoist.add": (s, a) => {
		const key = `project:${a.project}` in s.todoist_views ? `project:${a.project}` : "today";
		const view = s.todoist_views[key];
		return {
			todoist_views: {
				[key]: {
					n: view.n + 1,
					rows: [
						...view.rows,
						{ id: `new${++added}`, text: a.text, p: Number(a.priority) || 4, done: false, ...(key === "today" && { group: "today", day: s.todoist.day }) },
					],
				},
			},
		};
	},
	"spotify.device": (_, a) => {
		const at = Math.max(
			0,
			SPEAKERS.findIndex((name, i) => a.device === `d${i}` || a.device === name)
		);
		return { spotify: { device: SPEAKERS[at], device_id: `d${at}` } };
	},
	...Object.fromEntries(
		MUSIC_APPS.map((app) => [
			`${app}.repeat`,
			(s: State, a: Item) => ({ [app]: { repeat: a.state && a.state !== "next" ? a.state : { off: "all", all: "one", one: "off" }[s[app].repeat as string] } }),
		])
	),
	"sonos.join": (s, a) => {
		const to = s.sonos_rooms[a.to]?.group ?? s.sonos_rooms.living.group;
		const rooms = a.room in s.sonos_rooms ? [a.room] : Object.keys(s.sonos_rooms);
		return {
			sonos_rooms: Object.fromEntries(rooms.map((id) => [id, { group: to, playing: s.sonos_groups[to].playing, coordinator: id === to }])),
			sonos_groups: { [to]: { members: [...new Set([...s.sonos_groups[to].members, ...rooms])] } },
		};
	},
	"streamlabs.scene": (s, a) => ({ streamlabs: { previous: s.streamlabs.scene, scene: a.scene, current: { ...off(s.streamlabs.current), [a.scene]: true } } }),
};
const SPEAKERS = ["Studio desktop", "Kitchen speaker", "Phone", "Living room TV"];
const lampsOf = (s: State, light: unknown) => (!light || light === "all" ? Object.keys(s.lights.on) : [String(light)]);
const lampOn = (s: State, app: string, light: string) => ({ [app]: { on: { [light]: true }, brightness: { [light]: s[app].brightness[light] || 0.7 } } });
const off = (on: Item) => Object.fromEntries(Object.keys(on ?? {}).map((k) => [k, null]));
const remote = (patch: Item) => ({ remotes: { devices: { default: patch, tv: patch } } });
const showWall = (s: State, asked: unknown) => {
	const [id, title] = WALLPAPERS.find(([value, label]) => value === asked || label === asked) ?? WALLPAPERS[0];
	const next = wall(id, title);
	return { wallpaperengine: { ...next, on: { ...off(s.wallpaperengine.on), ...next.on } } };
};
