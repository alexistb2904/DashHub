import { t } from "../core/i18n";
import type { State } from "../core/logic";

export type Measure = {
	key: string;
	name: string;
	label: string;
	icon: string;
	glyph?: string;
	battery?: boolean;
	charging?: boolean;
	kind?: string;
	level?: number;
	used?: number;
	total?: number;
	high: boolean;
	off: boolean;
};

export const DEFAULT_METRICS = ["cpu", "ram", "gpu"];
const KIND_ICONS: Record<string, string> = { cpu: "cpu", ram: "memory", gpu: "monitor", vram: "layers", disk: "disk", battery: "battery" };
const LOW = 20;

const split = (key: string): [string, string] => {
	const i = key.indexOf(":");
	return i < 0 ? [key, ""] : [key.slice(0, i), key.slice(i + 1)];
};

const load = (key: string, name: string, icon: string, level: number | undefined, label = name, used?: number, total?: number): Measure => ({
	key,
	name,
	label,
	icon,
	level,
	used,
	total,
	high: (level ?? 0) >= 85,
	off: false,
});

export function measures(s: State): Measure[] {
	const sys = s.system ?? {};
	const gpus: any[] = sys.gpus?.length ? sys.gpus : [{ gpu: sys.gpu, vram: sys.vram }];
	const drives: any[] = sys.disks?.length ? sys.disks : [{ name: "", percent: sys.disk, system: true }];
	const out: Measure[] = [load("cpu", "CPU", "cpu", sys.cpu, t("hub.cpu")), load("ram", "RAM", "memory", sys.ram, t("hub.memory"), sys.ram_used, sys.ram_total)];
	gpus.forEach((g, i) => {
		const n = gpus.length > 1 ? ` ${i + 1}` : "",
			key = i ? `:${i + 1}` : "",
			card = g.name ? `, ${g.name}` : "";
		out.push(load(`gpu${key}`, `GPU${n}`, "monitor", g.gpu, `${t("hub.gpu")}${n}${card}`));
		out.push(load(`vram${key}`, `VRAM${n}`, "layers", g.vram, `${t("hub.video_memory")}${n}${card}`, g.vram_used, g.vram_total));
	});
	for (const d of drives) {
		const name = drives.length > 1 ? d.name : t("hub.disk");
		out.push(load(d.system ? "disk" : `disk:${d.name}`, name, "disk", d.percent, d.system ? t("hub.system_disk") : `${t("hub.disk")} ${d.name}`, d.used, d.total));
	}
	for (const d of (s.battery?.list ?? []) as any[]) out.push(battery(d));
	return out;
}

function battery(d: any, key = `battery:${d.name}`): Measure {
	const low = d.level <= LOW && !d.charging && !d.offline;
	return {
		key,
		name: d.name,
		label: `${t("hub.battery")}, ${d.name}`,
		icon: d.icon || "battery",
		glyph: d.charging ? "battery-charging" : low ? "battery-low" : "battery",
		battery: true,
		charging: !!d.charging,
		kind: d.kind || d.icon,
		level: d.level,
		high: low,
		off: !!d.offline,
	};
}

function missing(key: string): Measure {
	const [kind, rest] = split(key);
	const name = rest || (kind === "battery" ? t("hub.battery") : kind === "disk" ? t("hub.disk") : kind.replace("_", " ").toUpperCase());
	return { key, name, label: name, icon: KIND_ICONS[kind] ?? "grid", level: undefined, high: false, off: true };
}

export function chosen(s: State, keys: string[], device?: string): Measure[] {
	const all = measures(s);
	const list: any[] = s.battery?.list ?? [];
	return keys.flatMap((key) => {
		if (key === "battery") {
			const d = device ? list.find((x) => String(x.name).toLowerCase() === device.trim().toLowerCase()) : list[0];
			return d ? [battery(d, key)] : [];
		}
		return [all.find((m) => m.key === key) ?? missing(key)];
	});
}

export function choices(s: State, current: string[]): [string, string][] {
	const all = measures(s);
	return [...all, ...current.filter((k) => !all.some((m) => m.key === k)).map(missing)].map((m) => [m.key, m.label]);
}

export type Stat = { key: string; label: string; name: string; text: string; short?: string; ratio: number; alert?: number };

const percent = (n?: number) => t("hub.n", { n: n ?? "…" });
const gb = (used: number, total?: number) => (total ? t("hub.used_total_gb", { used, total }) : t("hub.n_gb", { n: used }));
const net = (key: string, name: string, label: string, down = 0, up = 0): Stat => ({
	key,
	name,
	label,
	text: t("hub.down_down_up_up_mb_s", { down, up }),
	short: `${down} Mb/s`,
	ratio: Math.min(0.84, down / 500),
});

export function stats(s: State): Stat[] {
	const sys = s.system ?? {};
	const out: Stat[] = measures(s).map((m) => ({
		key: m.key,
		name: m.name,
		label: m.label,
		ratio: (m.level ?? 0) / 100,
		...(m.used === undefined ? { text: percent(m.level) } : { text: gb(m.used, m.total), short: percent(m.level) }),
	}));
	out.push(net("net", t("hub.network"), t("hub.network"), sys.net_down, sys.net_up));
	const nics = Object.entries(sys.nic ?? {}) as [string, any][];
	if (nics.length > 1) for (const [k, n] of nics) out.push(net(`net:${k}`, n.name, `${t("hub.network")}, ${n.name}`, n.down, n.up));
	out.push({ key: "swap", name: t("hub.page_file"), label: t("hub.page_file"), text: percent(sys.swap), ratio: (sys.swap ?? 0) / 100 });
	if (sys.core_max != null) out.push({ key: "core_max", name: t("hub.busiest_core"), label: t("hub.busiest_core"), text: percent(sys.core_max), ratio: sys.core_max / 100 });
	if (sys.cpu_mhz)
		out.push({
			key: "cpu_mhz",
			name: t("hub.cpu_clock"),
			label: t("hub.cpu_clock"),
			text: t("hub.n_ghz", { n: (sys.cpu_mhz / 1000).toFixed(2) }),
			ratio: sys.cpu_mhz / (sys.cpu_mhz_max || 5000),
			alert: 2,
		});
	if (sys.cpu_watts != null)
		out.push({ key: "cpu_watts", name: t("hub.cpu_power"), label: t("hub.cpu_power"), text: t("hub.n_w", { n: sys.cpu_watts }), ratio: sys.cpu_watts / 150, alert: 2 });
	if (sys.disk_read != null) {
		const io = (sys.disk_read ?? 0) + (sys.disk_write ?? 0);
		out.push({
			key: "disk_io",
			name: t("hub.disk_activity"),
			label: t("hub.disk_activity"),
			text: t("hub.read_r_write_w_mb_s", { r: sys.disk_read, w: sys.disk_write ?? 0 }),
			short: t("hub.n_mb_s", { n: Math.round(io * 10) / 10 }),
			ratio: Math.min(0.84, io / 500),
		});
	}
	if (sys.pc_battery != null)
		out.push({
			key: "pc_battery",
			name: t("hub.battery"),
			label: t("hub.battery_of_this_pc"),
			text: sys.on_battery ? percent(sys.pc_battery) : t("hub.n_plugged_in", { n: sys.pc_battery }),
			short: percent(sys.pc_battery),
			ratio: sys.pc_battery / 100,
			alert: 2,
		});
	const heat = (key: string, name: string, label: string, c?: number) => c != null && out.push({ key, name, label, text: t("hub.n_c", { n: c }), ratio: c / 100 });
	heat("cpu_temp", t("hub.cpu_temp"), t("hub.cpu_temperature"), sys.cpu_temp);
	const gpus: any[] = sys.gpus?.length ? sys.gpus : [sys];
	gpus.forEach((g, i) => {
		const n = gpus.length > 1 ? ` ${i + 1}` : "",
			key = i ? `:${i + 1}` : "",
			card = g.name ? `, ${g.name}` : "";
		heat(`gpu_temp${key}`, `${t("hub.gpu_temp")}${n}`, `${t("hub.gpu_temperature")}${n}${card}`, g.gpu_temp);
		if (g.gpu_watts != null)
			out.push({
				key: `gpu_watts${key}`,
				name: `${t("hub.gpu_power")}${n}`,
				label: `${t("hub.gpu_power")}${n}${card}`,
				text: g.gpu_watts_max ? t("hub.n_of_max_w", { n: g.gpu_watts, max: g.gpu_watts_max }) : t("hub.n_w", { n: g.gpu_watts }),
				short: t("hub.n_w", { n: Math.round(g.gpu_watts) }),
				ratio: g.gpu_watts / (g.gpu_watts_max || 300),
				alert: 2,
			});
		// A fan at full speed is not an alert: the temperature next to it says whether something is wrong.
		if (g.gpu_fan != null)
			out.push({
				key: `gpu_fan${key}`,
				name: `${t("hub.gpu_fan")}${n}`,
				label: `${t("hub.gpu_fan_speed")}${n}${card}`,
				text: percent(g.gpu_fan),
				ratio: g.gpu_fan / 100,
				alert: 2,
			});
	});
	return out;
}

export function statChoices(s: State, current: string[]): [string, string][] {
	const all = stats(s);
	return [...all.map((m): [string, string] => [m.key, m.label]), ...current.filter((k) => !all.some((m) => m.key === k)).map((k): [string, string] => [k, missing(k).label])];
}
