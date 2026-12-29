import { signal } from "@preact/signals";
import { systemAccent } from "./appearance";
import { t } from "./i18n";
import { api, type Rail } from "./store";

export type Can = "view" | "control";
export type Others = "none" | Can;
export type Client = Rail & { ip: string; can: Can; commands?: boolean; name?: string; show?: string; display_failover?: string };
/** show: "" follows the PC, "profile:<id>" or "pages:<id>,<id>" pins the screen. */
export type CastScreen = Rail & { ip: string; name: string; show: string; patient?: boolean; commands?: boolean; display_failover?: string };
export type Settings = {
	hub_ip: string;
	casts: CastScreen[];
	pc_ip: string;
	interfaces: string[];
	display_failover?: string;
	old_tablets?: boolean;
	port: number;
	language: string;
	time_format: "auto" | "24" | "12";
	keyboard: "auto" | "azerty" | "qwerty" | "qwertz";
	onboarded: boolean;
	autostart: boolean;
	disabled: string[];
	clients: Client[];
	others: Others;
	api_limits?: Record<string, number>;
	/** The programs picked in the first setup, by path. */
	apps: string[];
};
export type Moved = { ip: string; from: string; name: string };
export type AccessState = {
	refused: string[];
	/** Known browsers that came from a new address while the old one is in use: the owner says whether it is the same device. */
	moved?: Moved[];
	/** In a container, the address Docker gives every device it rewrote: allowing it allows them all. */
	shared?: string | null;
	connected: string[];
	clients?: (Client & { companionId?: string })[];
	casts?: string[];
	names?: Record<string, string>;
};
const ADDRESS =
	/^(?:(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}|(?=.{1,253}$)(?=.*[a-z])[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*)$/i;
export const deviceAddress = (value: string) => ADDRESS.test(value);
export const deviceLabel = (ip: string, name?: string) => (ip.startsWith("bluetooth:") ? name || "Bluetooth" : name && name !== ip ? `${ip} (${name})` : ip);
export type SettingsView = {
	settings: Settings;
	running: { port: number; pc_ip: string; hub_ip: string };
	language: string;
	languages: Record<string, string>;
	system_language: string;
	managed: boolean;
	log: string;
	restart?: boolean;
};
export type CastDevice = { name: string; model: string; ip: string; screen: boolean; touch: boolean };
export type Network = { detected: string; interfaces: { name: string; ip: string }[]; addresses: string[] };

export const getSettings = () => api<SettingsView>("GET", "/api/admin/settings");
export const getAccess = () => api<AccessState>("GET", "/api/admin/access");
export const settleMoved = (ip: string, same: boolean) => api<{ ok: boolean }>("POST", "/api/admin/access/moved", { ip, same });
export const getNetwork = () => api<Network>("GET", "/api/admin/network");
export const discoverDevices = () => api<{ devices: CastDevice[]; error?: string }>("GET", "/api/admin/discover");
export const checkPort = (port: number | "random") => api<{ port: number; free: boolean; current?: boolean }>("GET", `/api/admin/port?port=${port}`);
// The editor's own accent: "system" takes the theme's editor accent, else the PC's, else the screens'. "os" takes the PC's whatever the theme.
// A color picked here belongs to this device only: the PC and the server never keep it.
export const editorAccent = signal(localStorage.getItem("dashhub.editor_accent") ?? "system");

export const editorColor = (screens?: string, themed?: string) => {
	const own = editorAccent.value;
	return own === "os" ? (systemAccent.value ?? themed ?? screens) : own === "system" ? (themed ?? systemAccent.value ?? screens) : own;
};

export function setEditorAccent(value: string) {
	editorAccent.value = value;
	localStorage.setItem("dashhub.editor_accent", value);
}

export const castTo = (hub_ip?: string) => api<{ ok: boolean; error?: string }>("POST", "/api/admin/cast", hub_ip ? { hub_ip } : {});

export async function saveSettings(patch: Partial<Settings>): Promise<SettingsView> {
	const res = await fetch("/api/admin/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) });
	const body = await res.json().catch(() => ({}));
	if (!res.ok) throw new Error((body.errors ?? []).join(" ") || t("hub.error_status", { status: res.status }));
	return body;
}

export async function restartAndOpen(path: string) {
	const { port } = await api<{ port: number }>("POST", "/api/admin/restart");
	const base = `http://127.0.0.1:${port}`;
	for (let i = 0; i < 60; i++) {
		await new Promise((r) => setTimeout(r, 500));
		try {
			await fetch(`${base}/api/manifest`, { mode: "no-cors", cache: "no-store" });
			location.href = base + path;
			return;
		} catch {}
	}
	throw new Error(t("hub.the_server_isnt_responding_on_port", { port }));
}

// The desktop window drops clicks on target="_blank" links but hands window.open to the system browser.
export function openNewTabLinks() {
	document.addEventListener("click", (e) => {
		const link = e.composedPath().find((n): n is HTMLAnchorElement => n instanceof HTMLAnchorElement && n.target === "_blank");
		if (!link || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.shiftKey || e.metaKey || e.altKey) return;
		e.preventDefault();
		window.open(link.href, "_blank", "noopener");
	});
}
