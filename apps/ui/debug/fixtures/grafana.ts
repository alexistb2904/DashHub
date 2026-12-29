import type { MakeFixture } from "../fixture";
const LONG = "An alert rule with a very long name that never seems to end, Supercalifragilisticexpialidocious";
const make: MakeFixture = (T) => {
	const to = T * 1000,
		from = to - 6 * 3600e3;
	const times = Array.from({ length: 73 }, (_, i) => from + i * 300e3);
	const wave = (base: number, size: number, by: number) => times.map((_, i) => Math.round((base + size * Math.sin(i / by) + (size / 3) * Math.sin(i * 1.7)) * 100) / 100);
	const alert = (id: string, name: string, summary: string, ago: number) => ({ id, name, summary, severity: "critical", folder: "Home lab", since: T - ago });
	const some = [alert("a1", "Disk almost full", "backup is at 93 %", 720), alert("a2", "Router offline", "No answer for 5 minutes", 5400)];
	const cell = (id: number, title: string, kind: string, x: number, y: number, w: number, h: number) => ({ id, title, kind, x, y, w, h });
	const rule = (id: string, name: string, state: string) => ({ id, name, state, folder: "Home lab", since: state === "firing" ? T - 720 : null });
	return {
		state: { grafana: { connected: true, problem: "", alerts: some, firing: 2 } },
		long: { grafana: { connected: true, problem: "", alerts: Array.from({ length: 30 }, (_, i) => alert(`l${i}`, LONG, LONG, i * 4000)), firing: 30 } },
		empty: { grafana: { connected: false, problem: "setup", alerts: [], firing: 0 } },
		routes: {
			"/p/grafana/dashboards": [{ value: "homelab1", label: "Home server", icon: "chart", group: "Home lab" }],
			"/p/grafana/panels": [{ value: "1", label: "CPU", icon: "chart" }],
			"/p/grafana/variables": [{ value: "host=nas", label: "nas", group: "host" }],
			"/p/grafana/dashboard": {
				title: "Home server",
				sections: [
					{ title: "", closed: false, panels: [cell(1, "CPU", "lines", 0, 0, 12, 8), cell(2, "Memory", "lines", 12, 0, 12, 8)] },
					{ title: "Network", closed: false, panels: [cell(3, "Traffic", "lines", 0, 0, 24, 8)] },
				],
			},
			"/p/grafana/readings": [{ value: "nas", label: "nas", icon: "pulse" }],
			"/p/grafana/value": { title: "CPU", item: { name: "nas", value: 36.05, unit: "percent", color: "#73BF69", trend: wave(42, 12, 6) } },
			"/p/grafana/rulelist": [{ value: "r1", label: "Disk almost full", icon: "alert", group: "Home lab" }],
			"/p/grafana/rules": {
				rules: [
					rule("r1", "Disk almost full", "firing"),
					rule("r2", "Backup finished", "error"),
					rule("r3", "CPU too hot", "pending"),
					rule("r4", "Energy meter", "nodata"),
					rule("r5", "Router reachable", "ok"),
					rule("r6", "Old rule", "paused"),
				],
			},
			"/p/grafana/panel": {
				title: "CPU",
				kind: "lines",
				from,
				to,
				times: [times],
				legend: true,
				more: 0,
				empty: false,
				skipped: [],
				warning: "",
				series: [
					{ name: "nas", unit: "percent", color: "#73BF69", t: 0, v: wave(42, 12, 6), fill: 15, min: 0, max: 100 },
					{ name: "router", unit: "percent", color: "#F2CC0C", t: 0, v: wave(18, 6, 9), fill: 15, min: 0, max: 100 },
				],
			},
		},
		widgets: {
			"grafana.dashboard": { dashboard: "homelab1" },
			"grafana.panel": { dashboard: "homelab1", panel: "1" },
			"grafana.value": { dashboard: "homelab1", panel: "1", reading: "nas" },
		},
	};
};
export default make;
