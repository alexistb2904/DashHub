import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => ({
	state: {
		push: {
			build: {
				title: "Nightly build",
				icon: "check",
				value: 87,
				unit: "%",
				sub: "Last run passed, 412 tests",
				progress: 0.87,
				level: "info",
				at: T - 300,
				series: [60, 64, 70, 66, 72, 80, 78, 85, 83, 87],
				items: [
					{ label: "Unit tests", value: 412, level: "info" },
					{ label: "Lint warnings", value: 3, level: "warn" },
					{ label: "Deploy", value: "failed", level: "error" },
					{ label: "Cache", value: true },
				],
			},
		},
	},
	long: {
		push: {
			build: {
				title: "A very long title for the pushed value widget Supercalifragilisticexpialidocious",
				icon: "alert",
				value: "9876543210123",
				unit: "requests per second",
				sub: "An extremely long subtitle that keeps going and going ".repeat(4),
				progress: 1,
				level: "warn",
				at: T - 90000,
				series: Array.from({ length: 60 }, (_, i) => 1000000 + Math.sin(i / 4) * 500000),
				items: Array.from({ length: 35 }, (_, i) => ({
					label: `A long list item label number ${i + 1} Supercalifragilisticexpialidocious`,
					value: i * 123456,
					level: i % 5 === 0 ? "warn" : "info",
				})),
			},
		},
	},
	empty: { push: {} },
	routes: { "/p/push/keys": [{ value: "build", label: "build" }] },
	widgets: { "push.value": { key: "build", style: "value", stale: true } },
});
export default make;
