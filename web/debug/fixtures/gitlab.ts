import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const run = (n: number, project: string, status: string, stages: string, at: string, job: string, o: Record<string, unknown> = {}) => ({
		id: `${project}/${1000 + n}`,
		project,
		ref: "main",
		status,
		title: "Fix the login redirect",
		stages,
		at,
		step: stages.search(/[frm]/) + 1,
		job,
		time: T - n * 1500,
		main: true,
		mine: false,
		auto: true,
		...o,
	});
	const merge = (n: number, project: string, title: string, o: Record<string, unknown>) => ({ id: `${project}!${n}`, title, draft: false, updated: T - n * 1200, ...o });
	const todo = (n: number, ask: string, title: string, about: string, by: string, o: Record<string, unknown> = {}) => ({
		id: `todo/${n}`,
		ask,
		title,
		about,
		project: "acme/shop",
		by,
		time: T - n * 2400,
		link: true,
		...o,
	});
	const day = (n: number) => new Date((T + n * 86400) * 1000).toISOString().slice(0, 10);
	const issue = (n: number, title: string, due = "") => ({ id: `acme/shop#${n}`, title, updated: T - n * 3000, due });
	const pipelines = [
		run(1, "acme/shop", "failed", "ssfkk", "test", "checkout-e2e"),
		run(0, "acme/backend/api", "running", "ssrww", "build", ""),
		run(9, "acme/mobile-app", "manual", "sssm", "deploy", ""),
		run(4, "acme/website", "success", "ssss", "", "", { title: "Update the pricing table" }),
		run(30, "acme/docs", "success", "ss", "", "", { title: "Explain the new export" }),
		run(2, "acme/shop", "running", "srww", "test", "", { id: "acme/shop/2002", ref: "feature/dark-mode", main: false, mine: true }),
	];
	const merges = {
		review: [merge(52, "acme/backend/api", "Cache the product list", { author: "river" }), merge(51, "acme/website", "Translate the footer", { author: "sage" })],
		mine: [
			merge(41, "acme/shop", "Add dark mode to the settings page", { ci: "success", state: "ready" }),
			merge(40, "acme/shop", "Refactor the router", { ci: "failed", state: "threads" }),
			merge(39, "acme/docs", "Rewrite the install guide", { ci: "running", state: "", draft: true }),
			merge(36, "acme/website", "New team page", { ci: "success", state: "conflict" }),
		],
	};
	const todos = [
		todo(1, "mention", "@you can you check the totals before we ship?", "Refactor the router", "river"),
		todo(2, "review", "Cache the product list", "", "river"),
		todo(3, "failed", "Refactor the router", "", "you"),
		todo(4, "assigned", "Crash when saving an empty cart", "", "sage"),
	];
	const issues = [issue(17, "Crash when saving an empty cart", day(-2)), issue(12, "Add an export button", day(4)), issue(9, "Typo in the welcome email")];
	const main = { connected: true, problem: "", write: true, red: 1, running: 1, to_review: 2, todos: 4, mine: 4, failing: 1, issues: 3 };
	const longTitle = "An extremely long title that goes well past sixty characters in total and keeps going for quite a while";
	const unbroken = "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_word_title";
	const deep = "a-company-with-a-long-name/a-department/a-repository-with-a-very-long-name";
	const lots = <P>(n: number, one: (i: number) => P) => Array.from({ length: n }, (_, i) => one(i));
	const states = ["failed", "running", "pending", "manual", "canceled", "skipped", "success"];
	return {
		state: { gitlab: main, gitlab_pipelines: pipelines, gitlab_merges: merges, gitlab_todos: todos, gitlab_issues: issues },
		long: {
			gitlab: { ...main, problem: "off", red: 12, running: 8, to_review: 1234, todos: 9999, mine: 5678, issues: 12345 },
			gitlab_pipelines: lots(30, (i) =>
				run(
					i,
					i ? `acme/project-${i}` : deep,
					states[i % 7],
					i % 7 ? "ssrwwwwwwwww" : "sssssssssssf",
					i === 1 ? "a-stage-with-a-very-long-name" : "test",
					i % 7 ? "" : "a-job-with-an-extremely-long-name 12/48",
					{ ref: i < 2 ? "feature/a-very-long-branch-name-that-keeps-going" : "main", title: i === 6 ? unbroken : longTitle }
				)
			),
			gitlab_merges: {
				review: lots(15, (i) => merge(100 + i, i ? "acme/shop" : deep, i === 1 ? unbroken : longTitle, { author: "an-author-with-an-extremely-long-name" })),
				mine: lots(20, (i) =>
					merge(200 + i, i ? "acme/shop" : deep, longTitle, {
						ci: states[i % 7],
						state: ["ready", "conflict", "rebase", "changes", "threads", "approval", ""][i % 7],
						draft: i === 8,
					})
				),
			},
			gitlab_todos: lots(20, (i) =>
				todo(
					i,
					["mention", "review", "assigned", "approval", "unmergeable", "reviewed", "approved", "changes", "added", "key", "other", "failed"][i % 12],
					i === 1 ? unbroken : longTitle,
					i % 12 ? "" : longTitle,
					"someone-with-a-long-name"
				)
			),
			gitlab_issues: lots(15, (i) => ({ ...issue(300 + i, i === 1 ? unbroken : longTitle, i % 3 ? day(i - 4) : ""), id: `${deep}#${300 + i}` })),
		},
		empty: {
			gitlab: { ...main, red: 0, running: 0, to_review: 0, todos: 0, mine: 0, failing: 0, issues: 0 },
			gitlab_pipelines: [],
			gitlab_merges: { review: [], mine: [] },
			gitlab_todos: [],
			gitlab_issues: [],
		},
		routes: {
			"/p/gitlab/projects": [
				{ value: "acme/shop", label: "acme/shop", icon: "gitlab" },
				{ value: "acme/backend/api", label: "acme/backend/api", icon: "lock" },
			],
			"/p/gitlab/branches": [{ value: "main", label: "main", icon: "branch" }],
		},
		widgets: { "gitlab.pipelines": { projects: [] }, "gitlab.merges": {}, "gitlab.todos": {}, "gitlab.issues": {} },
	};
};
export default make;
