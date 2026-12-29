import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	type Item = ReturnType<typeof item>;
	const item = (id: string, title: string, o: Record<string, unknown> = {}) => ({
		id,
		kind: "movie",
		title,
		name: null as string | null,
		season: null as number | null,
		episode: null as number | null,
		year: 2021,
		poster: id,
		tag: "t1",
		progress: null as number | null,
		minutes: 118,
		overview: "A short sample synopsis for the item, enough text to fill a couple of lines in the detail sheet.",
		...o,
	});
	const session = (id: string, it: Item, o: Record<string, unknown> = {}) => ({
		id,
		user: "Sam",
		device: "Living room TV",
		client: "Jellyfin Android TV",
		item: it,
		paused: false,
		pos: 1260,
		dur: 2700,
		at: T,
		control: true,
		progress: 0.467,
		...o,
	});
	const episode = item("ep1", "Sample Series", { kind: "episode", name: "The Long Way Home", season: 2, episode: 5, year: 2023, minutes: 45 });
	const resume = [
		item("m1", "The Quiet Harbor", { progress: 0.42 }),
		episode,
		item("m2", "Midnight Express", { progress: 0.08, minutes: 132 }),
		item("m3", "Paper Moons", { progress: 0.75 }),
		item("m4", "Northern Lights", { progress: 0.2 }),
		item("m5", "Salt and Iron", { progress: 0.61 }),
	];
	const latest = [
		item("n1", "Winter Garden", { year: 2025 }),
		item("n2", "Tiny Planet", { year: 2025 }),
		item("n3", "Ocean Floor", { year: 2024 }),
		item("n4", "Last Train", { year: 2024 }),
		item("n5", "Blue Hour", { year: 2025 }),
		item("n6", "Cedar Falls", { year: 2023 }),
	];
	const status = (sessions: unknown[], shelf: { resume: Item[]; latest: Item[] }, o: Record<string, unknown> = {}) => ({
		connected: true,
		problem: "",
		playing: sessions.some((s) => !(s as { paused: boolean }).paused),
		count: sessions.length,
		title: sessions.length ? (sessions[0] as { item: Item }).item.title : "",
		sessions,
		devices: [
			{ id: "sess-1", name: "Living room TV" },
			{ id: "sess-2", name: "Bedroom tablet" },
		],
		resume_count: shelf.resume.length,
		latest_count: shelf.latest.length,
		user_problem: "",
		...o,
	});
	const sessions = [
		session("sess-1", episode),
		session("sess-2", item("m1", "The Quiet Harbor", { progress: 0.42 }), { user: "Alex", device: "Bedroom tablet", paused: true, pos: 3000, dur: 7080 }),
	];
	const longTitle = "An extremely long film title that goes well past sixty characters in total and then some more";
	const bigItems = (p: string) =>
		Array.from({ length: 36 }, (_, i) =>
			item(`${p}${i}`, i === 0 ? longTitle : i === 1 ? "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken" : `Title ${i}`, {
				progress: i % 2 ? 0.1 + (i % 9) / 10 : null,
				name: i % 3 === 0 ? "An episode name that is also quite long indeed" : null,
				season: i % 3 === 0 ? 12 : null,
				episode: i % 3 === 0 ? 345 : null,
				kind: i % 3 === 0 ? "episode" : "movie",
			})
		);
	const bigShelf = { resume: bigItems("r"), latest: bigItems("l") };
	const bigSessions = Array.from({ length: 8 }, (_, i) =>
		session(`s${i}`, bigShelf.resume[i], {
			user: "A user with a really long name",
			device: "A device with a really long name too",
			paused: i % 2 === 0,
			pos: 99999,
			dur: 360000,
		})
	);
	return {
		state: { jellyfin: status(sessions, { resume, latest }), jellyfin_shelf: { resume, latest } },
		long: { jellyfin: status(bigSessions, bigShelf), jellyfin_shelf: bigShelf },
		empty: { jellyfin: status([], { resume: [], latest: [] }, { connected: false, problem: "off", devices: [] }), jellyfin_shelf: { resume: [], latest: [] } },
		routes: {
			"/p/jellyfin/users": [
				{ value: "u1", label: "Sam", icon: "user" },
				{ value: "u2", label: "Alex", icon: "user" },
			],
			"/p/jellyfin/sessions": [
				{ value: "", label: "Whatever plays" },
				{ value: "dev-1", label: "Living room TV", icon: "tv" },
			],
		},
		widgets: { "jellyfin.now": { controls: true, poster: true }, "jellyfin.shelf": { list: "resume", titles: true } },
	};
};
export default make;
