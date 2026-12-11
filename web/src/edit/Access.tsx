import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { say, type Rail, type Side } from "../core/store";
import { Select, Switch } from "./ui";
import { getAccess, getSettings, saveSettings, type AccessState, type Can, type Client, type Others, type Settings, type SettingsView } from "../core/server";

const OTHERS: { value: Others; label: string; hint: string }[] = [
  { value: "none", label: "access.no_one", hint: "access.other_devices_get_an_error_page" },
  { value: "view", label: "access.view", hint: "access.any_device_on_your_network_can_see" },
  { value: "control", label: "access.control", hint: "access.any_device_on_your_network_can_press" },
];
const CANS: { value: Can; label: string; hint: string }[] = [
  { value: "view", label: "access.view", hint: "access.view_means" },
  { value: "control", label: "access.control", hint: "access.control_means" },
];
const SIDES: Side[] = ["left", "right", "top", "bottom"];
const SIZES = [48, 60, 76, 96];

export function RailPicker({ value, onChange }: { value: Rail; onChange: (rail: Rail) => void }) {
  return (
    <span class="row rail-picker">
      <Select label={t("access.rail_side")} value={value.side ?? "left"}
        options={SIDES.map((v) => ({ value: v, label: t(`access.side_${v}`) }))}
        onChange={(v) => onChange({ ...value, side: v as Side })} />
      <Select label={t("access.rail_size")} value={String(value.size ?? 60)}
        options={SIZES.map((v, i) => ({ value: String(v), label: t(`access.size_${i}`) }))}
        onChange={(v) => onChange({ ...value, size: Number(v) })} />
    </span>
  );
}

const IPV4 = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;

export function useAccess(every = 2000) {
  const [state, setState] = useState<AccessState>({ refused: [], connected: [] });
  useEffect(() => {
    let alive = true;
    const poll = () => getAccess().then((s) => alive && setState(s)).catch(() => {});
    void poll();
    const id = setInterval(poll, every);
    return () => { alive = false; clearInterval(id); };
  }, [every]);
  return state;
}

// Devices the owner said "not now" to, until the editor is reloaded.
const ignored = new Set<string>();

/** A device that was refused asks here, so the owner can let it in without opening the settings. */
export function AccessAsks() {
  const [ip, setIp] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    const poll = () => {
      if (document.visibilityState !== "visible") return;
      getAccess().then((s) => alive && setIp(s.refused.find((x) => !ignored.has(x)) ?? null)).catch(() => {});
    };
    poll();
    const id = setInterval(poll, 10000);
    document.addEventListener("visibilitychange", poll);
    return () => { alive = false; clearInterval(id); document.removeEventListener("visibilitychange", poll); };
  }, []);
  if (!ip) return null;
  const allow = async (can: Can) => {
    setBusy(true);
    try {
      const { settings } = await getSettings();
      await saveSettings({ clients: [...settings.clients.filter((c) => c.ip !== ip), { ip, can }] });
      say(t(can === "control" ? "access.ip_can_now_control" : "access.ip_can_now_view", { ip }));
      setIp(null);
    } catch (e) {
      say((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div class="access-ask" role="alert">
      <span class="access-ask-text"><b>{t("access.ip_wants_to_connect", { ip })}</b><span class="hint">{t("access.view_or_control_short")}</span></span>
      <div class="row">
        <button type="button" class="btn" disabled={busy} onClick={() => void allow("view")}>{t("access.allow_view")}</button>
        <button type="button" class="btn" disabled={busy} onClick={() => void allow("control")}>{t("access.allow_control")}</button>
        <button type="button" class="mini" aria-label={t("access.not_now")} title={t("access.not_now")} onClick={() => { ignored.add(ip); setIp(null); }}><Icon name="x" size={14} /></button>
      </div>
    </div>
  );
}

export function pageAddress(view: SettingsView, detected?: string) {
  const s = view.settings;
  const ip = s.pc_ip === "auto" ? detected ?? view.running.pc_ip : s.pc_ip;
  return `http://${ip}:${s.port}/`;
}

export function WebAddress({ view, detected, bare }: { view: SettingsView; detected?: string; bare?: boolean }) {
  const url = pageAddress(view, detected);
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(url);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };
  const later = view.restart || view.settings.port !== view.running.port;
  return (
    <div class="field access-address">
      {!bare && <span class="label">{t("access.address_to_open")}</span>}
      <div class="row access-url">
        <input readOnly value={url} aria-label={t("access.address_to_open")} onFocus={(e) => e.currentTarget.select()} />
        <button type="button" class="btn" onClick={() => void copy()}>
          <Icon name={copied ? "check" : "copy"} size={16} />{copied ? t("access.copied") : t("access.copy")}
        </button>
      </div>
      <span class="hint">{later ? t("access.it_will_work_after_dashhub_restarts") : t("access.open_it_in_the_browser_of")}</span>
    </div>
  );
}

export function AccessList({ settings, live, onSave, bare }: { settings: Settings; live: AccessState; onSave: (patch: Partial<Settings>) => Promise<unknown>; bare?: boolean }) {
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [risky, setRisky] = useState(false);
  const clients = settings.clients;
  const put = async (next: Client[]) => {
    setBusy(true);
    try {
      await onSave({ clients: next });
    } finally {
      setBusy(false);
    }
  };
  const allow = (ip: string, can: Can = "view") => put([...clients.filter((c) => c.ip !== ip), { ip, can }]);
  const add = async () => {
    const ip = draft.trim();
    if (!IPV4.test(ip)) return;
    await allow(ip);
    setDraft("");
  };
  const asking = live.refused.filter((ip) => !settings.casts.some((c) => c.ip === ip) && !clients.some((c) => c.ip === ip));
  const others = OTHERS.find((o) => o.value === settings.others) ?? OTHERS[0];

  return (
    <div class="access">
      <div class="access-list" role="list">
        {!bare && settings.casts.map((c) => (
          <div class="access-row" role="listitem" key={c.ip}>
            <span class={`access-dot${live.connected.includes(c.ip) ? " on" : ""}`} />
            <span class="access-ip" title={c.name || undefined}>{c.ip}</span>
            <span class="access-note">{t("access.cast_device_can_control")}</span>
          </div>
        ))}
        {clients.map((c) => {
          const on = live.connected.includes(c.ip);
          return (
            <div class="access-row" role="listitem" key={c.ip}>
              <span class={`access-dot${on ? " on" : ""}`} title={on ? t("access.connected") : t("access.not_connected")} />
              <span class="access-ip">{c.ip}</span>
              <div class="segmented small" role="radiogroup" aria-label={t("access.what_ip_can_do", { ip: c.ip })}>
                {CANS.map((o) => (
                  <button type="button" key={o.value} role="radio" aria-checked={c.can === o.value} class={c.can === o.value ? "on" : ""} disabled={busy} title={t(o.hint)}
                    onClick={() => void put(clients.map((x) => (x.ip === c.ip ? { ...x, can: o.value } : x)))}>{t(o.label)}</button>
                ))}
              </div>
              <label class="access-opt" title={t("access.show_agent_commands_hint")}>
                <span>{t("access.show_agent_commands")}</span>
                <Switch checked={c.commands !== false} disabled={busy} label={t("access.show_agent_commands")}
                  onChange={(v) => void put(clients.map((x) => (x.ip === c.ip ? { ...x, commands: v } : x)))} />
              </label>
              <button type="button" class="mini danger" disabled={busy} aria-label={t("access.remove_ip", { ip: c.ip })} title={t("access.remove_ip", { ip: c.ip })}
                onClick={() => void put(clients.filter((x) => x.ip !== c.ip))}><Icon name="x" size={14} /></button>
              <span class="access-opt access-rail" title={t("access.rail_hint")}>
                <span>{t("access.rail")}</span>
                <RailPicker value={c} onChange={(r) => !busy && void put(clients.map((x) => (x.ip === c.ip ? { ...x, ...r } : x)))} />
              </span>
            </div>
          );
        })}
        {!clients.length && (bare || !settings.casts.length) && <p class="hint access-empty">{t("access.no_device_allowed_yet")}</p>}
      </div>

      {asking.length > 0 && (
        <div class="field access-asks" aria-live="polite">
          <span class="label">{t("access.tried_to_connect")}</span>
          <span class="chips">
            {asking.map((ip) => (
              <button type="button" class="chip" key={ip} disabled={busy} onClick={() => void allow(ip)}>
                <Icon name="plus" size={14} />{t("access.allow_ip", { ip })}
              </button>
            ))}
          </span>
        </div>
      )}

      <div class="field">
        <label class="label" for="access-ip">{t("access.device_address")}</label>
        <form class="row" onSubmit={(e) => { e.preventDefault(); void add(); }}>
          <input id="access-ip" inputMode="decimal" placeholder="192.168.1.30" value={draft}
            onInput={(e) => setDraft(e.currentTarget.value)} />
          <button type="submit" class="btn" disabled={busy || !IPV4.test(draft.trim())}><Icon name="plus" size={16} />{t("access.add")}</button>
        </form>
      </div>
      <ul class="hint access-cans">
        <li><b>{t("access.view")}:</b> {t("access.view_means")}</li>
        <li><b>{t("access.control")}:</b> {t("access.control_means")}</li>
      </ul>

      <div class="field" id="set-others">
        <span class="label">{t("access.every_other_device_on_the_network")}</span>
        <div class="segmented" role="radiogroup" aria-label={t("access.every_other_device_on_the_network")}>
          {OTHERS.map((o) => (
            <button type="button" key={o.value} role="radio" aria-checked={settings.others === o.value} class={settings.others === o.value ? "on" : ""}
              disabled={busy} onClick={() => { setRisky(o.value === "control" && settings.others !== "control"); if (o.value !== "control") void onSave({ others: o.value }); }}>
              {t(o.label)}
            </button>
          ))}
        </div>
        {risky ? (
          <div class="access-risk" role="alert">
            <span class="hint warn">{t("access.any_device_on_your_network_can_press")}</span>
            <div class="row">
              <button type="button" class="btn danger" disabled={busy} onClick={() => void onSave({ others: "control" }).then(() => setRisky(false))}>
                {t("access.let_every_device_control_this_pc")}
              </button>
              <button type="button" class="btn ghost" onClick={() => setRisky(false)}>{t("access.cancel")}</button>
            </div>
          </div>
        ) : (
          <span class={`hint${settings.others === "control" ? " warn" : ""}`}>{t(others.hint)}</span>
        )}
      </div>
    </div>
  );
}
