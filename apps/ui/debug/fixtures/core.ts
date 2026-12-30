import type { MakeFixture } from "../fixture";

const LONG = "Supercalifragilisticexpialidocious living room ceiling lights and speakers";

const make: MakeFixture = (T) => {
	const day = (i: number) => new Date((T - i * 86400) * 1000).toISOString().slice(0, 10);
	const langs = (n: number, long = false) =>
		Array.from({ length: n }, (_, i) => ({
			name: long && i < 2 ? `${LONG} ${i}` : ["TypeScript", "Python", "Rust", "Go", "Kotlin", "CSS", "Shell", "Lua"][i % 8] + (i >= 8 ? ` ${i}` : ""),
			value: Math.round(9000 / (i + 1)),
		}));
	const steps = [
		{ name: "Visited", value: 12400 },
		{ name: "Signed up", value: 3100 },
		{ name: "Tried it", value: 1800 },
		{ name: "Paid", value: 420 },
	];
	const days = Array.from({ length: 120 }, (_, i) => ({ day: day(i), value: (i * 37) % 11 }));
	return {
		state: { dbg: { langs: langs(6), steps, days, visitors: 18234, before: 16420, trend: [3, 5, 4, 8, 7, 9, 12].map((v) => ({ v })), sales: 742 } },
		long: {
			dbg: {
				langs: langs(40, true),
				steps: [...steps, ...steps.map((s) => ({ name: `${LONG} ${s.name}`, value: s.value / 10 }))],
				days,
				visitors: 98765432109,
				before: 1,
				trend: [],
				sales: 123456789,
			},
		},
		empty: { dbg: { langs: [], steps: [], days: [], trend: [] } },
		widgets: {
			button: { label: "Mute mic", icon: "mic" },
			stack: {
				children: [
					{ id: "kid-clock", type: "clock", x: 0, y: 0, w: 4, h: 2 },
					{ id: "kid-goal", type: "goal", x: 0, y: 0, w: 4, h: 2, label: "Sales", path: "dbg.sales" },
				],
			},
			slider: { label: "Volume", icon: "volume", control: "windows.volume" },
			clock: { label: "Paris" },
			value: { label: "Processor", icon: "cpu" },
			gauge: { label: "Processor" },
			graph: { label: "Processor" },
			stat: { label: "Visitors", icon: "users", path: "dbg.visitors", compare: "dbg.before", trend: "dbg.trend", trendKey: "v" },
			linechart: { label: "Temperature", icon: "sun" },
			barchart: { label: "Highs", icon: "chart" },
			piechart: { label: "Languages", path: "dbg.langs", labelKey: "name", valueKey: "value" },
			ranking: { label: "Languages", path: "dbg.langs", labelKey: "name", valueKey: "value" },
			funnel: { label: "Signups", path: "dbg.steps", labelKey: "name", valueKey: "value" },
			heatmap: { label: "Commits", icon: "calendar", path: "dbg.days", labelKey: "day", valueKey: "value" },
			table: { label: "Languages", icon: "list", path: "dbg.langs", cells: "bars" },
			statusgrid: {
				label: "Languages",
				path: "dbg.langs",
				labelKey: "name",
				valueKey: "value",
				steps: [
					{ value: 0, color: "#0aac23" },
					{ value: 4000, color: "#d28e05" },
				],
			},
			timeline: { label: "Today", icon: "clock", paths: ["media.playing", "windows.muted"] },
			goal: { label: "Sales", icon: "target", path: "dbg.sales" },
			text: { text: "Stand-up at 10:00. Ship the checkout fix, then review the mixer page with {media.artist}." },
			timer: { label: "Tea" },
			web: { url: "about:blank" },
		},
	};
};

export default make;
