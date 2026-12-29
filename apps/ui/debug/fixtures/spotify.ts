import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const word = "Supercalifragilisticexpialidocious".repeat(2);
	const art = (i: number) => `/p/spotify/art?i=${i}`;
	const card = (i: number, type: string, long: boolean) => ({
		uri: `spotify:${type}:id${type}${i}`,
		type,
		name: long ? `${type} number ${i} with a very long title that keeps going ${word}` : `${type[0].toUpperCase()}${type.slice(1)} ${i + 1}`,
		art: art(i),
		sub: long ? `An Artist With A Very Long Name Featuring Many Other Guests ${word}` : "Velvet Orchard",
		dur: 180 + i * 7,
		album: `spotify:album:idalbum${i}`,
		artist: `spotify:artist:idartist${i}`,
		local: false,
		explicit: i % 4 === 0,
		count: 20 + i,
		owner: "me",
		collaborative: false,
	});
	const cards = (n: number, type: string, long: boolean) => Array.from({ length: n }, (_, i) => card(i, type, long));
	const page = (n: number, type: string, long: boolean) => ({ items: cards(n, type, long), next: null });
	const member = (i: number, long: boolean) => ({
		id: `u${i}`,
		name: long ? `Member ${i} ${word}` : ["You", "Maya", "Jonas", "Priya", "Tomas"][i % 5],
		art: art(i),
		me: i === 0,
	});
	const jam = (n: number, long: boolean) => ({
		active: true,
		link: "https://spotify.link/example-jam",
		owner: true,
		queue_only: true,
		volume_control: false,
		members: Array.from({ length: n }, (_, i) => member(i, long)),
	});
	const taste = (n: number, long: boolean) => ({
		identity: long
			? `You are a **${word}** listener who keeps **replaying** the same late night playlists over and over until the sun comes up`
			: "You are a **night owl** who loves **dreamy indie** and slow synths.",
		artists: cards(n, "artist", long),
	});
	const routes = (long: boolean, n: number) => ({
		"/p/spotify/jam": jam(long ? 12 : 3, long),
		"/p/spotify/taste": taste(long ? 20 : 6, long),
		"/p/spotify/connect": Array.from({ length: n }, (_, i) => ({
			id: `dev${i}`,
			name: long ? `Living room speaker group ${word} ${i}` : ["Studio desktop", "Kitchen Nest Hub", "Phone", "Living room TV"][i % 4],
			type: ["computer", "speaker", "smartphone", "tv"][i % 4],
			active: i === 0,
			volume: 20 + ((i * 17) % 80),
			volume_ok: i % 4 !== 3,
			restricted: false,
		})),
		"/p/spotify/browse": page(n * 3, "playlist", long),
		"/p/spotify/queue": { current: card(0, "track", long), items: cards(long ? 30 : 8, "track", long) },
		"/p/spotify/item": {
			head: { ...card(0, "album", long), editable: true, description: "A fictional collection.", followers: 12345, genres: ["indie", "dream pop"] },
			items: cards(long ? 40 : 10, "track", long),
			next: null,
			saved: true,
			total: long ? 40 : 10,
		},
		"/p/spotify/search": {
			best: card(0, "artist", long),
			groups: {
				track: cards(5, "track", long),
				artist: cards(4, "artist", long),
				album: cards(4, "album", long),
				playlist: cards(4, "playlist", long),
				show: [],
				episode: [],
			},
			next: null,
		},
		"/p/spotify/contains": {},
		"/p/spotify/about": {
			track: {
				uri: "spotify:track:idtrack0",
				name: long ? `Paper Lanterns ${word}` : "Paper Lanterns",
				art: art(0),
				explicit: true,
				lossless: true,
				year: 2024,
				bpm: 118,
				key: 5,
				mode: "minor",
				camelot: "4A",
				plays: 1234567,
			},
			artist: {
				uri: "spotify:artist:idartist0",
				name: long ? `Velvet Orchard ${word}` : "Velvet Orchard",
				art: art(1),
				verified: true,
				listeners: 2345678,
				genres: ["indie", "dream pop"],
				bio: long ? `${"A fictional band with a very long biography. ".repeat(15)}` : "A fictional band from nowhere in particular.",
			},
		},
		"/p/spotify/playlists": cards(8, "playlist", false).map((p) => ({ value: p.uri, label: p.name, icon: "list" })),
		"/p/spotify/devices": [{ value: "dev0", label: "Studio desktop" }],
		"/p/spotify/seen": {},
	});
	const base = (long: boolean) => ({
		connected: true,
		problem: null,
		stale: false,
		playing: true,
		track: long ? `Paper Lanterns ${word} ${word}` : "Paper Lanterns",
		artist: long ? `Velvet Orchard feat. ${word}, ${word}` : "Velvet Orchard",
		album: long ? `Slow Bloom ${word}` : "Slow Bloom",
		art: art(0),
		pos: 74,
		at: T - 3,
		dur: long ? 3725 : 203,
		liked: true,
		shuffle: true,
		smart: false,
		repeat: "off",
		device: long ? `Studio desktop ${word}` : "Studio desktop",
		volume: 0.64,
		premium: true,
		uri: "spotify:track:idtrack0",
		kind: "track",
		album_uri: "spotify:album:idalbum0",
		artist_uri: "spotify:artist:idartist0",
		saved: true,
		following: false,
		context: { uri: "spotify:playlist:idplaylist0", type: "playlist", name: long ? `Night Drive ${word}` : "Night Drive" },
		device_id: "dev0",
		device_type: "computer",
		can: { prev: true, next: true, seek: true, shuffle: true, repeat: true },
		rev: 1,
	});
	return {
		state: { spotify: base(false) },
		long: { spotify: base(true) },
		empty: {
			spotify: {
				connected: false,
				problem: "signed_out",
				playing: null,
				track: null,
				artist: null,
				album: null,
				art: null,
				pos: null,
				at: null,
				dur: null,
				uri: null,
				rev: 0,
				reconnect: false,
				stale: false,
			},
		},
		routes: routes(false, 4),
		widgets: {
			"spotify.library": { view: "playlists" },
			"spotify.search": {},
			"spotify.queue": {},
			"spotify.devices": {},
			"spotify.jam": { code: true },
			"spotify.taste": {},
			"spotify.about": {},
		},
	};
};
export default make;
