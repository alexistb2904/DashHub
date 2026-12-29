import type { MakeFixture } from "../fixture";
const day = (n: number) => {
	const d = new Date(Date.now() + n * 864e5);
	return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
};
const row = (key: string, title: string, kind: string, status: string, o: Record<string, unknown> = {}) => ({ key, title, kind, status, ...o });
const LONG = "An issue title that goes well past sixty characters in total and still keeps going to the very end";
const WORD = "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_word";
const mine = [
	row("WEB-128", "Checkout fails when the cart holds a gift card", "doing", "In progress", { prio: 4, due: day(-1), me: true }),
	row("WEB-131", "Rate limit the public search endpoint", "doing", "In review", { prio: 3, me: true }),
	row("WEB-119", "Show the delivery date on the order page", "todo", "To do", {
		prio: 3,
		due: day(0),
		me: true,
	}),
	row("OPS-42", "Rotate the staging certificates", "todo", "To do", {
		prio: 2,
		due: day(4),
		me: true,
	}),
	row("WEB-97", "Remove the old banner component", "todo", "Backlog", {
		prio: 1,
		me: true,
	}),
];
const team = [
	...mine.slice(0, 2),
	row("WEB-126", "Prices round differently in the summary", "doing", "In progress", { prio: 3, who: "Ana Ferreira" }),
	row("WEB-119", "Show the delivery date on the order page", "todo", "To do", {
		prio: 3,
		due: day(0),
		me: true,
	}),
	row("WEB-133", "Write the release notes", "todo", "To do", { prio: 2 }),
	row("WEB-115", "Search by order number", "done", "Done", {
		prio: 2,
		who: "Jonas Berg",
	}),
];
const make: MakeFixture = (T) => {
	const sprint = {
		name: "Sprint 31",
		board: "Web team",
		goal: "Gift cards work everywhere before the holidays",
		start: T - 9 * 86400,
		end: T + 4 * 86400 - 600,
		sprint: true,
		done: 14,
		doing: 5,
		todo: 8,
		count: 27,
		more: false,
		issues: team,
	};
	const view = {
		connected: true,
		open: 5,
		more: false,
		doing: 2,
		late: 1,
		today: 1,
		high: 3,
		current: mine[0].key,
		current_title: mine[0].title,
	};
	const many = Array.from({ length: 40 }, (_, i) =>
		row(`PLATFORM-${10480 + i}`, i === 0 ? LONG : i === 1 ? WORD : `Issue number ${i}`, ["doing", "todo", "done"][i % 3], i % 2 ? "Waiting for the external review" : "To do", {
			prio: (i % 4) + 1,
			due: day(i - 5),
			who: "A colleague with quite a long name",
		})
	);
	return {
		state: {
			jira: view,
			jira_lists: { mine: { issues: mine, count: 5, late: 1, more: false } },
			jira_sprints: { "7": sprint },
		},
		long: {
			jira: {
				...view,
				open: 100,
				more: true,
				late: 38,
				current: many[0].key,
				current_title: LONG,
			},
			jira_lists: { mine: { issues: many, count: 100, late: 38, more: true } },
			jira_sprints: {
				"7": {
					...sprint,
					name: "Sprint 31 of the payments and checkout platform team",
					board: "Payments and checkout platform team",
					goal: LONG,
					end: T - 2 * 86400,
					done: 120,
					doing: 38,
					todo: 42,
					count: 200,
					more: true,
					issues: many,
				},
			},
		},
		empty: {
			jira: {
				connected: false,
				open: 0,
				more: false,
				doing: 0,
				late: 0,
				today: 0,
				high: 0,
				current: "",
				current_title: "",
			},
			jira_lists: {},
			jira_sprints: {},
		},
		routes: {
			"/p/jira/moves": [
				{ value: "To do", label: "To do", kind: "todo", form: false },
				{ value: "In review", label: "In review", kind: "doing", form: false },
				{ value: "Blocked", label: "Blocked", kind: "todo", form: true },
				{ value: "Done", label: "Done", kind: "done", form: false },
			],
			"/p/jira/sources": [{ value: "mine", label: "My open issues", icon: "user" }],
			"/p/jira/boards": [{ value: "7", label: "Web team", icon: "flag" }],
			"/p/jira/issues": [{ value: "current", label: "The one I'm working on", icon: "target" }],
		},
		widgets: {
			"jira.issues": { source: "mine" },
			"jira.sprint": { board: "7", mine: false },
		},
	};
};
export default make;
