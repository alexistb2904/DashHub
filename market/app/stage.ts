/** What the PC on the landing page shows. The live deck in the iframe sends its state, this keeps the part the PC reacts to. */
export const MIX = { master: "Master", game: "Game", chatRender: "Chat", media: "Media" } as const;
export type Channel = keyof typeof MIX;
export const SCENES = ["Starting soon", "Gameplay", "Just chatting", "Be right back"];

export const START = {
	title: "Neon Harbor",
	artist: "Glass Coast",
	art: "/home/cover.svg",
	next: "Midnight Greenhouse",
	playing: true,
	pos: 45,
	at: 0,
	dur: 214,
	muted: false,
	deaf: false,
	volume: 0.64,
	silent: false,
	mix: { master: 0.9, game: 0.72, chatRender: 0.8, media: 0.55 } as Record<Channel, number>,
	scene: "Gameplay",
	live: true,
	clock: "1:12:32",
	obsMuted: false,
	lamp: 0.8,
	blinds: 0.7,
	heat: 21.5,
	open: false,
	cpu: 23,
	gpu: 37,
	ram: 48,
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
	const { media, discord, windows, sonar, obs, obs_time, system, homeassistant_entities: devices, pc: ask } = state;
	const channel = (id: Channel) => (sonar.monitoring[id].muted ? 0 : sonar.monitoring[id].vol);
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
		...(sonar && { mix: { master: channel("master"), game: channel("game"), chatRender: channel("chatRender"), media: channel("media") } }),
		...(obs && { scene: obs.scene, live: obs.streaming, obsMuted: obs.mic_muted }),
		...(obs_time && { clock: obs_time.stream }),
		...(system && { cpu: system.cpu, gpu: system.gpu, ram: system.ram }),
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
	lock: "The PC is locked.",
	sleep: "The PC went to sleep.",
	screen_off: "The PC turned its screen off.",
	explorer: "The PC opened your files.",
	task_manager: "The PC opened Task Manager.",
	game: "The PC started the game.",
	open_call: "The PC opened your call in Discord.",
	open_channel: "The PC opened the channel in Discord.",
};
const AGENT: Record<string, string> = {
	ask: "Claude is waiting for your answer.",
	allow: "Allowed. Claude is running the command.",
	session: "Allowed for the rest of the session.",
	done: "The tests passed. Claude is done.",
	deny: "Denied. Claude did not run the command.",
};

/* One sentence for the change a visitor caused, or nothing when the change is only time passing. */
export function reaction(a: Pc, b: Pc): string | null {
	if (a.times !== b.times) return ASKED[b.asked] ?? null;
	if (a.agent !== b.agent) return AGENT[b.agent] ?? null;
	if (a.title !== b.title) return `The PC is playing ${b.title}.`;
	if (a.playing !== b.playing) return b.playing ? "The PC is playing again." : "The PC paused the song.";
	if (a.deaf !== b.deaf) return b.deaf ? "You're deafened in Discord." : "You can hear the voice channel again.";
	if (a.muted !== b.muted) return b.muted ? "Your mic is muted in Discord." : "Your mic is on in Discord.";
	if (a.scene !== b.scene) return `OBS switched to ${b.scene}.`;
	if (a.live !== b.live) return b.live ? "The stream is live." : "The stream ended.";
	if (a.obsMuted !== b.obsMuted) return b.obsMuted ? "OBS muted your mic." : "OBS picks up your mic again.";
	if (a.silent !== b.silent) return b.silent ? "The PC is muted." : "The PC has sound again.";
	if (a.volume !== b.volume) return `PC sound at ${percent(b.volume)}.`;
	for (const id of Object.keys(MIX) as Channel[]) if (a.mix[id] !== b.mix[id]) return `${MIX[id]} at ${percent(b.mix[id])}.`;
	if (a.blinds !== b.blinds) return b.blinds ? `Blinds at ${percent(b.blinds)}.` : "The blinds are closed.";
	if (a.heat !== b.heat) return `Heating set to ${b.heat} degrees.`;
	if (a.open !== b.open) return b.open ? "The front door is unlocked." : "The front door is locked.";
	if (a.lamp !== b.lamp) return b.lamp ? `Desk light at ${percent(b.lamp)}.` : "The desk light is off.";
	return null;
}
