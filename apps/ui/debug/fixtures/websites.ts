import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const sites = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => {
			const down = i % 7 === 2;
			const failing = i % 7 === 4;
			return {
				id: `site${i}`,
				name: long
					? `Marketing site ${"averylongunbrokensitenamewithoutspaces".repeat(2)} ${i}`
					: ["Main site", "Blog", "API", "Docs", "Shop", "Status", "Admin"][i % 7] + (i > 6 ? ` ${i}` : ""),
				host: long ? `very-long-subdomain-name-for-testing.example-organisation-with-long-name.example.com` : `site${i}.example.com`,
				up: i % 7 === 6 ? null : !down,
				failing,
				status: down ? 503 : i % 7 === 6 ? null : 200,
				ms: down || i % 7 === 6 ? null : 40 + i * 13,
				since: T - 3600 * (i + 1),
				reason: down ? "Connection refused by the remote host after three attempts" : null,
				cert_days: i % 5 === 3 ? 6 : 60 + i,
				history: Array.from({ length: 30 }, (_, k) => ((k * 7 + i) % 11 === 0 && down ? null : 40 + ((k * 13 + i * 5) % 90))),
			};
		});
	const build = (s: ReturnType<typeof sites>) => ({
		websites: {
			sites: s,
			total: s.length,
			up: s.filter((x) => x.up === true).length,
			down: s.filter((x) => x.up === false).length,
			all_up: s.every((x) => x.up !== false),
			checked: T - 20,
		},
	});
	return {
		state: build(sites(7, false)),
		long: build(sites(30, true)),
		empty: { websites: { sites: [], total: 0, up: 0, down: 0, all_up: false, checked: 0 } },
		routes: {
			"/p/websites/sites": [{ value: "", label: "Sites" }, ...sites(7, false).map((s) => ({ value: s.id, label: s.name }))],
		},
		widgets: { "websites.status": {} },
	};
};
export default make;
