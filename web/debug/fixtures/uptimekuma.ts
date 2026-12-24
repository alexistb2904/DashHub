import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const kinds = ["up", "up", "down", "up", "pending", "maintenance", "up", "unknown"];
	const monitors = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => {
			const status = kinds[i % kinds.length];
			return {
				id: i + 1,
				name: long
					? `Production API gateway ${"extraordinarilylongmonitorname".repeat(3)} ${i}`
					: ["Website", "API", "Database", "Mail", "CDN", "Auth", "Docs", "Status"][i % 8] + (i > 7 ? ` ${i}` : ""),
				group: i % 2 ? "Backend" : "Frontend",
				status,
				ping: status === "up" ? 20 + i * 7 : null,
				uptime: status === "down" ? 87.35 : i % 4 === 0 ? 100 : 99.62,
				since: T - 3600 * (i + 1),
				history: Array.from({ length: 30 }, (_, k) =>
					status === "down" && k > 24 ? "down" : k === 11 && i % 3 === 0 ? "pending" : status === "up" || k < 25 ? "up" : status
				),
			};
		});
	const build = (m: ReturnType<typeof monitors>, title: string) => {
		const down = m.filter((x) => x.status === "down").length;
		return {
			uptimekuma: {
				connected: true,
				problem: "",
				title,
				monitors: m,
				total: m.length,
				up: m.filter((x) => x.status === "up").length,
				down,
				all_up: down === 0,
			},
		};
	};
	return {
		state: build(monitors(8, false), "Example Status"),
		long: build(monitors(30, true), "The Extremely Long Public Status Page Title Of A Very Large Organisation"),
		empty: { uptimekuma: { connected: false, problem: "off", title: "", monitors: [], total: 0, up: 0, down: 0, all_up: false } },
		routes: {},
		widgets: { "uptimekuma.status": {} },
	};
};
export default make;
