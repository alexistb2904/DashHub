import type { MakeFixture } from "../fixture";
const T4 = 4e12;
const disk = (name: string, temp: number | null, o: Record<string, unknown> = {}) => ({
	name,
	model: "WDC WD80EFAX",
	kind: "hdd",
	size: 8001563222016,
	temp,
	state: "ok",
	volume: "Volume 1",
	...o,
});
const volume = (id: string, name: string, used: number, total: number, o: Record<string, unknown> = {}) => ({
	id,
	name,
	state: "ok",
	used,
	total,
	pct: Math.round((used / total) * 1000) / 10,
	detail: "SHR",
	job: "",
	progress: null,
	...o,
});
const unit = (slot: string, name: string, type: string, o: Record<string, unknown> = {}) => ({
	slot,
	name,
	type,
	model: "",
	version: "",
	base: 1024,
	online: true,
	problem: "",
	ready: true,
	health: "ok",
	cpu: 12,
	mem: 41,
	temp: 43,
	down: 12_000_000,
	up: 1_100_000,
	boot: null,
	used: 9.1 * T4,
	total: 10.6 * T4,
	pct: 85.8,
	...o,
});
const sum = (list: ReturnType<typeof unit>[]) => {
	const trouble = list.filter((u) => u.online && u.health !== "ok").length;
	return { count: list.length, online: list.filter((u) => u.online).length, trouble, ok: !trouble, list };
};
const none = { volumes: [], disks: [], alerts: [], apps: [] };
const make: MakeFixture = (T) => ({
	state: {
		nas: sum([unit("1", "DS920+", "synology", { model: "DS920+", version: "DSM 7.2.2-72806", boot: T - 86400 * 41, health: "warn" })]),
		nas_storage: {
			"1": {
				volumes: [volume("volume_1", "Volume 1", 32.1e12, 38.4e12), volume("volume_2", "Volume 2", 3.8e12, 4e12, { detail: "RAID 1" })],
				disks: [
					disk("Drive 1", 39),
					disk("Drive 2", 41),
					disk("Drive 3", 57),
					disk("Drive 4", 38),
					disk("M.2 Drive 1", 48, { kind: "nvme", model: "Samsung SSD 970 EVO", size: 5e11, volume: "" }),
				],
				alerts: [
					{ level: "warn", kind: "full", name: "Volume 2", n: 95 },
					{ level: "warn", kind: "hot", name: "Drive 3", n: 57 },
				],
				apps: [],
			},
		},
	},
	long: {
		nas: sum([
			unit("1", "Synology in the basement with a very long name Supercalifragilistic", "synology", {
				model: "DS1823xs+",
				version: "DSM 7.2.2-72806 Update 3",
				health: "bad",
				boot: T - 86400 * 400,
				cpu: 100,
				mem: 100,
				temp: 61,
				down: 1_100_000_000,
				up: 990_000_000,
			}),
			unit("2", "truenas", "truenas", { version: "25.10.1", boot: T - 7200, base: 1024, used: 88e12, total: 140e12, pct: 62.8 }),
			unit("3", "Tower", "unraid", { version: "Unraid 7.2.0", base: 1000, boot: T - 300, health: "warn" }),
			unit("4", "Old NAS", "synology", { online: false, problem: "off", ready: false, cpu: null, mem: null, temp: null, down: null, up: null, used: 0, total: 0, pct: null }),
		]),
		nas_storage: {
			"1": {
				volumes: Array.from({ length: 9 }, (_, i) =>
					volume(`volume_${i}`, `Volume ${i + 1}`, 1e13 + i * 3e12, 4e13, { state: i === 5 ? "degraded" : "ok", detail: "RAID 6 WITH A NAME" })
				),
				disks: Array.from({ length: 24 }, (_, i) => disk(`Drive ${i + 1} (DX517-2)`, 35 + i, { state: i === 7 ? "failed" : i === 12 ? "check" : "ok" })),
				alerts: [
					{ level: "bad", kind: "volume_degraded", name: "Volume 6" },
					{ level: "bad", kind: "disk_failed", name: "Drive 8 (DX517-2)" },
					{ level: "warn", kind: "hot", name: "Drive 24 (DX517-2)", n: 58 },
				],
				apps: [],
			},
			"2": {
				volumes: [
					volume("tank", "tank", 88e12, 140e12, { detail: "RAIDZ2", job: "scrub", progress: 43 }),
					volume("a", "a_pool_with_quite_a_long_name", 2e11, 9e11, { detail: "MIRROR", state: "working", job: "repair", progress: 7 }),
				],
				disks: Array.from({ length: 12 }, (_, i) => disk(`nvme${i}n1`, 50, { kind: "nvme" })),
				alerts: [],
				apps: Array.from({ length: 30 }, (_, i) => ({ name: `an-app-with-a-long-name-${i}`, state: ["up", "up", "up", "off", "busy", "bad"][i % 6] })),
			},
			"3": {
				volumes: [volume("array", "Array", 6e13, 8e13, { detail: "", job: "parity", progress: 12 }), volume("cache", "cache", 4e11, 1e12, { detail: "" })],
				disks: ["parity", "disk1", "disk2", "disk3", "cache"].map((n, i) => disk(n, i === 2 ? null : 33, { model: "" })),
				alerts: [
					{
						level: "warn",
						kind: "own",
						name: "",
						text: "Warning [TOWER] - array health report [FAIL], a message the server wrote itself and that is far too long for a tile",
					},
				],
				apps: [
					{ name: "plex", state: "up" },
					{ name: "jellyfin", state: "off" },
				],
			},
			"4": none,
		},
	},
	empty: {
		nas: sum([unit("1", "DS920+", "synology", { online: false, problem: "off", ready: false, cpu: null, mem: null, temp: null, used: 0, total: 0, pct: null })]),
		nas_storage: { "1": none },
	},
	routes: {
		"/p/nas/units": [
			{ value: "", label: "Every NAS", icon: "disk" },
			{ value: "1", label: "DS920+", icon: "synology" },
		],
		"/p/nas/found": [{ value: "192.168.1.20", label: "DS920 (192.168.1.20)", icon: "synology" }],
	},
	widgets: { "nas.overview": { unit: "", expand: true }, "nas.volumes": { unit: "", expand: true }, "nas.disks": { unit: "", expand: true } },
});
export default make;
