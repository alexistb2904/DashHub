import type { MakeFixture } from "../fixture";
const day = (n: number) => {
	const d = new Date(Date.now() + n * 864e5);
	return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
};
const row = (key: string, title: string, kind: string, status: string, o: Record<string, unknown> = {}) => ({ key, title, kind, status, ...o });
const LONG = "An issue title that goes well past sixty characters in total and still keeps going to the very end";
const WORD = "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_word";
const mine = [
	row("ENG-412", "Sync drops the last edit when the laptop sleeps", "doing", "In Progress", { prio: 4, due: day(0), me: true }),
	row("ENG-398", "Move the billing webhooks to the queue", "doing", "In Review", { prio: 3, me: true }),
	row("ENG-421", "Empty state for the new project page", "todo", "Todo", {
		prio: 2,
		due: day(5),
		me: true,
	}),
	row("DES-88", "Agree on the icon set with design", "todo", "Backlog", {
		me: true,
	}),
];
const team = [
	...mine.slice(0, 2),
	row("ENG-405", "Speed up the first load of large workspaces", "doing", "In Progress", { prio: 3, who: "mira" }),
	row("ENG-421", "Empty state for the new project page", "todo", "Todo", {
		prio: 2,
		due: day(5),
		me: true,
	}),
	row("ENG-430", "Document the import format", "todo", "Todo", { prio: 1 }),
	row("ENG-377", "Keyboard shortcut to archive", "done", "Done", {
		prio: 2,
		who: "tomas",
	}),
];
const make: MakeFixture = (T) => {
	const cycle = {
		name: "",
		number: 24,
		team: "Engineering",
		start: T - 8 * 86400,
		end: T + 6 * 86400 - 600,
		done: 11,
		doing: 4,
		todo: 6,
		count: 21,
		more: false,
		issues: team,
	};
	const view = {
		connected: true,
		open: 4,
		more: false,
		doing: 2,
		late: 0,
		today: 1,
		high: 2,
		current: mine[0].key,
		current_title: mine[0].title,
		unread: 3,
		unread_more: false,
	};
	const note = (n: number, key: string, title: string, cat: string, who: string, unread = true) => ({
		id: `note-${n}`,
		key,
		title,
		cat,
		who,
		at: T - n * n * 1500,
		n: 1,
		unread,
	});
	const many = Array.from({ length: 40 }, (_, i) =>
		row(`PLATFORM-${10480 + i}`, i === 0 ? LONG : i === 1 ? WORD : `Issue number ${i}`, ["doing", "todo", "done"][i % 3], i % 2 ? "Waiting for the external review" : "Todo", {
			prio: i % 5,
			due: day(i - 5),
			who: "a-colleague-with-quite-a-long-name",
		})
	);
	return {
		state: {
			linear: view,
			linear_lists: { mine: { issues: mine, count: 4, late: 0, more: false } },
			linear_cycles: { "": cycle },
			linear_inbox: [
				note(1, "ENG-412", "Sync drops the last edit when the laptop sleeps", "assignments", "mira"),
				note(2, "ENG-405", "Speed up the first load of large workspaces", "mentions", "tomas"),
				note(4, "ENG-398", "Move the billing webhooks to the queue", "commentsAndReplies", "mira"),
				note(7, "ENG-377", "Keyboard shortcut to archive", "statusChanges", "tomas", false),
				note(12, "", "Offline mode", "subscriptions", "mira", false),
			],
		},
		long: {
			linear: {
				...view,
				open: 100,
				more: true,
				late: 38,
				current: many[0].key,
				current_title: LONG,
				unread: 40,
				unread_more: true,
			},
			linear_lists: {
				mine: { issues: many, count: 100, late: 38, more: true },
			},
			linear_cycles: {
				"": {
					...cycle,
					name: "The cycle where the whole payments platform moves",
					team: "Payments and checkout platform",
					end: T - 2 * 86400,
					done: 90,
					doing: 28,
					todo: 32,
					count: 150,
					more: true,
					issues: many,
				},
			},
			linear_inbox: many.map((m, i) => ({
				id: `note-${i}`,
				key: m.key,
				title: m.title,
				cat: ["assignments", "mentions", "commentsAndReplies", "reactions", "system"][i % 5],
				who: "a-colleague-with-quite-a-long-name",
				at: T - i * 9000,
				n: 3,
				unread: i % 3 !== 2,
			})),
		},
		empty: {
			linear: {
				connected: false,
				open: 0,
				more: false,
				doing: 0,
				late: 0,
				today: 0,
				high: 0,
				current: "",
				current_title: "",
				unread: 0,
				unread_more: false,
			},
			linear_lists: {},
			linear_cycles: {},
			linear_inbox: [],
		},
		routes: {
			"/p/linear/states": [
				{ value: "Backlog", label: "Backlog", kind: "todo" },
				{ value: "Todo", label: "Todo", kind: "todo" },
				{ value: "In Progress", label: "In Progress", kind: "doing" },
				{ value: "In Review", label: "In Review", kind: "doing" },
				{ value: "Done", label: "Done", kind: "done" },
				{ value: "Canceled", label: "Canceled", kind: "done" },
			],
			"/p/linear/sources": [{ value: "mine", label: "My open issues", icon: "user" }],
			"/p/linear/teams": [{ value: "", label: "My team", icon: "user" }],
			"/p/linear/issues": [{ value: "current", label: "The one I'm working on", icon: "target" }],
		},
		widgets: {
			"linear.issues": { source: "mine" },
			"linear.cycle": { team: "", mine: false },
			"linear.inbox": { unread: false },
		},
	};
};
export default make;
