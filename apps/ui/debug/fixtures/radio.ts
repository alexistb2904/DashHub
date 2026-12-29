import type { MakeFixture } from "../fixture";
const st = (id: string, name: string, country: string, codec: string, bitrate: number) => ({
	id,
	name,
	favicon: "https://example.com/logo.png",
	country,
	codec,
	bitrate,
	url: `https://stream.example.com/${id}`,
});
const make: MakeFixture = () => {
	const favorites = [
		st("a1", "Radio Paradise", "US", "AAC", 128),
		st("a2", "Jazz Harbor FM", "FR", "MP3", 192),
		st("a3", "Northern Lights Radio", "NO", "MP3", 96),
		st("a4", "Retro Wave Station", "DE", "AAC", 64),
	];
	return {
		state: { radio: { playing: true, station: favorites[0], title: "Fleetwood Mac - Dreams", output: "pc", on: { a1: true }, favorites } },
		long: {
			radio: {
				playing: true,
				station: st("z0", "An incredibly long radio station name that never seems to end Supercalifragilisticexpialidocious FM", "GB", "MP3", 320),
				title: "A very long track title - and an artist with an equally long name that overflows the line ".repeat(2),
				output: "pc",
				on: { z0: true },
				favorites: Array.from({ length: 35 }, (_, i) =>
					st(i ? `z${i}` : "z0", `Station number ${i + 1} with a long name Supercalifragilisticexpialidocious`, "GB", "MP3", 128)
				),
			},
		},
		empty: { radio: { playing: false, station: null, title: null, output: null, on: {}, favorites: [] } },
		routes: {
			"/p/radio/stations": favorites.map((s) => ({ ...s, value: s.id, label: s.name, icon: "star", favorite: true })),
			"/p/radio/outputs": [{ value: "pc", label: "This PC", icon: "monitor" }],
		},
		widgets: { "radio.stations": {} },
	};
};
export default make;
