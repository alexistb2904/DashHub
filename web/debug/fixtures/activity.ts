import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const rows = (items: [string, number][]) => items.map(([label, value]) => ({ label, value }));
	const days = (base: number) =>
		Array.from({ length: 53 * 7 }, (_, i) => {
			const d = new Date((T - (53 * 7 - 1 - i) * 86400) * 1000);
			return { label: d.toISOString().slice(0, 10), value: ((i * 13 + Math.floor(i / 7) * 3) % 31) * base };
		});
	const metrics = (names: string[], count: number) => ({
		screen: 14880,
		coding: 8640,
		gaming: 4440,
		idle: 2040,
		ai_real: 2220,
		ai_assistance: 17.4,
		ai_edits: 9,
		sessions: 18,
		streak: 3,
		longest: 4680,
		daily_average: 13500,
		coding_streak: 2,
		coding_average: 7320,
		development_sessions: 6,
		gaming_longest: 3540,
		gaming_sessions: 2,
		gaming_average: 2220,
		goal_daily: 18000,
		goal_weekly: 72000,
		goal_coding: 10800,
		gaming_limit: 7200,
		applications: rows(Array.from({ length: count }, (_, i) => [names[i % names.length] + (count > 10 ? ` ${i + 1}` : ""), 9000 - i * 200])),
		productivity: rows([
			["development", 8640],
			["communication", 480],
		]),
		categories: rows([
			["development", 8640],
			["gaming", 4440],
			["browsing", 1320],
			["communication", 480],
		]),
		games: rows(names.slice(0, 4).map((n, i) => [n, 3600 - i * 700])),
		projects: rows(names.slice(0, 4).map((n, i) => [n, 6300 - i * 1200])),
		editors: rows([
			["Visual Studio Code", 6360],
			["Zed", 2280],
		]),
		languages: rows([
			["Python", 4680],
			["TypeScript", 3360],
			["CSS", 600],
		]),
		branches: rows([
			["main", 4680],
			["feature/example", 3960],
		]),
		agents: rows([
			["Claude Code", 1620],
			["Codex", 600],
		]),
		history: days(520).slice(-7),
		coding_history: days(270).slice(-7),
		gaming_history: days(180).slice(-7),
		ai_history: days(70).slice(-7),
		heatmap: days(520),
		coding_heatmap: days(270),
		gaming_heatmap: days(180),
		coding_hours: Array.from({ length: 24 }, (_, i) => ({ label: `${String(i).padStart(2, "0")}:00`, value: i < 8 ? 0 : ((i * 13) % 19) * 180 })),
		previous: { screen: 12120 },
		current: { app: names[0], project: names[1], language: "Python", game: names[2], category: "development", status: "active", duration: 1740, since: T - 1740 },
		timeline: [
			{ start: T - 1740, end: T, app: names[0], kind: "active" },
			{ start: T - 2940, end: T - 1740, app: names[1], kind: "active" },
			{ start: T - 3960, end: T - 2940, kind: "idle" },
			{ start: T - 6060, end: T - 3960, app: names[2], kind: "active" },
		],
		mode: "advanced",
		backend: "windows",
		idle_available: true,
		ai_available: true,
		shared: true,
	});
	const auto = {
		active_seconds: 14880,
		coding_seconds: 8640,
		gaming_seconds: 4440,
		ai_seconds: 2220,
		daily_goal: false,
		weekly_goal: false,
		status: "active",
		category: "development",
		project: "sample-site",
		app: "Visual Studio Code",
		session_seconds: 1740,
		idle_return: false,
		focus_session: false,
	};
	const names = ["Visual Studio Code", "Firefox", "Minecraft", "Discord", "Blender"];
	const longNames = [
		"Visual Studio Code with an extremely long window title that never seems to end at all",
		"Pneumonoultramicroscopicsilicovolcanoconiosisapplicationwithoutanyspaceatall",
		"Minecraft Java Edition modded with five hundred community made extensions",
	];
	return {
		state: { activity: auto },
		long: { activity: { ...auto, app: longNames[0], project: longNames[1], session_seconds: 999999 } },
		empty: {
			activity: {
				...auto,
				active_seconds: null,
				coding_seconds: null,
				gaming_seconds: null,
				ai_seconds: null,
				status: "unavailable",
				category: "",
				project: "",
				app: "",
				session_seconds: 0,
			},
		},
		routes: { "/p/activity/metrics": metrics(names, 5) },
		widgets: {
			"activity.summary": { report: "categories", period: "day", display: "piechart" },
			"activity.current": { report: "current_activity" },
			"activity.timeline": { report: "timeline" },
		},
	};
};
export default make;
