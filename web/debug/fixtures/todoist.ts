import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const iso = (n: number) => {
		const d = new Date(T * 1000 + n * 86400e3);
		return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
	};
	const today = [
		{ id: "t1", text: "Send the signed contract back to Nora", p: 1, group: "late", day: iso(-3), late: true, project: "Work", done: false },
		{ id: "t2", text: "Morning stand-up", p: 4, group: "late", day: iso(0), time: "09:30", late: true, repeats: true, project: "Work", done: false },
		{ id: "t3", text: "Call the dentist", p: 2, group: "today", day: iso(0), time: "14:00", project: "Inbox", done: false },
		{ id: "t4", text: "Water the plants", p: 3, group: "today", day: iso(0), repeats: true, project: "Home", done: true },
		{ id: "t5", text: "Buy oat milk and coffee beans", p: 4, group: "today", day: iso(0), project: "Shopping", done: false },
	];
	const later = [
		{ id: "t6", text: "Book the train to Lyon", p: 2, group: iso(1), day: iso(1), time: "10:00", project: "Travel", done: false },
		{ id: "t7", text: "Review the slides", p: 4, group: iso(3), day: iso(3), project: "Work", done: false },
	];
	const project = [
		{ id: "p1", text: "Paint the hallway", p: 3, day: iso(2), done: false },
		{ id: "p2", text: "Buy masking tape", p: 4, sub: 1, done: false },
		{ id: "p3", text: "Choose the colour", p: 4, sub: 1, done: false },
		{ id: "p4", text: "Fix the gate", p: 1, group: "Garden", done: false },
	];
	const long = Array.from({ length: 50 }, (_, i) => ({
		id: `l${i}`,
		text:
			i % 3
				? `Prepare the quarterly review ${"incomprehensiblylongtasktitle".repeat(4)} ${i}`
				: `Reply to every message about the move to the new office before the end of the week, number ${i}`,
		p: (i % 4) + 1,
		group: i < 6 ? "late" : "today",
		day: iso(i < 6 ? -40 : 0),
		time: i % 2 ? "" : "23:45",
		late: i < 6,
		repeats: i % 2 === 0,
		project: "Product Engineering And Operations Planning With An Absurdly Long Name",
		sub: i % 4,
		done: i === 1,
	}));
	const root = { connected: true, day: iso(0), overdue: 2, today: 2, left: 4, inbox: 3, done_today: 5, goal: 8, next: today[0].text };
	const all = (rows: unknown[], n = rows.length, name = "") => ({ today: { name, n, rows }, upcoming: { name, n, rows }, "project:home": { name, n, rows } });
	return {
		state: {
			todoist: root,
			todoist_views: {
				today: { name: "", n: 4, rows: today },
				upcoming: { name: "", n: 6, rows: [...today, ...later] },
				"project:home": { name: "Home", n: 4, rows: project },
			},
		},
		long: {
			todoist: { ...root, overdue: 128, done_today: 214, goal: 999 },
			todoist_views: all(long, 1284, "Product Engineering And Operations Planning With An Absurdly Long Name"),
		},
		empty: { todoist: root, todoist_views: all([]) },
		routes: {
			"/p/todoist/projects": [
				{ value: "inbox", label: "Inbox" },
				{ value: "home", label: "Home" },
				{ value: "work", label: "Work" },
			],
			"/p/todoist/filters": [{ value: "f1", label: "Important" }],
		},
	};
};
export default make;
