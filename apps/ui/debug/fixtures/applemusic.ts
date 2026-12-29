import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const songs = (n: number, more = "") => ({
		items: Array.from({ length: n }, (_, i) => ({ uri: `track:${i}`, type: "track", name: `Song ${i + 1}${more}`, sub: `Velvet Orchard${more}`, art: null, dur: 200 + i })),
		next: null,
	});
	const base = (more: string, n: number) => ({
		connected: true,
		problem: null,
		playing: false,
		track: `Paper Lanterns${more}`,
		artist: `Velvet Orchard${more}`,
		album: "Slow Bloom",
		art: null,
		pos: 74,
		at: T - 3,
		dur: 203,
		uri: "track:1",
		liked: null,
		shuffle: false,
		repeat: "off",
		volume: null,
		can: ["repeat", "seek", "shuffle"],
		rev: 1,
		examples: { tracks: songs(n, more) },
	});
	return {
		state: { applemusic: base("", 6) },
		long: { applemusic: base(" with a very long name that keeps going and going".repeat(3), 40) },
		empty: { applemusic: { connected: false, problem: "closed", playing: null, track: null, can: [], rev: 0 } },
		widgets: { "applemusic.library": { view: "tracks", layout: "list" }, "applemusic.search": {} },
	};
};
export default make;
