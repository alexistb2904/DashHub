import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const iso = (ts: number) => new Date(ts * 1000).toISOString().slice(0, 10);
	const today = iso(T);
	const cals = [
		{ name: "Personal", ok: true },
		{ name: "Work", ok: true },
	];
	const ids = ["cal-personal", "cal-work"];
	type Ev = ReturnType<typeof ev>;
	const ev = (
		id: string,
		title: string,
		start: number,
		end: number,
		cal: number,
		o: Partial<{ all_day: boolean; days: number | null; location: string; free: boolean }> = {}
	) => ({
		id,
		title,
		start,
		end,
		all_day: false,
		day: iso(start),
		days: null as number | null,
		location: "",
		calendar: cals[cal].name,
		calendar_id: ids[cal],
		offset: 0,
		free: false,
		now: start <= T && T < end,
		...o,
	});
	const midnight = Math.floor(T / 86400) * 86400;
	const base: Ev[] = [
		ev("e1", "Design review", T - 1800, T + 1800, 1, { location: "Room 4B" }),
		ev("e2", "Lunch with the team", T + 5400, T + 9000, 0, { location: "Corner Bistro" }),
		ev("e3", "Dentist appointment", T + 86400 + 3600, T + 86400 + 7200, 0, { location: "12 Example Street" }),
		ev("e4", "Public holiday", midnight + 2 * 86400, midnight + 3 * 86400, 0, { all_day: true, days: 1 }),
		ev("e5", "Conference trip", midnight + 3 * 86400, midnight + 6 * 86400, 1, { all_day: true, days: 3, location: "Lisbon" }),
		ev("e6", "Sprint planning", T + 4 * 86400, T + 4 * 86400 + 3600, 1),
	];
	const count = (list: Ev[]) => list.reduce<Record<string, number>>((m, e) => ({ ...m, [e.day]: (m[e.day] ?? 0) + 1 }), {});
	const pack = (events: Ev[], extra: Record<string, unknown> = {}) => {
		const timed = events.filter((e) => !e.all_day);
		const next = timed.find((e) => e.start > T) ?? null;
		const current = timed.filter((e) => e.now && !e.free).at(-1) ?? null;
		const todays = events.filter((e) => e.day === today);
		const per = (id: string) => count(events.filter((e) => e.calendar_id === id));
		return {
			configured: true,
			events: events.slice(0, 50),
			next,
			current,
			now: current !== null,
			today_count: todays.length,
			minutes_to_next: next ? Math.ceil((next.start - T) / 60) : null,
			count: events.length,
			days: 7,
			today,
			offset: 0,
			month: count(events),
			months: { [ids[0]]: per(ids[0]), [ids[1]]: per(ids[1]) },
			today_counts: { [ids[0]]: todays.filter((e) => e.calendar_id === ids[0]).length, [ids[1]]: todays.filter((e) => e.calendar_id === ids[1]).length },
			updated: T - 120,
			offline: false,
			problem: "",
			calendars: cals,
			...extra,
		};
	};
	const lots = Array.from({ length: 40 }, (_, i) =>
		ev(
			`l${i}`,
			i === 0
				? "An extraordinarily long event title that keeps going well past sixty characters in total"
				: i === 1
					? "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_event_title"
					: `Event number ${i + 1}`,
			T - 600 + i * 7200,
			T - 600 + i * 7200 + 3600,
			i % 2,
			{ location: i % 3 === 0 ? "A location name that is also very long and does not fit on one line anywhere" : "" }
		)
	);
	const empty = pack([], { next: null, current: null, now: false, today_count: 0, minutes_to_next: null, count: 0, month: {}, months: {}, today_counts: {} });
	const about = {
		notes: "Agenda:\n1. The new home page\n2. What is left before the release\n\nBring your notes from last week.",
		link: "https://meet.google.com/abc-defg-hij",
		call: true,
		organizer: "Ana Silva",
		guests: [
			{ name: "Ana Silva", state: "yes" },
			{ name: "Tom Weber", state: "maybe" },
			{ name: "Lea Martin", state: "no" },
		],
		more: 0,
	};
	return {
		state: { calendar: pack(base), calendar_events: base },
		long: {
			calendar: pack(lots, { calendars: [{ name: "A calendar with a very long name that overflows its row", ok: true }, cals[1]], offline: true }),
			calendar_events: lots,
		},
		empty: { calendar: { ...empty, configured: false, events: [], today: null, calendars: [] }, calendar_events: [] },
		routes: { "/p/calendar/event": about, "/p/calendar/calendars": [{ value: "", label: "All calendars" }, ...cals.map((c, i) => ({ value: ids[i], label: c.name }))] },
		widgets: {},
	};
};
export default make;
