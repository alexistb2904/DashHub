import type { MakeFixture } from "../fixture";
const track = (T: number, id: string, title: string, artist: string, playing: boolean, pos: number, dur: number) => ({
	has: true,
	title,
	artist,
	music: true,
	playing,
	pos,
	dur,
	at: T,
	key: id,
	art: true,
	control: true,
	can: { prev: true, next: true, seek: true },
});
const make: MakeFixture = (T) => ({
	state: {
		plex: { connected: true, problem: "", playing: true, count: 2, title: "Midnight Orchard" },
		plex_players: {
			"living-room": track(T, "1001", "Midnight Orchard", "The Paper Lanterns", true, 74, 215),
			bedroom: {
				has: true,
				title: "The Long Harbor",
				artist: "S01 · E04 · Low Tide",
				music: false,
				playing: false,
				pos: 1260,
				dur: 2640,
				at: T,
				key: "2002",
				art: true,
				control: true,
				can: { prev: true, next: true, seek: true },
			},
		},
	},
	long: {
		plex: { connected: true, problem: "", playing: true, count: 1, title: "x" },
		plex_players: {
			"living-room": track(
				T,
				"1001",
				"An extremely long track title that keeps going well past any reasonable width Supercalifragilisticexpialidocious",
				"An artist with a very long name and Featuring Another Long Named Artist and Yet Another",
				true,
				3599,
				99999
			),
		},
	},
	empty: {
		plex: { connected: false, problem: "auth", playing: false, count: 0, title: "" },
		plex_players: {},
	},
	routes: {
		"/p/plex/players": [
			{ value: "", label: "Whatever plays" },
			{ value: "living-room", label: "Living room TV", icon: "tv" },
		],
		"/p/media/lyrics": { lines: [], synced: false },
	},
	widgets: { "plex.player": { player: "living-room" } },
});
export default make;
