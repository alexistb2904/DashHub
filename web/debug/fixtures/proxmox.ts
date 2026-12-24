import type { MakeFixture } from "../fixture";
const G = 2 ** 30;
const guest = (id: number, name: string, kind: string, status: string, cpu: number | null, mem: number | null, maxmem: number) => ({
	id: String(id),
	name,
	node: "pve1",
	kind,
	status,
	cpu,
	cpus: 4,
	mem,
	maxmem,
	uptime: status === "running" ? 86400 : null,
});
const sum = (guests: { status: string }[]) => {
	const running = guests.filter((g) => g.status === "running").length;
	return { connected: true, problem: "", guests, total: guests.length, running, stopped: guests.length - running };
};
const make: MakeFixture = () => ({
	state: {
		proxmox: sum([
			guest(100, "docker-host", "qemu", "running", 12.4, 3.2 * G, 8 * G),
			guest(101, "pihole", "lxc", "running", 1.1, 180 * 2 ** 20, 512 * 2 ** 20),
			guest(102, "home-assistant", "qemu", "running", 7.9, 2.1 * G, 4 * G),
			guest(103, "test-vm", "qemu", "stopped", null, null, 2 * G),
			guest(104, "backup", "lxc", "paused", 0, 400 * 2 ** 20, G),
		]),
	},
	long: {
		proxmox: sum(
			Array.from({ length: 35 }, (_, i) =>
				guest(
					100 + i,
					`A guest machine with a very long name number ${i} Supercalifragilisticexpialidocious`,
					i % 2 ? "lxc" : "qemu",
					i % 4 === 3 ? "stopped" : "running",
					99.9,
					250 * G,
					256 * G
				)
			)
		),
	},
	empty: { proxmox: { connected: false, problem: "auth", guests: [], total: 0, running: 0, stopped: 0 } },
	routes: { "/p/proxmox/guests": [{ value: "100", label: "100 docker-host", icon: "computer" }] },
	widgets: { "proxmox.guests": { only_running: false } },
});
export default make;
