import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const names = [
		"Portal 2",
		"Hades",
		"Stardew Valley",
		"Celeste",
		"Hollow Knight",
		"Factorio",
		"Terraria",
		"Dave the Diver",
		"Vampire Survivors",
		"Slay the Spire",
		"Outer Wilds",
		"Disco Elysium",
	];
	const states = ["ready", "ready", "update", "ready", "updating", "ready", "paused", "ready"];
	const games = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => {
			const state = states[i % states.length];
			return {
				id: String(1000 + i),
				name: long
					? `${names[i % names.length]}: The Definitive Extended Anniversary Collector's Edition ${"Supercalifragilistic".repeat(2)} ${i}`
					: names[i % names.length],
				last: i % 5 === 4 ? 0 : T - 3600 * (i + 1) * 7,
				size: Math.round((3 + i * 4.7) * 10) / 10,
				state,
				progress: state === "updating" ? 0.42 : state === "paused" ? 0.8 : state === "update" ? 0 : null,
				minutes: i * 137 + 25,
				source: ["steam", "steam", "shortcut", "epic", "steam", "gog", "xbox", "custom"][i % 8],
			};
		});
	const build = (g: ReturnType<typeof games>) => ({
		games: { games: g.length, running: g[0].name, running_id: g[0].id, playing: true, last_game: g[0].name },
		games_library: g,
		games_libraries: [],
	});
	return {
		state: build(games(12, false)),
		long: build(games(40, true)),
		empty: { games: { games: 0, running: "", running_id: "", playing: false, last_game: "" }, games_library: [], games_libraries: [] },
		routes: {
			"/p/games/games": games(12, false).map((g) => ({ value: g.id, label: g.name, icon: "gamepad" })),
			"/p/games/details": {
				genres: ["Puzzle", "Co-op", "Adventure"],
				stars: 4,
				note: "Stuck in chamber 14. Try the blue gel on the ceiling first.",
				released: "18 Apr, 2011",
				developer: "Northwind Studio",
				score: 95,
				text: "A fictional puzzle adventure about portals, test chambers and a very patient robot.",
				shots: [],
				achievements: {
					done: 7,
					total: 51,
					list: Array.from({ length: 12 }, (_, i) => ({
						name: `Achievement ${i + 1}`,
						text: "Finish a chamber without using the red button.",
						image: null,
						done: i < 7,
					})),
				},
			},
		},
		widgets: { "games.library": { names: true } },
	};
};
export default make;
