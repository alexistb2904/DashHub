import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => ({
	state: {
		kodi: {
			connected: true,
			problem: "",
			has: true,
			title: "The Long Way Home",
			artist: "Sample Series S02E05",
			music: false,
			playing: true,
			pos: 754,
			dur: 2640,
			at: T,
			art: true,
			key: "episode-105",
		},
	},
	long: {
		kodi: {
			connected: true,
			problem: "",
			has: true,
			title: "An extremely long title that goes well past sixty characters in total and keeps going",
			artist: "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_artist_name_that_never_stops",
			music: true,
			playing: false,
			pos: 99999,
			dur: 360000,
			at: T,
			art: true,
			key: "song-999",
		},
	},
	empty: { kodi: { connected: false, problem: "off", has: false } },
	routes: {},
	widgets: { "kodi.player": {} },
});
export default make;
