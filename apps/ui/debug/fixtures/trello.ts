import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const colors = ["green", "yellow", "orange", "red", "purple", "blue", "sky", "lime", "pink", "black"];
	const offsets = [-86400 * 2, -3600 * 5, 3600, 3600 * 6, 86400 * 2, 86400 * 4, 86400 * 9, 86400 * 14];
	const cards = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => {
			const due = T + offsets[i % offsets.length] + i * 60;
			const group = due < T ? "overdue" : due < T + 3600 * 12 ? "today" : due < T + 86400 * 7 ? "week" : "later";
			return {
				id: `card${i}`,
				name: long
					? `Prepare the quarterly roadmap review ${"incomprehensiblylongcardtitle".repeat(3)} number ${i}`
					: ["Write release notes", "Review pull request", "Book venue", "Update docs", "Fix login bug", "Plan sprint"][i % 6],
				board_id: "b1",
				board: long ? "Product Engineering And Operations Planning Board With An Absurdly Long Name" : "Product",
				list: long ? "In progress and waiting for external review from another team" : "Doing",
				due,
				group,
				overdue: group === "overdue",
				labels: Array.from({ length: (i % 6) + (long ? 1 : 0) }, (_, k) => ({ name: k % 2 ? "" : `Label ${k}`, color: colors[(i + k) % colors.length] })),
				url: `https://trello.com/c/abc${i}`,
			};
		});
	const build = (c: ReturnType<typeof cards>) => ({
		trello: {
			connected: true,
			cards: c,
			by_board: { b1: c },
			count: c.length,
			overdue: c.filter((x) => x.group === "overdue").length,
			due_today: c.filter((x) => x.group === "today").length,
			this_week: c.filter((x) => x.group === "week").length,
		},
	});
	return {
		state: build(cards(8, false)),
		long: build(cards(30, true)),
		empty: { trello: { connected: false, cards: [], overdue: 0, due_today: 0, this_week: 0, count: 0 } },
		routes: {
			"/p/trello/widget-boards": [
				{ value: "", label: "Boards" },
				{ value: "b1", label: "Product" },
				{ value: "b2", label: "Marketing" },
			],
			"/p/trello/boards": [
				{ value: "b1", label: "Product" },
				{ value: "b2", label: "Marketing" },
			],
		},
		widgets: { "trello.board": { board: "b1" } },
	};
};
export default make;
