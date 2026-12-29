// The sounds that play here rather than in the page that made them: they go on when a change of profile or of code unloads it.
export type PageSound = { name: string; loop: boolean; volume: number; delay: number };
type Output = { stop(fade: number): void; volume(level: number): void };
type Playing = { name: string; at: number; until: number | null; output?: Output; level: number; start?: number; end?: number };

const MAX_SAMPLES = 1_000_000;
const playing = new Map<string, Playing>();
const outputs = new Set<Output>();
let context: AudioContext | undefined;

const wake = () => {
	context ??= new AudioContext();
	void context.resume();
	return context;
};

function onScreen(buffer: AudioBuffer, loop: boolean, level: number, ended?: () => void): Output {
	const ctx = wake();
	const source = ctx.createBufferSource();
	const gain = ctx.createGain();
	source.buffer = buffer;
	source.loop = loop;
	gain.gain.value = level;
	source.connect(gain).connect(ctx.destination);
	const output: Output = {
		stop(fade) {
			gain.gain.setTargetAtTime(0, ctx.currentTime, Math.max(0.1, fade) / 4);
			source.stop(ctx.currentTime + Math.max(0.1, fade) * 1.5);
		},
		volume: (to) => gain.gain.setTargetAtTime(to, ctx.currentTime, 0.05),
	};
	source.onended = () => {
		outputs.delete(output);
		if (!outputs.size) void ctx.suspend();
		ended?.();
	};
	outputs.add(output);
	source.start();
	return output;
}

function onSpeaker(id: string, samples: Float32Array, rate: number, loop: boolean, level: number, refused: () => void): Output {
	const url = `/api/sound/${encodeURIComponent(id)}`;
	const pcm = Int16Array.from(samples, (s) => Math.max(-1, Math.min(1, s)) * 32767);
	const post = (volume: number) =>
		fetch(`${url}?rate=${rate}&volume=${volume}${loop ? "&loop=1" : ""}`, { method: "POST", body: pcm }).then((res) => !res.ok && refused(), refused);
	let later = 0;
	void post(level);
	return {
		stop() {
			clearTimeout(later);
			void fetch(url, { method: "POST" }).catch(() => {});
		},
		// A speaker takes a new volume by starting again, so a dial being turned only sends where it stops.
		volume(to) {
			clearTimeout(later);
			later = window.setTimeout(post, 400, to);
		},
	};
}

export function playPage(id: string, samples: Float32Array<ArrayBuffer>, rate: number, { name, loop, volume, delay }: PageSound, now: number, elsewhere: boolean) {
	stopPage(id);
	const cut = samples.subarray(0, MAX_SAMPLES);
	const buffer = wake().createBuffer(1, cut.length, rate);
	buffer.copyToChannel(cut, 0);
	const sound: Playing = { name, at: now + delay * 1000, until: null, level: volume };
	const ended = () => playing.get(id) === sound && playing.delete(id);
	const here = () => (sound.output = onScreen(buffer, loop, sound.level, ended));
	playing.set(id, sound);
	sound.start = window.setTimeout(() => {
		if (!elsewhere) return here();
		sound.output = onSpeaker(id, cut, rate, loop, sound.level, () => playing.get(id) === sound && here());
		if (!loop) sound.end = window.setTimeout(ended, buffer.duration * 1000);
	}, delay * 1000);
}

/** `delay` in seconds: Infinity takes back a stop that was asked for later. */
export function stopPage(id: string, delay = 0, fade = 0, now = 0) {
	const sound = playing.get(id);
	if (!sound) return;
	clearTimeout(sound.end);
	sound.until = null;
	if (delay > 0) {
		if (delay > 86400) return;
		sound.until = now + delay * 1000;
		sound.end = window.setTimeout(stopPage, delay * 1000, id, 0, fade);
		return;
	}
	clearTimeout(sound.start);
	playing.delete(id);
	sound.output?.stop(fade);
}

export function pageVolume(id: string, level: number) {
	const sound = playing.get(id);
	if (!sound || sound.level === level) return;
	sound.level = level;
	sound.output?.volume(level);
}

export function pagePlaying(id: string) {
	const sound = playing.get(id);
	return sound ? { name: sound.name, at: sound.at, until: sound.until } : null;
}

export function keepPages(ids: Set<string>) {
	for (const id of [...playing.keys()]) if (!ids.has(id)) stopPage(id);
}

export async function loopFrom(url: string, volume: number): Promise<Output> {
	const bytes = await (await fetch(url)).arrayBuffer();
	return onScreen(await wake().decodeAudioData(bytes), true, volume);
}
