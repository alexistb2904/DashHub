import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const repo = "example-org/sample-app";
	const url = (p: string) => `https://github.com/${p}`;
	const pr = (n: number, title: string, r: string, ci: string, review: string, o: Record<string, unknown> = {}) => ({
		id: `${r}#${n}`,
		title,
		repo: r,
		number: n,
		url: url(`${r}/pull/${n}`),
		draft: false,
		updated: T - n * 1800,
		review,
		ci,
		...o,
	});
	const ask = (n: number, title: string, r: string, author: string) => ({
		id: `${r}#${n}`,
		title,
		repo: r,
		number: n,
		url: url(`${r}/pull/${n}`),
		draft: false,
		updated: T - n * 900,
		author,
	});
	const issue = (n: number, title: string, r: string) => ({
		id: `${r}#${n}`,
		title,
		repo: r,
		number: n,
		url: url(`${r}/issues/${n}`),
		draft: false,
		updated: T - n * 7200,
	});
	const branch = (r: string, b: string, title: string, ci: string, recent = true) => ({
		id: `ci/${r.toLowerCase()}`,
		repo: r,
		branch: b,
		title,
		ci,
		updated: T - 5400,
		private: false,
		recent,
		url: url(`${r}/actions`),
	});
	const note = (n: number, title: string, r: string, type: string, reason: string) => ({
		id: `note/${n}`,
		title,
		repo: r,
		type,
		reason,
		updated: T - n * 600,
		url: url(r),
	});
	const feed = (name: string, r: string, rows: [string, string, string][]) => ({
		items: rows.map(([id, title, detail], i) => ({
			id: `${r}/${name}/${id}`,
			title,
			detail,
			status: name === "actions" ? ["success", "failure", "pending", "success"][i % 4] : "none",
			url: url(`${r}/${name}/${id}`),
		})),
		error: false,
	});
	const weeks = 53;
	const days = [-1, -1, -1, ...Array.from({ length: weeks * 7 - 3 - 4 }, (_, i) => (i % 7 === 0 || i % 11 === 0 ? 0 : (i * 7) % 13))];
	const activity = {
		start: new Date((T - 371 * 86400) * 1000).toISOString().slice(0, 10),
		days,
		today: days.at(-1) as number,
		week: days.slice(-7).reduce((a, b) => a + b, 0),
		streak: 5,
		total: days.reduce((a, b) => a + Math.max(b, 0), 0),
	};
	const feeds = {
		[`${repo}/actions`]: feed("actions", repo, [
			["9001", "CI build", "main"],
			["9000", "Deploy preview", "feature/login"],
			["8999", "Nightly tests", "main"],
			["8998", "Lint", "fix/typo"],
		]),
		[`${repo}/commits`]: feed("commits", repo, [
			["a1b2c3d", "Fix the login redirect", "a1b2c3d"],
			["b2c3d4e", "Bump dependencies", "b2c3d4e"],
		]),
		[`${repo}/pulls`]: feed("pulls", repo, [
			["41", "Add dark mode", "feature/dark"],
			["40", "Refactor router", "refactor/router"],
		]),
		[`${repo}/issues`]: feed("issues", repo, [
			["17", "Crash when saving empty file", ""],
			["16", "Typo in the README", ""],
		]),
		[`${repo}/releases`]: feed("releases", repo, [
			["v1.4.0", "Version 1.4.0", ""],
			["v1.3.2", "Version 1.3.2", ""],
		]),
	};
	const state = {
		connected: true,
		prs: [
			pr(41, "Add dark mode to the settings page", repo, "success", "approved"),
			pr(40, "Refactor the router", repo, "failure", "changes"),
			pr(39, "Update the docs", "example-org/docs", "pending", "required", { draft: true }),
			pr(38, "Fix the flaky upload test", repo, "none", "none"),
		],
		review_requests: [ask(52, "Improve the startup time", "example-org/core", "river-dev"), ask(51, "Translate the footer", "example-org/website", "sage-writes")],
		issues: [issue(17, "Crash when saving an empty file", repo), issue(12, "Add an export button", "example-org/website")],
		branches: [
			branch(repo, "main", "Fix the login redirect", "success"),
			branch("example-org/core", "main", "Bump the build tools", "failure"),
			branch("example-org/website", "main", "Update the pricing table", "pending"),
			branch("example-org/docs", "main", "Typos", "none", false),
		],
		inbox: [
			note(1, "Improve the startup time", "example-org/core", "PullRequest", "review_requested"),
			note(2, "Crash when saving an empty file", repo, "Issue", "mention"),
			note(3, "Version 1.4.0", repo, "Release", "subscribed"),
			note(4, "Build failed on main", "example-org/core", "CheckSuite", "ci_activity"),
		],
		activity,
		mine: 4,
		failing: 1,
		to_review: 2,
		assigned: 2,
		red: 1,
		streak: 5,
		contributions_today: activity.today,
		unread: 4,
		unread_more: false,
		stars: [
			{ repo, stars: 1284, today: 6, error: null },
			{ repo: "example-org/core", stars: 342, today: 0, error: null },
			{ repo: "example-org/new-thing", stars: null, today: null, error: "missing" },
		],
		star_defaults: [repo, "example-org/core", "example-org/new-thing"],
		repos: feeds,
	};
	const longTitle = "An extremely long pull request title that goes well past sixty characters in total and keeps going";
	const unbroken = "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_word_title";
	const lots = <P>(n: number, make: (i: number) => P) => Array.from({ length: n }, (_, i) => make(i));
	const long = {
		...state,
		prs: lots(32, (i) =>
			pr(
				100 + i,
				i === 0 ? longTitle : i === 1 ? unbroken : `Pull request number ${i}`,
				i % 2 ? "example-org/a-repository-with-a-very-long-name" : repo,
				["success", "failure", "pending", "none"][i % 4],
				["approved", "changes", "required", "none"][i % 4],
				{ draft: i % 5 === 4 }
			)
		),
		review_requests: lots(32, (i) =>
			ask(200 + i, i === 0 ? longTitle : `Review request ${i}`, "example-org/core", i === 1 ? "an-author-with-an-extremely-long-login-name" : "river-dev")
		),
		issues: lots(32, (i) => issue(300 + i, i === 0 ? longTitle : `Assigned issue ${i}`, repo)),
		branches: lots(32, (i) =>
			branch(
				`example-org/repository-${i}`,
				i === 0 ? "feature/a-very-long-branch-name-that-keeps-on-going-forever" : "main",
				i === 1 ? unbroken : `Commit message ${i}`,
				["success", "failure", "pending", "none"][i % 4]
			)
		),
		inbox: lots(32, (i) =>
			note(
				400 + i,
				i === 0 ? longTitle : `Notification ${i}`,
				"example-org/core",
				["PullRequest", "Issue", "Release", "CheckSuite", "Discussion"][i % 5],
				["review_requested", "mention", "subscribed", "ci_activity"][i % 4]
			)
		),
		mine: 9999,
		failing: 8,
		to_review: 1234,
		assigned: 5678,
		red: 8,
		unread: 99,
		unread_more: true,
		stars: lots(30, (i) => ({
			repo: i === 0 ? "example-org/a-repository-with-an-extremely-long-name-for-testing" : `example-org/project-${i}`,
			stars: 1234567 + i * 1000,
			today: i % 3 ? 1234 : 0,
			error: null,
		})),
		star_defaults: null,
		repos: Object.fromEntries(
			Object.entries(feeds).map(([k, v]) => [
				k,
				{
					items: lots(30, (i) => ({
						...v.items[i % v.items.length],
						id: `${k}/${i}`,
						title: i === 0 ? longTitle : `${v.items[i % v.items.length].title} ${i}`,
						detail: i === 1 ? unbroken : v.items[i % v.items.length].detail,
					})),
					error: false,
				},
			])
		),
	};
	const blank = {
		connected: false,
		prs: [],
		review_requests: [],
		issues: [],
		branches: [],
		inbox: [],
		activity: null,
		mine: 0,
		failing: 0,
		to_review: 0,
		assigned: 0,
		red: 0,
		streak: null,
		contributions_today: null,
		unread: null,
		unread_more: false,
		stars: [{ repo, stars: null, today: null, error: null }],
		star_defaults: [repo],
		repos: {},
	};
	return {
		state: { github: state },
		long: { github: long },
		empty: { github: blank },
		routes: {
			"/p/github/repos": [
				{ value: repo, label: repo, icon: "branch" },
				{ value: "example-org/core", label: "example-org/core", icon: "lock" },
			],
		},
		widgets: {
			"github.stars": {},
			"github.repository": { repository: repo, feed: "actions" },
			"github.ci": { repos: [] },
			"github.prs": { show: "all" },
			"github.inbox": {},
			"github.activity": {},
		},
	};
};
export default make;
