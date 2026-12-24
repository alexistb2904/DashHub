import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const day = (n: number) => new Date((T + n * 86400) * 1000).toISOString().slice(0, 10);
	const show = (id: number, title: string, season: number, first: number, o: Record<string, unknown> = {}) => ({
		id: `sonarr:${id}`,
		app: "sonarr",
		title,
		season,
		first,
		last: first,
		count: 1,
		poster: id,
		...o,
	});
	const film = (id: number, title: string, o: Record<string, unknown> = {}) => ({ id: `radarr:${id}`, app: "radarr", title, year: 2026, count: 1, poster: id, ...o });
	const upcoming = [
		show(12, "Paper Moons", 1, 1, { last: 8, count: 8, day: day(0), time: 540, have: true }),
		show(11, "The Quiet Harbor", 2, 5, { name: "The Long Way Home", day: day(0), time: 1260, have: false }),
		film(21, "Northern Lights", { day: day(1), release: "digital", have: false }),
		show(13, "Salt and Iron", 4, 9, { name: "Low Tide", day: day(2), time: 1290, have: false }),
		show(14, "Cedar Falls", 3, 2, { name: "Smoke", day: day(4), time: 1320, have: false }),
		film(22, "Midnight Express Lane", { day: day(5), release: "cinema", have: false }),
		show(11, "The Quiet Harbor", 2, 6, { id: "sonarr:15", name: "Undertow", day: day(7), time: 1260, have: false }),
		film(23, "Tiny Planet", { day: day(12), release: "disc", have: false }),
	];
	const recent = [
		show(31, "Paper Moons", 1, 1, { last: 8, count: 8, day: day(0), time: 612, poster: 12 }),
		film(32, "Blue Hour", { day: day(0), time: 85, poster: 24 }),
		show(33, "Winter Garden", 1, 6, { name: "First Snow", day: day(-1), time: 1330 }),
		film(34, "Ocean Floor", { day: day(-2), time: 700 }),
		show(35, "Last Train", 5, 10, { name: "Terminus", day: day(-3), time: 900 }),
		film(36, "Harbor Lights", { day: day(-6), time: 1100 }),
	];
	const queue = [
		show(41, "Salt and Iron", 4, 8, { name: "High Water", state: "stuck", progress: 1, why: "No files found are eligible for import", poster: 13 }),
		film(42, "Blue Hour", { state: "downloading", progress: 0.64, left: 12, poster: 24 }),
		show(43, "Cedar Falls", 3, 1, { last: 10, count: 10, state: "downloading", progress: 0.18, left: 145, poster: 14 }),
		show(44, "Winter Garden", 1, 7, { name: "Thaw", state: "waiting", progress: 0, poster: 33 }),
	];
	const missing = [
		show(51, "The Quiet Harbor", 2, 4, { name: "Landfall", day: day(-3), out: true, poster: 11 }),
		film(52, "Harbor Lights", { day: day(-20), out: true, poster: 36 }),
		show(53, "Last Train", 5, 9, { name: "Points Failure", day: day(-40), out: true, poster: 35 }),
		film(54, "Tiny Planet", { day: day(12), out: false, poster: 23 }),
	];
	const head = (o: Record<string, unknown> = {}) => ({
		connected: true,
		today: day(0),
		queue: 4,
		stuck: 1,
		missing: 27,
		warnings: 1,
		out_today: 9,
		next: "Paper Moons S1 E1-8",
		last: "Paper Moons S1 E1-8",
		apps: { sonarr: { ok: true, queue: 3, missing: 21 }, radarr: { ok: true, queue: 1, missing: 6 } },
		...o,
	});
	const long = "Pneumonoultramicroscopicsilicovolcanoconiosis and the extremely long title of a series that never ends";
	const many = (n: number, o: (i: number) => Record<string, unknown>) =>
		Array.from({ length: n }, (_, i) =>
			show(100 + i, i % 3 ? `Sample Title ${i}` : long, 12, 100, { last: 145, count: 46, name: "An episode name that is quite long as well", ...o(i) })
		);
	const states = ["stuck", "stuck", "downloading", "importing", "paused", "waiting"];
	return {
		state: {
			arr: head(),
			arr_upcoming: upcoming,
			arr_recent: recent,
			arr_queue: queue,
			arr_missing: missing,
			arr_health: [{ app: "sonarr", level: "warning", text: "Indexers unavailable due to failures for more than 6 hours: Sample Indexer" }],
		},
		long: {
			arr: head({
				queue: 1240,
				stuck: 2,
				missing: 18432,
				warnings: 8,
				apps: { sonarr: { ok: true, queue: 1200, missing: 18000 }, radarr: { ok: false, queue: 40, missing: 432 } },
			}),
			arr_upcoming: many(60, (i) => ({ day: day(Math.floor(i / 6)), time: 1290, have: i % 2 === 0 })),
			arr_recent: many(20, (i) => ({ day: day(-i * 30), time: 1290 })),
			arr_queue: many(20, (i) => ({ state: states[i % 6], progress: 0.5, left: 7205, why: i % 6 < 2 ? `${long}. ${long}` : "" })),
			arr_missing: many(30, (i) => ({ day: day(-i * 200), out: i < 25 })),
			arr_health: Array.from({ length: 8 }, () => ({ app: "sonarr", level: "error", text: `${long}. ${long}` })),
		},
		empty: {
			arr: head({ queue: 0, stuck: 0, missing: 0, warnings: 0, apps: { sonarr: { ok: true, queue: 0, missing: 0 } } }),
			arr_upcoming: [],
			arr_recent: [],
			arr_queue: [],
			arr_missing: [],
			arr_health: [],
		},
		routes: {
			"/p/arr/found": [{ value: "http://localhost:8989", label: "http://localhost:8989", icon: "sonarr" }],
			"/p/arr/wanted": missing.map((m) => ({ value: m.id, label: m.title })),
			"/p/arr/about": {
				overview: "A short sample synopsis, with enough text to fill a couple of lines in the detail sheet of the title.",
				facts: [2026, "Sample Network", "Drama"],
			},
		},
	};
};
export default make;
