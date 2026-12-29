import { t } from "./i18n.ts";

/** What the PC on the landing page shows. The live deck in the iframe sends its state, this keeps the part the PC reacts to. */
export const START = {
	title: "Shape of You",
	artist: "Ed Sheeran",
	art: "/home/covers/shape-of-you.webp",
	next: "Viva La Vida",
	playing: true,
	pos: 45,
	at: 0,
	dur: 233,
	muted: false,
	deaf: false,
	volume: 0.64,
	silent: false,
	lamp: 0.8,
	blinds: 0.7,
	heat: 21.5,
	open: false,
	agent: "",
	asked: "",
	times: 0,
};
export type Pc = typeof START;

const LAMP = "light.floor_lamp";
const BLINDS = "cover.living_blinds";
const HEAT = "climate.living";
const DOOR = "lock.front_door";

/* The channel opened in Discord makes way for the call once the visitor goes back to it. */
export const closeChannel = (pc: Pc) => (pc.asked === "open_channel" ? { asked: "" } : {});

/* The deck only sends the slices that changed, each one whole. `now` is its own clock, `at` is ours. */
export function readDeck(pc: Pc, state: Record<string, any>, now: number, at = Date.now()): Pc {
	const { media, discord, windows, homeassistant_entities: devices, pc: ask } = state;
	return {
		...pc,
		...(media && {
			title: media.title,
			artist: media.artist,
			art: media.art,
			next: media.up_next,
			playing: media.playing,
			dur: media.dur,
			pos: media.playing ? media.pos + now - media.at : media.pos,
			at,
		}),
		...(discord && { muted: discord.mute, deaf: discord.deaf, ...((discord.mute !== pc.muted || discord.deaf !== pc.deaf) && closeChannel(pc)) }),
		...(windows && { volume: windows.volume, silent: windows.muted }),
		...(devices && {
			lamp: devices[0][LAMP].on ? devices[0][LAMP].level : 0,
			blinds: devices[0][BLINDS].level,
			heat: devices[0][HEAT].target,
			open: devices[0][DOOR].on,
		}),
		...(ask && { agent: ask.agent ?? pc.agent, asked: ask.do && ask.n !== pc.times ? ask.do : pc.asked, times: ask.n ?? pc.times }),
	};
}

/* Where the song is, however long the PC was out of view. */
export const songAt = (pc: Pc, at = Date.now()) => (pc.playing && pc.at ? Math.min(pc.dur, pc.pos + (at - pc.at) / 1000) : pc.pos);

const percent = (v: number) => `${Math.round(v * 100)}%`;
const ASKED: Record<string, string> = {
	lock: "home.pc_locked",
	sleep: "home.pc_asleep",
	open_call: "home.pc_call_open",
	open_channel: "home.pc_channel_open",
};
const AGENT: Record<string, string> = {
	ask: "home.agent_waits",
	allow: "home.agent_allowed",
	session: "home.agent_session",
	done: "home.agent_done",
	deny: "home.agent_denied",
};
export const APPS: Record<string, string> = {
	"spotify.svg": "Spotify",
	"discord.svg": "Discord",
	"steam.svg": "Steam",
	"elden-ring.webp": "Elden Ring",
	"vs-code.svg": "VS Code",
	"youtube.svg": "YouTube",
	"figma.svg": "Figma",
	"photoshop.svg": "Photoshop",
};
/* The app the deck asked the PC to open, by its icon. */
export const opened = (pc: Pc) => (pc.asked.startsWith("app:") ? pc.asked.slice(4) : "");

/* One sentence for the change a visitor caused, or nothing when the change is only time passing. */
export function reaction(a: Pc, b: Pc): string | null {
	if (a.times !== b.times) return opened(b) ? t("home.pc_opened", APPS[opened(b)]) : t(ASKED[b.asked] ?? null);
	if (a.agent !== b.agent) return t(AGENT[b.agent] ?? null);
	if (a.title !== b.title) return t("home.pc_plays", b.title);
	if (a.playing !== b.playing) return t(b.playing ? "home.pc_resumed" : "home.pc_paused");
	if (a.deaf !== b.deaf) return t(b.deaf ? "home.deafened" : "home.undeafened");
	if (a.muted !== b.muted) return t(b.muted ? "home.mic_muted" : "home.mic_on");
	if (a.silent !== b.silent) return t(b.silent ? "home.pc_muted" : "home.pc_unmuted");
	if (a.volume !== b.volume) return t("home.pc_sound_at", percent(b.volume));
	if (a.blinds !== b.blinds) return b.blinds ? t("home.blinds_at", percent(b.blinds)) : t("home.blinds_closed");
	if (a.heat !== b.heat) return t("home.heating_at", b.heat);
	if (a.open !== b.open) return t(b.open ? "home.door_unlocked" : "home.door_locked");
	if (a.lamp !== b.lamp) return b.lamp ? t("home.lamp_at", percent(b.lamp)) : t("home.lamp_off");
	return null;
}
