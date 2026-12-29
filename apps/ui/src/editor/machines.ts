import { computed, signal } from "@preact/signals";
import { locale, t } from "../core/i18n";
import { actionMeta, api, deck, editingServer, hosting, state, type Meta } from "../core/store";
import type { Device, Grants, Overview } from "./screens/DeviceMap";
import type { Option } from "./ui";

type Pc = { name?: string; online?: boolean };
export type RemoteGroup = { id: string; name: string; icon: string; actions: Meta[] };

type ServerCatalog = { actions: string[]; groups: RemoteGroup[]; zone: { zone?: string; utc?: string } | null };

export const serverActions = signal<Set<string> | null>(null);
const serverCatalog = signal<ServerCatalog | null>(null);
export const serverZone = computed(() => serverCatalog.value?.zone ?? null);
let loading = false;

export function loadServerActions() {
	if (!editingServer || serverActions.value || loading) return;
	loading = true;
	api<ServerCatalog>("GET", "/api/admin/server-actions")
		.then((c) => {
			serverCatalog.value = c;
			serverActions.value = new Set(c.actions);
		})
		.catch(() => {})
		.finally(() => (loading = false));
}

/** The page is open on the PC itself: only there does DashHub hand over what is typed and clicked. */
export const LOOPBACK = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
export const onServer = () => hosting.value === "server" || editingServer;
export const pcOf = (id: string) => (state.value as Record<string, Pc | undefined>)[id];
export const pcName = (id: string) => pcOf(id)?.name ?? id;

export const myPc = () => {
	const me = deck.value?.machine?.me;
	return me?.startsWith("pc:") ? `pc-${me.slice(3)}` : undefined;
};

/** "server", or the "pc-<id>" an action runs on. From a linked PC, an action only this PC has goes back to it, as mirror.py saves it. */
export function machineOf(id: string): string {
	if (id.startsWith("pc-")) return id.split(".")[0];
	const all = serverActions.value,
		mine = myPc();
	if (editingServer && all && mine && !all.has(id) && all.has(`${mine}.${id}`)) return mine;
	return "server";
}

export const machineLabel = (machine: string) => (machine === "server" ? t("hosting.short_server") : pcName(machine));

/** The actions only the server or another PC has, as the server labels them. An older server sends no labels: the other
 * PCs' actions are then labelled with this PC's own catalogue. */
export const remoteGroups = computed((): RemoteGroup[] => {
	const all = serverActions.value;
	if (!editingServer || !all) return [];
	const sent = serverCatalog.value?.groups ?? [];
	if (sent.length) {
		const local = new Set(actionMeta.value.keys());
		return sent.map((g) => ({ ...g, icon: g.id.startsWith("pc-") ? "computer" : g.icon, actions: g.actions.filter((a) => !local.has(a.id)) })).filter((g) => g.actions.length);
	}
	const mine = myPc();
	const byPc = new Map<string, Meta[]>();
	for (const id of all) {
		const dot = id.indexOf(".");
		const pc = id.slice(0, dot);
		const local = pc.startsWith("pc-") && pc !== mine ? actionMeta.value.get(id.slice(dot + 1)) : undefined;
		if (local) byPc.set(pc, [...(byPc.get(pc) ?? []), { ...local, id }]);
	}
	return [...byPc].map(([id, actions]) => ({ id, name: pcName(id), icon: "computer", actions }));
});

export const remoteMeta = (id: string) => remoteGroups.value.flatMap((g) => g.actions).find((a) => a.id === id);

export type SetupView = { mode: "server"; name: string; overview: Overview } | { mode: "local"; link: LinkSnapshot };
export type LinkSnapshot = {
	linked: boolean;
	status: string;
	name: string | null;
	pages: "server" | "pc";
	grants: Grants;
	overview: Overview | null;
	screens: (Device & { pages: "server" | "pc"; own: boolean })[];
};
export const setupView = signal<SetupView | null>(null);

export const pilotOf = (ov: Overview, device: string) => ov.partners?.[device] || ov.first_pc || "server";
let setupLoading = false;

export function loadSetup() {
	if (setupLoading) return;
	setupLoading = true;
	api<SetupView>("GET", "/api/admin/hosting")
		.then((v) => (setupView.value = v))
		.catch(() => {})
		.finally(() => (setupLoading = false));
}

export const setupOverview = computed((): Overview | null => {
	const v = setupView.value;
	if (!v) return null;
	if (v.mode === "server") return v.overview;
	const { link } = v;
	const me = link.overview?.me ?? "";
	const here = { id: me, name: link.name || t("hosting.edit_this_pc"), online: true, devices: link.screens, grants: link.grants };
	if (!link.overview) return { server: { name: "", devices: [] }, pcs: [here], denied: {}, me };
	return { ...link.overview, pcs: link.overview.pcs.map((pc) => (pc.id === me ? { ...pc, devices: link.screens } : pc)) };
});

// One try per editor load: a failing fetch must not repeat on every render.
let setupTried = false;
export function autoLine() {
	if (!setupView.value && !setupTried) {
		setupTried = true;
		loadSetup();
	}
	const ov = setupOverview.value;
	if (!ov) return null;
	const by = new Map<string, string[]>();
	const add = (machine: string, screen: string) => by.set(machine, [...(by.get(machine) ?? []), screen]);
	if (onServer()) {
		for (const d of ov.server.devices) {
			const pilot = pilotOf(ov, d.id);
			add(pilot === "server" ? t("hosting.short_server") : (ov.pcs.find((pc) => pc.id === pilot)?.name ?? "PC"), d.name);
		}
		for (const pc of ov.pcs) for (const d of pc.devices) if (d.pages === "server") add(pc.name, d.name);
	} else {
		for (const pc of ov.pcs.filter((p) => p.id === ov.me)) for (const d of pc.devices) if (d.pages !== "server") add(pc.name, d.name);
	}
	if (!by.size) return t("access.machine_no_screen");
	const list = new Intl.ListFormat(locale(), { type: "conjunction" });
	return t("access.machine_here", { list: [...by].map(([machine, screens]) => t("access.machine_on", { machine, screens: list.format(screens) })).join(", ") });
}

const PC_KEY = /^pc-[0-9a-f]{8}$/;

export const machineName = (m: string) =>
	m === "server" ? t("hosting.short_server") : (((state.value as Record<string, any>)[`pc-${m.slice(3)}`]?.name as string | undefined) ?? m.slice(3));
/** The linked PCs' names, as one value that changes only when a name does: a dependency for lists that show them. */
export const pcNames = computed(() =>
	Object.entries(state.value)
		.filter(([k]) => PC_KEY.test(k))
		.map(([k, v]) => `${k}=${(v as any)?.name ?? ""}`)
		.join("|")
);
export const machineList = (machines: string[]) => new Intl.ListFormat(locale(), { type: "conjunction" }).format(machines.map(machineName));

export function machineOptions(only?: string[] | null): Option[] {
	const info = deck.value?.machine;
	const pcs = Object.entries(state.value).filter(([k, v]) => PC_KEY.test(k) && (v as any)?.name) as [string, { name: string; online?: boolean }][];
	if (!info || !pcs.length) return [];
	const here = (id: string, name: string) => (id === info.me ? t("editor.machine_here", { name }) : name);
	const all = [
		{ value: "server", label: here("server", t("hosting.short_server")), icon: "cloud" },
		...pcs.map(([k, v]) => ({ value: `pc:${k.slice(3)}`, label: here(`pc:${k.slice(3)}`, v.name), icon: "computer", hint: v.online ? undefined : t("hosting.device_off") })),
	];
	return only ? all.filter((o) => only.includes(o.value)) : all;
}
