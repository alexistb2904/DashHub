import { signal } from "@preact/signals";
import { t } from "./i18n";
import { api } from "./store";

export type Can = "view" | "control";
export type Others = "none" | Can;
export type Client = { ip: string; can: Can; commands?: boolean };
/** show: "" follows the PC, "profile:<id>" or "pages:<id>,<id>" pins the screen. */
export type CastScreen = { ip: string; name: string; show: string; patient?: boolean; commands?: boolean };
export type Settings = {
  hub_ip: string; casts: CastScreen[]; pc_ip: string; port: number; language: string; keyboard: "auto" | "azerty" | "qwerty" | "qwertz"; onboarded: boolean; autostart: boolean; disabled: string[];
  clients: Client[]; others: Others; api_limits?: Record<string, number>; editor_accent: string;
};
export type AccessState = { refused: string[]; connected: string[] };
export type SettingsView = {
  settings: Settings; running: { port: number; pc_ip: string; hub_ip: string };
  language: string; languages: Record<string, string>; system_language: string; managed: boolean; log: string;
  restart?: boolean;
};
export type CastDevice = { name: string; model: string; ip: string; screen: boolean; touch: boolean };
export type Network = { detected: string; interfaces: { name: string; ip: string }[] };

export const getSettings = () => api<SettingsView>("GET", "/api/admin/settings");
export const getAccess = () => api<AccessState>("GET", "/api/admin/access");
export const getNetwork = () => api<Network>("GET", "/api/admin/network");
export const discoverDevices = () => api<{ devices: CastDevice[]; error?: string }>("GET", "/api/admin/discover");
export const checkPort = (port: number | "random") => api<{ port: number; free: boolean; current?: boolean }>("GET", `/api/admin/port?port=${port}`);
export type SystemColors = { accent?: string; light?: boolean };
export const getSystemColors = () => api<SystemColors>("GET", "/api/admin/system-colors");

// The editor's own accent: "system" follows the Windows accent, or the screens' accent where the system gives none.
// Both are kept on this device so the editor does not open in the wrong color while they load.
export const editorAccent = signal(localStorage.getItem("dashhub.editor_accent") ?? "system");
export const systemAccent = signal(localStorage.getItem("dashhub.system_accent") ?? undefined);

export const editorColor = (screens?: string) => editorAccent.value === "system" ? systemAccent.value ?? screens : editorAccent.value;

export function setEditorAccent(value: string) {
  editorAccent.value = value;
  localStorage.setItem("dashhub.editor_accent", value);
}

export function loadEditorAccent() {
  const refresh = () => void getSystemColors().then(({ accent }) => {
    systemAccent.value = accent;
    if (accent) localStorage.setItem("dashhub.system_accent", accent);
    else localStorage.removeItem("dashhub.system_accent");
  }, () => {});
  void getSettings().then((v) => setEditorAccent(v.settings.editor_accent ?? "system"), () => {});
  refresh();
  window.addEventListener("focus", refresh);
  return () => window.removeEventListener("focus", refresh);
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
    } catch {
    }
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
