import type { MakeFixture } from "../fixture";

const id = (n: number) => n.toString(16).padStart(40, "7");
const row = (n: number, name: string, state: string, percent: number, size: number, down = 0, eta: number | null = null) => ({ id: id(n), name, state, percent, size, down, eta });
const done = (n: number, name: string, size: number) => ({ id: id(n), name, size });
const head = {
	connected: true,
	problem: "",
	kind: "qbittorrent",
	down: 12_000_000,
	up: 840_000,
	down_mb: 12,
	up_mb: 0.8,
	slow: false,
	free: 1_840_000_000_000,
	total: 5,
	downloading: 2,
	paused: false,
	faults: 0,
	percent: 63,
	eta: 1080,
};
const LONG = "A.very.long.open.source.distribution.image.with.every.package.included.2026.12.amd64-desktop-netinst-and-more.iso";

const make: MakeFixture = () => ({
	state: {
		torrents: head,
		torrents_list: [
			row(1, "ubuntu-26.04-desktop-amd64.iso", "downloading", 82, 6_100_000_000, 9_400_000, 120),
			row(2, "Big Buck Bunny 4K", "downloading", 46, 2_300_000_000, 2_600_000, 480),
			row(3, "debian-13.2.0-amd64-netinst.iso", "stalled", 12, 780_000_000),
			row(4, "Fedora Workstation 43", "queued", 0, 2_600_000_000),
			row(5, "Blender Open Movies", "paused", 71, 18_400_000_000),
		],
		torrents_done: [done(11, "LibreOffice 26.2", 360_000_000), done(12, "Sintel 1080p", 1_100_000_000), done(13, "archlinux-2026.12.01-x86_64.iso", 1_400_000_000)],
	},
	long: {
		torrents: { ...head, kind: "transmission", down: 118_000_000, up: 24_000_000, slow: true, free: 987_000_000_000, total: 214, faults: 3, percent: 100, eta: 583_200 },
		torrents_list: Array.from({ length: 40 }, (_, i) =>
			row(
				i,
				`${i + 1}.${LONG}`,
				i < 2 ? "error" : i === 2 ? "missing" : i % 4 ? "downloading" : "metadata",
				(i * 13) % 100,
				98_700_000_000,
				i % 4 ? 112_000_000 : 0,
				i % 4 && i > 2 ? 583_200 : null
			)
		),
		torrents_done: Array.from({ length: 12 }, (_, i) => done(100 + i, LONG, 98_700_000_000)),
	},
	empty: {
		torrents: { ...head, down: 0, up: 0, total: 0, downloading: 0, percent: 0, eta: null },
		torrents_list: [],
		torrents_done: [],
	},
	routes: {
		"/p/torrents/servers": [{ value: "http://127.0.0.1:8080", label: "qBittorrent on this computer", icon: "qbittorrent" }],
		"/p/torrents/list": [{ value: id(1), label: "ubuntu-26.04-desktop-amd64.iso", group: "Downloads" }],
	},
	widgets: { "torrents.downloads": { buttons: true, finished: true } },
});
export default make;
