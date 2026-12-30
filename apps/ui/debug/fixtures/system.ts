import type { MakeFixture } from "../fixture";
const make: MakeFixture = () => {
	const gpu = (i: number, name: string) => ({
		name,
		gpu: 35 + i * 30,
		vram_used: 6.4 + i * 2,
		vram_total: i ? 8 : 16,
		vram: Math.round(((6.4 + i * 2) / (i ? 8 : 16)) * 100),
		gpu_temp: 58 + i * 12,
		gpu_fan: 40 + i * 25,
		gpu_watts: i ? 96.5 : 241.3,
		gpu_watts_max: i ? 165 : 320,
		gpu_mhz: i ? 2250 : 2610,
	});
	const apps = (long: boolean) => {
		const names = long
			? [`${"Supercalifragilisticexpialidocious".repeat(2)}.exe`, "A very long helper process name that never ends.exe", "chrome.exe", "obs64.exe", "Code.exe"]
			: ["obs64.exe", "chrome.exe", "Code.exe", "Discord.exe", "Spotify.exe", "explorer.exe", "dwm.exe", "steamwebhelper.exe", "MsMpEng.exe", "python.exe"];
		return names.map((name, i) => ({
			name,
			cpu: [18.4, 9.2, 6, 3.1, 1.8, 1.2, 0.9, 0.6, 0.4, 0.2][i % 10],
			ram_mb: [612, 3480, 1290, 702, 410, 188, 260, 940, 310, 96][i % 10],
			count: [1, 34, 12, 6, 4, 1, 1, 9, 1, 2][i % 10],
		}));
	};
	const cores = (n: number) => Array.from({ length: n }, (_, i) => [12, 64, 8, 91, 33, 5, 47, 22, 18, 76, 9, 3, 55, 14, 29, 40][i % 16]);
	const nics = (n: number, long: boolean) =>
		Object.fromEntries(
			Array.from({ length: n }, (_, i) => {
				const name = long
					? `Ethernet adapter with an extremely long connection name ${"Verylongunbrokenword".repeat(3)} ${i}`
					: ["Ethernet", "Wi-Fi", "Tailscale", "vEthernet (WSL)", "Loopback"][i % 5] + (i > 4 ? ` ${i}` : "");
				return [`nic${i}`, { name, down: 120.5 / (i + 1), up: 18.2 / (i + 1) }];
			})
		);
	const drives = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => ({
			name: i === 0 ? "C:" : long ? `${String.fromCharCode(68 + (i % 20))}:${"Verylongvolumelabel".repeat(3)}${i}` : `${String.fromCharCode(68 + i)}:`,
			percent: i === 0 ? 91 : 20 + ((i * 17) % 70),
			used: i === 0 ? 910 : 200 + i * 40,
			total: i === 0 ? 1000 : 2000,
			system: i === 0,
		}));
	const build = (d: ReturnType<typeof drives>, g: ReturnType<typeof gpu>[], n: ReturnType<typeof nics>, batteries: number, long = false) => ({
		system: {
			cpu: 37,
			ram: 62,
			ram_used: 19.8,
			ram_total: 32,
			disk: d[0].percent,
			net_down: 245.3,
			net_up: 32.1,
			disks: d,
			drive: Object.fromEntries(d.map((x) => [x.name.replace(/\W/g, "").toLowerCase() || "root", { percent: x.percent, used: x.used, total: x.total }])),
			nic: n,
			swap: 18,
			processes: 312,
			cores: 16,
			uptime: "3 h 42 min",
			cpu_temp: 61,
			fan_rpm: 1480,
			uptime_seconds: 13320,
			top_cpu: apps(long),
			top_ram: [...apps(long)].sort((a, b) => b.ram_mb - a.ram_mb),
			cores_load: cores(long ? 64 : 16),
			core_max: 91,
			cpu_mhz: 4380,
			cpu_mhz_max: 5700,
			cpu_watts: 87.6,
			disk_read: 212.4,
			disk_write: 38.9,
			pc_battery: 64,
			on_battery: true,
			pc_battery_seconds: 9240,
			...g[0],
			gpus: g,
			card: Object.fromEntries(g.map((x, i) => [String(i + 1), x])),
			profile_launches: [],
		},
		battery: {
			list: Array.from({ length: batteries }, (_, i) => ({
				name: ["Keyboard", "Mouse", "Headset", "Controller"][i % 4] + (i > 3 ? ` ${i}` : ""),
				level: [88, 15, 52, 100][i % 4],
				charging: i % 4 === 3,
				offline: i % 5 === 4,
				icon: "battery",
				kind: ["keyboard", "mouse", "headphones", "gamepad", "earbuds", "watch", "smartphone", "speaker", "tablet", "pen", "computer", "unknown"][i],
			})),
		},
	});
	return {
		state: build(drives(3, false), [gpu(0, "NVIDIA GeForce RTX 4080"), gpu(1, "AMD Radeon RX 7600")], nics(3, false), 4),
		long: {
			...build(
				drives(20, true),
				[gpu(0, "NVIDIA GeForce RTX 4090 Super Founders Edition with an exceptionally long marketing name"), gpu(1, "AMD Radeon"), gpu(2, "Intel Arc")],
				nics(12, true),
				12,
				true
			),
		},
		empty: {
			system: {
				cpu: 0,
				ram: 0,
				ram_used: 0,
				ram_total: 0,
				disk: 0,
				net_down: 0,
				net_up: 0,
				disks: [],
				drive: {},
				nic: {},
				swap: 0,
				processes: 0,
				cores: 1,
				uptime: "",
				profile_launches: [],
			},
			battery: { list: [] },
		},
		routes: {},
		widgets: {
			rings: { metrics: ["cpu", "ram", "gpu", "vram", "disk"] },
			"system.stats": { metrics: ["cpu", "ram", "core_max", "cpu_mhz", "gpu_watts", "disk_io"] },
			"system.top": { sort: "cpu", rows: 6 },
			"system.cores": {},
		},
	};
};
export default make;
