import type { MakeFixture } from "../fixture";
const blank = {
	progress: null,
	file: null,
	elapsed: null,
	remaining: null,
	layer: null,
	layers: null,
	nozzle: null,
	nozzle_target: null,
	bed: null,
	bed_target: null,
	message: null,
};
const row = (slot: number, name: string, type: string, o: Record<string, unknown>) => ({
	slot,
	name,
	type,
	online: true,
	problem: null,
	state: "idle",
	eta: null,
	...blank,
	...o,
});
const rows = (T: number) => [
	row(1, "Voron 2.4", "klipper", {
		state: "printing",
		progress: 0.42,
		file: "benchy_0.2mm_PLA.gcode",
		elapsed: 3100,
		remaining: 4200,
		eta: T + 4200,
		layer: 84,
		layers: 200,
		nozzle: 214.6,
		nozzle_target: 215,
		bed: 59.8,
		bed_target: 60,
	}),
	row(2, "Prusa MK4", "octoprint", {
		state: "paused",
		progress: 0.77,
		file: "bracket.gcode",
		elapsed: 5000,
		remaining: 1500,
		layer: 150,
		layers: 195,
		nozzle: 190,
		nozzle_target: 215,
		bed: 60,
		bed_target: 60,
	}),
	row(3, "Bambu A1", "bambu", { state: "finished", progress: 1, file: "gear.3mf", elapsed: 7200, remaining: 0, nozzle: 30, nozzle_target: 0, bed: 28, bed_target: 0 }),
	row(4, "Ender 3", "octoprint", {
		state: "error",
		progress: 0.1,
		file: "vase.gcode",
		nozzle: 120,
		nozzle_target: 200,
		bed: 55,
		bed_target: 60,
		message: "Thermal runaway detected on the heater bed",
	}),
];
const make: MakeFixture = (T) => {
	const list = rows(T);
	return {
		state: { printers: { count: 4, online: 4, printing: 1, any_printing: true, list } },
		long: {
			printers: {
				count: 8,
				online: 8,
				printing: 8,
				any_printing: true,
				list: Array.from({ length: 8 }, (_, i) =>
					row(i + 1, `Printer with a very long name number ${i + 1} Supercalifragilisticexpialidocious`, "klipper", {
						state: "printing",
						progress: (i + 1) / 9,
						file: `an_extremely_long_file_name_for_the_stress_test_${i}_Supercalifragilisticexpialidocious.gcode`,
						elapsed: 90000,
						remaining: 99999 * (i + 1),
						eta: T + 99999 * (i + 1),
						layer: 1000 + i,
						layers: 99999,
						nozzle: 215.4,
						nozzle_target: 215,
						bed: 60.1,
						bed_target: 60,
					})
				),
			},
		},
		empty: {
			printers: {
				count: 2,
				online: 0,
				printing: 0,
				any_printing: false,
				list: [row(1, "Voron 2.4", "klipper", { online: false, problem: "unreachable" }), row(2, "Prusa MK4", "octoprint", { online: false, problem: "auth" })],
			},
		},
		routes: {},
		widgets: { "printers.status": { printer: "", file: true, temps: true, expand: true } },
	};
};
export default make;
