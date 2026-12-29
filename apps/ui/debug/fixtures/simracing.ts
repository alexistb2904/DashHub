import type { MakeFixture } from "../fixture";

const CIRCUIT = [
	[0, 0],
	[0, -420],
	[30, -640],
	[150, -700],
	[260, -620],
	[270, -480],
	[400, -400],
	[560, -470],
	[700, -430],
	[740, -300],
	[640, -190],
	[460, -180],
	[430, -80],
	[560, 10],
	[700, 60],
	[690, 190],
	[540, 240],
	[330, 210],
	[170, 280],
	[40, 220],
];
const STEPS = 12;

function outline(closed: boolean) {
	const n = CIRCUIT.length,
		points: number[][] = [],
		total = (closed ? n : n - 1) * STEPS;
	for (let i = 0; i < total; i++) {
		const at = Math.floor(i / STEPS),
			k = (i % STEPS) / STEPS;
		const [a, b, c, d] = [-1, 0, 1, 2].map((j) => CIRCUIT[closed ? (at + j + n) % n : Math.min(Math.max(at + j, 0), n - 1)]);
		const mix = (j: number) => 0.5 * (2 * b[j] + (c[j] - a[j]) * k + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * k * k + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * k ** 3);
		points.push([Math.round(mix(0)), Math.round(mix(1)), Math.round((i / total) * 1e4) / 1e4]);
	}
	const xs = points.map((p) => p[0]),
		ys = points.map((p) => p[1]);
	const [left, top] = [Math.min(...xs), Math.min(...ys)];
	return { points, box: [left, top, Math.max(...xs) - left, Math.max(...ys) - top], path: `M${points.map((p) => `${p[0]} ${p[1]}`).join("L")}${closed ? "Z" : ""}` };
}

const NAMES = ["Marlow", "Okafor", "Lindqvist", "Rossi", "Tanaka", "Duarte", "Weber", "Novak", "Moreau", "Silva", "Larsen", "Costa"];

function field(count: number, me: number, spot: number, long = false) {
	const line = outline(true).points;
	const list = Array.from({ length: count }, (_, i) => {
		const at = (spot + (me - i) * (long ? 0.013 : 0.02) + (i % 3) * 0.004 + 1) % 1,
			gt4 = i > count * 0.7;
		return {
			id: i,
			me: i === me || undefined,
			number: String(7 + i * 4),
			driver: long ? `Maximiliana ${NAMES[i % 12]}-Featherstonehaugh ${i}` : `${NAMES[i % 12][0]}. ${NAMES[(i + 3) % 12]}`,
			short: NAMES[(i + 3) % 12].slice(0, 3).toUpperCase(),
			class: gt4 ? "GT4" : "GT3",
			color: gt4 ? "#4a90ff" : "#ff9a3d",
			position: i + 1,
			class_position: gt4 ? i - Math.floor(count * 0.7) : i + 1,
			lap: 9,
			laps_ahead: i === 0 ? 1 : i === count - 1 ? -1 : 0,
			spot: at,
			gap: i === me ? undefined : Math.round((me - i) * 19 + (i % 3) * 4) / 10,
			metres: Math.round((me - i) * 70),
			pit: i === me + 2 || undefined,
			to_leader: i && i < count - 1 ? Math.round(i * 19 + (i % 3) * 4) / 10 : undefined,
			laps_down: i === count - 1 ? 1 : undefined,
			last: 92.4 + ((i * 7) % 11) / 10,
			best: 91.9 + ((i * 5) % 9) / 10,
		};
	});
	return {
		simracing_cars: {
			me,
			list,
			classes: [
				{ name: "GT3", color: "#ff9a3d", count: Math.ceil(count * 0.7) },
				{ name: "GT4", color: "#4a90ff", count: Math.floor(count * 0.3) },
			],
			hint: null,
		},
		simracing_spots: { me, heading: 58, cars: list.map((c) => [c.id, ...line[Math.floor(c.spot * line.length)].slice(0, 2), c.spot]) },
	};
}

// To look at one design: ?only=simracing.map&design=ring&who=class
const OPTIONS = ["design", "dial", "big", "who", "label", "up", "paint"];

const make: MakeFixture = () => {
	const asked = new URLSearchParams(location.search);
	const options = Object.fromEntries(OPTIONS.filter((key) => asked.has(key)).map((key) => [key, asked.get(key)]));
	const wheel = (temp: number, pressure: number, wear: number, brake: number, lean = 6) => ({
		temp,
		inner: temp + lean,
		middle: temp + 1,
		outer: temp - lean,
		surface: null,
		pressure,
		wear,
		brake,
		heat: null,
	});
	const wheels = [wheel(86, 26.8, 31, 512), wheel(91, 27.1, 36, 530), wheel(108, 28.4, 62, 402), wheel(63, 25.1, 28, 388)];
	const times = [93.412, 92.87, 92.655, 97.301, 92.498, 92.71, 92.366, 92.904];
	const laps = times.map((time, i) => [i + 1, time, i === 3 ? 0 : 1, i === 0 ? "out" : null]);
	const track = {
		id: "demo",
		name: "Demo circuit",
		layout: "Grand Prix",
		length: 3700,
		closed: true,
		source: "file",
		learning: null,
		...outline(true),
		sectors: [0, 0.34, 0.68],
		corners: [
			["First hairpin", 0.17, 0.2],
			["Old bridge", 0.5, 0.54],
			["The bowl", 0.72, 0.76],
		],
	};
	const units = { unit: "kmh", temp: "c", pressure: "psi", volume: "l" };
	return {
		state: {
			simracing: {
				on: true,
				status: "driving",
				demo: false,
				...units,
				game: "acc",
				title: "Assetto Corsa Competizione",
				session: "race",
				car: "Porsche 992 GT3 R",
				car_id: "porsche_992_gt3_r",
				car_class: "GT3",
				track: "Demo circuit",
				position: 4,
				cars: 22,
				class_position: 4,
				class_cars: 16,
				lap: 9,
				laps: 27,
				time_left: 2843,
				driver_time_left: 1984,
				last: 92.904,
				best: 92.366,
				gap: 1.3,
				sectors: 3,
			},
			simracing_live: {
				gear: "5",
				speed: 217,
				rpm: 7120,
				lights: 11,
				shift: false,
				time: 47.6,
				delta: -0.18,
				delta_last: 0.32,
				predicted: 92.19,
				spot: 0.52,
				throttle: 100,
				brake: 0,
			},
			simracing_car: { max_rpm: 8500, shift_rpm: 8050, tc: 4, abs: 3, map: 2, bias: 54.2, water: 88, oil: 101 },
			simracing_tyres: { compound: "dry", age: 9, wheels, cold: 70, hot: 100, low: 26, high: 27.3 },
			simracing_fuel: { level: 41.6, unit: "L", percent: 38, per_lap: 2.72, laps: 15.3, margin: -2.7, to_finish: 49.1, add: 10.2, battery: null },
			simracing_laps: laps,
			simracing_sectors: {
				number: 2,
				now: [{ time: 31.204, mark: "best" }],
				last: [
					{ time: 31.512, mark: "slow" },
					{ time: 30.871, mark: "own" },
					{ time: 30.521, mark: "best" },
				],
				best: [31.204, 30.871, 30.521],
				ideal: 92.596,
			},
			simracing_stints: [
				{ n: 1, laps: 28, time: 2650, best: 92.61, average: 93.204 },
				{ n: 2, laps: 27, time: 2544, best: 92.41, average: 92.982 },
				{ n: 3, laps: 8, time: 755, best: 92.366, average: 92.811 },
			],
			simracing_track: track,
			...field(22, 3, 0.52),
		},
		long: {
			simracing: {
				on: true,
				status: "driving",
				unit: "mph",
				temp: "f",
				pressure: "bar",
				volume: "gal",
				game: "acc",
				title: "Assetto Corsa Competizione",
				session: "race",
				car: "x",
				position: 58,
				cars: 60,
				class_position: 58,
				class_cars: 60,
				lap: 188,
				laps: 200,
				last: 1234.904,
				best: 1192.366,
				gap: 128.4,
				flag: "vsc",
				pit: "lane",
				sectors: 3,
				time_left: 80343,
				driver_time_left: 14000,
			},
			simracing_live: { gear: "10", speed: 248, rpm: 18990, lights: 15, shift: true, time: 1247.6, delta: 12.18, spot: 0.52 },
			simracing_car: { max_rpm: 19000, shift_rpm: 18400, tc: 11, tc_cut: 12, abs: 11, map: 12, bias: 64.2 },
			simracing_tyres: {
				compound: "intermediate_street_90s_compound",
				age: 120,
				stop: true,
				cold: 158,
				hot: 212,
				low: 1.79,
				high: 1.88,
				wheels: wheels.map((w) => ({ ...w, temp: 226, inner: 236, middle: 226, outer: 216, pressure: 1.92, wear: 100, brake: 1450 })),
			},
			simracing_fuel: { level: 15.3, unit: "gal", percent: 12, per_lap: 12.72, laps: 1.2, margin: -10.4, to_finish: 152.6, add: 137.3, battery: 100 },
			simracing_laps: Array.from({ length: 30 }, (_, i) => [i + 159, 1192.366 + ((i * 7) % 11) * 3.127, 1, null]),
			simracing_sectors: {
				now: [
					{ time: 401.204, mark: "slow" },
					{ time: 412.204, mark: "own" },
				],
				last: [
					{ time: 401.512, mark: "slow" },
					{ time: 380.871, mark: "own" },
					{ time: 410.521, mark: "best" },
				],
				ideal: 1188.596,
			},
			simracing_stints: Array.from({ length: 20 }, (_, i) => ({ n: i + 1, laps: 9, time: 11650, best: 1192.61, average: 1213.204 })),
			simracing_track: { ...track, name: "Autodromo Internazionale Enzo e Dino Ferrari", layout: "Grand Prix with the old chicane" },
			...field(60, 57, 0.52, true),
		},
		empty: {
			simracing: { on: false, status: "off", ...units, problem: "f1_format" },
			simracing_live: {},
			simracing_car: {},
			simracing_tyres: {},
			simracing_fuel: {},
			simracing_laps: [],
			simracing_stints: [],
			simracing_sectors: {},
			simracing_cars: {},
			simracing_spots: {},
			simracing_track: {},
		},
		routes: { "/p/simracing/setup": { ip: "127.0.0.1", port: 20777, windows: true }, "/p/simracing/values": [{ value: "simracing_fuel.per_lap", label: "Fuel per lap" }] },
		widgets: Object.fromEntries(["dash", "map", "relative", "radar", "flag", "tyres", "fuel", "sectors", "laps", "stint"].map((name) => [`simracing.${name}`, options])),
	};
};
export default make;
