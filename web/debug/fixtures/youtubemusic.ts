import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const word = "Supercalifragilisticexpialidocious".repeat(2);
	const card = (i: number, type: string, long: boolean) => ({
		uri: `${type}:${i}`,
		...(type === "track" && { spot: i }),
		type,
		name: long ? `${type} number ${i} with a very long title that keeps going ${word}` : `${type[0].toUpperCase()}${type.slice(1)} ${i + 1}`,
		sub: long ? `An Artist With A Very Long Name Featuring Many Other Guests ${word}` : "Velvet Orchard",
		art: `/p/spotify/art?i=${i}`,
		dur: 180 + i * 7,
	});
	const cards = (n: number, type: string, long: boolean) => Array.from({ length: n }, (_, i) => card(i, type, long));
	const lists = (n: number, long: boolean) => ({
		playlists: { items: cards(n, "playlist", long), next: null },
		queue: { items: cards(n, "track", long), next: null },
		search: { groups: { track: cards(5, "track", long), artist: cards(3, "artist", long), album: cards(4, "album", long), playlist: cards(4, "playlist", long) } },
	});
	const base = (long: boolean) => ({
		connected: true,
		problem: null,
		playing: true,
		track: long ? `Paper Lanterns ${word} ${word}` : "Paper Lanterns",
		artist: long ? `Velvet Orchard feat. ${word}, ${word}` : "Velvet Orchard",
		album: "Slow Bloom",
		art: "/p/spotify/art?i=0",
		pos: 74,
		at: T - 3,
		dur: 203,
		uri: "track:0",
		liked: true,
		disliked: false,
		views: 1_240_000_000,
		published: "2013-05-17T00:00:00-07:00",
		shuffle: true,
		repeat: "one",
		volume: 0.6,
		can: ["dislike", "like", "queue", "repeat", "seek", "shuffle", "volume"],
		rev: 1,
		examples: lists(long ? 24 : 7, long),
	});
	const off = (problem: string) => ({ connected: false, problem, playing: null, track: null, can: [], rev: 0 });
	return {
		state: { youtubemusic: base(false) },
		long: { youtubemusic: base(true) },
		empty: { youtubemusic: off("yt_pair") },
		widgets: { "youtubemusic.library": { view: "playlists" }, "youtubemusic.search": {}, "youtubemusic.queue": {}, "youtubemusic.about": {} },
	};
};
export default make;
