import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { api } from "../core/store";
import { AndroidDebugTools } from "./AndroidCompanion";
import { Group, Modal, Select, Setting, Switch } from "./ui";

const ENDPOINT = "/api/admin/companion";
type Ringer = "normal" | "vibrate" | "silent";
type Preferences = {
  fullScreen: boolean;
  awake: "system" | "charging" | "always";
  idleMinutes: number;
  activeBrightness: number;
  idleBrightness: number;
  idleStyle: "black" | "clock";
  dimOffline: boolean;
  pinScreen: boolean;
  oled: boolean;
  batteryProtection: boolean;
  ringer: Ringer | null;
  mediaVolume: number | null;
};
type ActionKind = "open_companion_settings" | "open_android_settings";
type DeviceAction = { id: string; kind: ActionKind; status: "pending" | "opened" | "blocked" | "expired"; expires: number };
type Diagnostics = { android?: string; sdk?: number; appVersion?: string; uptimeSeconds?: number };
type Device = {
  transport?: "wifi" | "usb" | "adb-wifi";
  address?: string;
  connectedSince?: number | null;
  action?: DeviceAction | null;
  id: string;
  name: string;
  model: string;
  lastSeen?: number;
  online: boolean;
  state?: {
    battery?: number | null; charging?: boolean | null; internet?: boolean | null;
    network?: "wifi" | "mobile" | "ethernet" | "vpn" | "offline" | "other" | null;
    ringer?: Ringer | null; mediaVolume?: number | null; diagnostics?: Diagnostics | null;
  };
  settings?: Partial<Preferences>;
  revision: number;
  ack?: number | null;
};
type Pairing = { url: string; expires: number };

const label = (key: string) => t(`android.${key}`);
const endpointFor = (device: Device) => `${ENDPOINT}/${encodeURIComponent(device.id)}`;
const percent = (n: unknown) => typeof n === "number" && Number.isFinite(n)
  ? (Math.min(100, Math.max(0, n)) / 100).toLocaleString(locale(), { style: "percent", maximumFractionDigits: 0 })
  : label("unavailable");
const choices = (group: string, values: readonly string[]) => values.map((value) => ({ value, label: label(`${group}_${value}`) }));

function PairDialog({ linked, onClose }: { linked?: Device; onClose: () => void }) {
  const [pairing, setPairing] = useState<Pairing | null>(null);
  const [timestamp, setTimestamp] = useState(Date.now());
  const [challenge, setChallenge] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [copied, setCopied] = useState(false);
  const [showUrl, setShowUrl] = useState(false);
  const [qrFailed, setQrFailed] = useState(false);
  const request = useRef<AbortController | null>(null);
  const manual = useRef<HTMLInputElement>(null);

  const start = () => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setPairing(null);
    setFailed(false);
    setQrFailed(false);
    setCopied(false);
    setShowUrl(false);
    void api<Pairing>("POST", `${ENDPOINT}/pair`, {}, controller.signal).then((out) => {
      if (controller.signal.aborted) return;
      if (typeof out.url !== "string" || !out.url || !Number.isFinite(out.expires)) throw new Error("invalid pairing");
      setTimestamp(Date.now());
      setChallenge((n) => n + 1);
      setPairing(out);
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true);
    }).finally(() => {
      if (!controller.signal.aborted) setBusy(false);
    });
  };
  useEffect(() => {
    start();
    const timer = window.setInterval(() => setTimestamp(Date.now()), 1000);
    return () => { request.current?.abort(); clearInterval(timer); };
  }, []);
  const remaining = pairing ? Math.max(0, Math.ceil(pairing.expires - timestamp / 1000)) : 0;
  const time = `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}`;
  async function copy() {
    if (!pairing || !remaining) return;
    try {
      await navigator.clipboard.writeText(pairing.url);
      setCopied(true);
    } catch {
      setShowUrl(true);
      requestAnimationFrame(() => { manual.current?.focus(); manual.current?.select(); });
    }
  }

  return (
    <Modal title={label("pair_device")} class="companion-modal companion-pair" onClose={onClose}>
      <p class="hint">{label("pair_instructions")}</p>
      {linked ? <p role="status">{t("android.linked", { name: linked.name || linked.model || label("unnamed") })}</p> : busy ? <p role="status">{label("preparing")}</p> : failed ? (
        <p class="hint warn" role="alert">{label("pair_failed")}</p>
      ) : remaining && pairing ? (
        <div class="companion-qr-row">
          {!qrFailed && (
            <img class="companion-qr" width={228} height={228} src={`${ENDPOINT}/qr?r=${challenge}`}
              alt={label("qr_alt")} onError={() => setQrFailed(true)} />
          )}
          <div class="companion-qr-alt">
            {qrFailed && <p class="hint warn" role="alert">{label("qr_failed")}</p>}
            <p class="hint">{t("android.expires_in", { time })}</p>
            <button type="button" class="btn" onClick={() => void copy()}>
              <Icon name="copy" size={16} />{label("copy_link")}
            </button>
            {copied && <span class="hint" role="status">{label("link_copied")}</span>}
            {showUrl && <input ref={manual} aria-label={label("pair_link")} value={pairing.url} readOnly />}
          </div>
        </div>
      ) : <p class="hint" role="status">{label("expired")}</p>}
      <p class="hint">{label("view_hint")}</p>
      <div class="row end">
        {!linked && !busy && (!remaining || failed) && <button type="button" class="btn primary" onClick={start}>{label("new_code")}</button>}
        <button type="button" class="btn" onClick={onClose}>{t("editor.close")}</button>
      </div>
    </Modal>
  );
}

function lastSeen(device: Device) {
  return typeof device.lastSeen === "number" && Number.isFinite(device.lastSeen) && device.lastSeen > 0
    ? new Date(device.lastSeen * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" })
    : label("unknown");
}

function Telemetry({ device }: { device: Device }) {
  const { battery, charging, network, internet, ringer, mediaVolume } = device.state ?? {};
  if (!device.online) return <p class="hint">{t("android.last_seen", { time: lastSeen(device) })}</p>;
  const batteryLabel = [percent(battery), charging === true ? label("charging") : ""].filter(Boolean).join(" · ");
  const networkLabel = network ? label(`network_${network}`) : label("unavailable");
  const internetLabel = internet == null ? "" : ` · ${label(internet ? "internet" : "no_internet")}`;
  return (
    <dl class="companion-telemetry">
      <div><dt>{label("battery")}</dt><dd>{batteryLabel}</dd></div>
      <div><dt>{label("network")}</dt><dd>{networkLabel}{internetLabel}</dd></div>
      <div><dt>{label("ringer")}</dt><dd>{ringer ? label(`ringer_${ringer}`) : label("unavailable")}</dd></div>
      <div><dt>{label("mediaVolume")}</dt><dd>{percent(mediaVolume)}</dd></div>
    </dl>
  );
}

function formatDuration(seconds?: number | null) {
  if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds < 0) return label("unavailable");
  const values = [Math.floor(seconds / 86400), Math.floor(seconds % 86400 / 3600),
    Math.floor(seconds % 3600 / 60), Math.floor(seconds % 60)];
  const units = ["day", "hour", "minute", "second"] as const;
  const first = Math.max(0, values.findIndex((value, i) => value > 0 || i === units.length - 1));
  return values.slice(first, first + 2).flatMap((value, i) => value || !i ? [
    new Intl.NumberFormat(locale(), { style: "unit", unit: units[first + i], unitDisplay: "short" }).format(value),
  ] : []).join(" ");
}

function DeviceDiagnostics({ device }: { device: Device }) {
  const data = device.state?.diagnostics;
  const since = device.connectedSince;
  const facts = [
    [label("diagnostics_os"), data?.android || label("unavailable")],
    [label("diagnostics_sdk"), data?.sdk != null ? String(data.sdk) : label("unavailable")],
    [label("diagnostics_app"), data?.appVersion || label("unavailable")],
    [label("diagnostics_uptime"), formatDuration(data?.uptimeSeconds)],
    [label("diagnostics_session"), formatDuration(device.online && typeof since === "number" && since > 0 ? Math.max(0, Date.now() / 1000 - since) : null)],
    [label("diagnostics_seen"), lastSeen(device)],
    [label("diagnostics_transport"), device.transport ? label(`transport_${device.transport}`) : label("unavailable")],
  ];
  return (
    <details class="advanced set-more companion-diagnostics">
      <summary><Icon name="chevron-down" size={14} />{label("diagnostics")}</summary>
      <dl class="companion-telemetry">
        {facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
      </dl>
    </details>
  );
}

function DeviceDialog({ device, onClose, onSaved, onForgot, onBrowsers, onAction }: {
  device: Device; onClose: () => void; onSaved: (d: Device) => void; onForgot: (id: string) => void; onBrowsers: () => void; onAction: (action: DeviceAction) => void;
}) {
  const [change, setChange] = useState<Partial<Preferences>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"save" | "forget" | null>(null);
  const [saved, setSaved] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [sending, setSending] = useState(false);
  const [actionError, setActionError] = useState(false);
  const pref = { ...device.settings, ...change };
  const pending = device.revision > 0 && device.revision > (device.ack ?? -1);
  const set = <K extends keyof Preferences>(key: K, value: Preferences[K]) => {
    setChange((old) => ({ ...old, [key]: value }));
    setSaved(false);
  };
  async function apply(erase: boolean) {
    if (busy) return;
    setBusy(true);
    setSaved(false);
    setError(null);
    try {
      if (erase) {
        await api("DELETE", endpointFor(device));
        onForgot(device.id);
        onClose();
      } else {
        const next = await api<Device>("PATCH", endpointFor(device), change);
        onSaved(next);
        setChange({});
        setSaved(true);
      }
    } catch {
      setError(erase ? "forget" : "save");
    } finally { setBusy(false); }
  }
  const action = device.action;
  const canOpen = device.online && !sending && action?.status !== "pending";
  async function openSettings(kind: ActionKind) {
    if (!canOpen) return;
    setSending(true);
    setActionError(false);
    try {
      onAction(await api<DeviceAction>("POST", `${endpointFor(device)}/action`, { kind }));
    } catch { setActionError(true); }
    finally { setSending(false); }
  }

  const flag = (key: "fullScreen" | "dimOffline" | "pinScreen" | "oled" | "batteryProtection", explanation?: string) => (
    <Setting label={label(key)} hint={explanation ? label(explanation) : undefined}>
      <Switch disabled={busy} label={label(key)} checked={pref[key] === true} onChange={(v) => set(key, v)} />
    </Setting>
  );
  const number = (key: "idleMinutes" | "activeBrightness" | "idleBrightness" | "mediaVolume", min: number, max: number, unit: string) => (
    <Setting label={label(key)} for={`companion-pref-${key}`}>
      <div class="row companion-number">
        <input id={`companion-pref-${key}`} type="number" min={min} max={max} disabled={busy}
          value={pref[key] ?? ""} placeholder={label("system_value")}
          onChange={(e) => {
            const n = e.currentTarget.valueAsNumber;
            if (Number.isFinite(n)) set(key, Math.min(max, Math.max(min, Math.round(n))));
            else if (key === "mediaVolume") set(key, null);
          }} />
        <span class="hint">{unit}</span>
      </div>
    </Setting>
  );

  return (
    <Modal title={device.name || device.model || label("unnamed")} class="companion-modal companion-device" onClose={onClose} footer={
      <div class="row companion-device-actions">
          <button type="button" class="btn primary" disabled={busy || !Object.keys(change).length} onClick={() => void apply(false)}>
            {t("editor.save")}
          </button>
          {(pending || saved) && (
            <span class="hint" role="status">{label(pending ? "waiting" : "acknowledged")}</span>
          )}
        </div>}>
      <div class="companion-device-body">
        <p class="hint">{label(device.online ? "online" : "device_offline")}</p>
        <Telemetry device={device} />
        <Group title={label("phone_settings")} hint={label("phone_settings_hint")}>
          <div class="row companion-phone-actions">
            {(["open_companion_settings", "open_android_settings"] as const).map((kind) => (
              <button type="button" class="btn" key={kind} disabled={!canOpen} onClick={() => void openSettings(kind)}>
                <Icon name="settings" size={16} />{label(kind)}
              </button>
            ))}
          </div>
          {actionError ? <p class="hint warn" role="alert">{label("action_error")}</p> : action ? (
            <p class="hint" role="status">{label(`action_${action.status}`)}</p>
          ) : !device.online && <p class="hint">{label("action_offline")}</p>}
        </Group>
        <Group title={label("display")}>
          {flag("fullScreen")}
          <Setting label={label("awake")}>
            <Select label={label("awake")} value={pref.awake ?? ""} options={choices("awake", ["system", "charging", "always"])}
              onChange={(v) => { if (!busy) set("awake", v as Preferences["awake"]); }} />
          </Setting>
          {number("idleMinutes", 0, 60, label("min"))}
          {number("activeBrightness", 5, 100, "%")}
          {number("idleBrightness", 1, 20, "%")}
          <Setting label={label("idleStyle")}>
            <Select label={label("idleStyle")} value={pref.idleStyle ?? ""} options={choices("idle", ["black", "clock"])}
              onChange={(v) => { if (!busy) set("idleStyle", v as Preferences["idleStyle"]); }} />
          </Setting>
          {flag("dimOffline")}
          {flag("pinScreen", "pin_hint")}
          {flag("oled")}
          {flag("batteryProtection")}
        </Group>
        <Group title={label("sound")}>
          <Setting label={label("ringer")} hint={label("ringer_hint")}>
            <Select label={label("ringer")} value={pref.ringer ?? "leave"}
              options={choices("ringer", ["leave", "normal", "vibrate", "silent"])}
              onChange={(v) => { if (!busy) set("ringer", v === "leave" ? null : v as Ringer); }} />
          </Setting>
          {number("mediaVolume", 0, 100, "%")}
        </Group>
        <Group title={label("access")}>
          {device.address && <Setting stack label={label("browser_access")} hint={label("view_hint")}>
            <div class="row">
              <code class="companion-address" dir="ltr">{device.address}</code>
              <button type="button" class="btn" onClick={onBrowsers}>
                <Icon name="devices" size={16} />{label("open_browsers")}
              </button>
            </div>
          </Setting>}
          <Setting stack label={label("forget")} hint={label("forget_hint")}>
            {confirm && <p class="hint warn" role="alert">{label("forget_confirm")}</p>}
            <div class="row">
              <button type="button" class="btn danger" disabled={busy} onClick={() => confirm ? void apply(true) : setConfirm(true)}>
                {confirm ? t("editor.confirm") : label("forget")}
              </button>
              {confirm && <button type="button" class="btn" disabled={busy} onClick={() => setConfirm(false)}>{t("profiles.cancel")}</button>}
            </div>
          </Setting>
        </Group>
        <DeviceDiagnostics device={device} />
        {error && <p class="hint warn" role="alert">{label(error === "save" ? "save_failed" : "forget_failed")}</p>}
      </div>
    </Modal>
  );
}

export function CompanionApps({ onBrowsers }: { onBrowsers: () => void }) {
  const [devices, setDevices] = useState<Device[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [pair, setPair] = useState<{ before?: Set<string> } | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [epoch, setEpoch] = useState(0);
  const version = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    let running = false;
    const load = async () => {
      if (running || document.hidden) return;
      const at = version.current;
      running = true;
      try {
        const result = await api<{ devices: Device[] }>("GET", ENDPOINT, undefined, controller.signal);
        if (!controller.signal.aborted && version.current === at) {
          if (!Array.isArray(result.devices)) throw new Error("invalid device list");
          setDevices(result.devices);
          setFailed(false);
        }
      } catch {
        if (!controller.signal.aborted && version.current === at) setFailed(true);
      } finally { running = false; }
    };
    void load();
    const timer = window.setInterval(load, 4000);
    const wake = () => void load();
    document.addEventListener("visibilitychange", wake);
    return () => { controller.abort(); clearInterval(timer); document.removeEventListener("visibilitychange", wake); };
  }, [epoch]);

  const device = devices?.find((d) => d.id === selected);
  const linked = pair?.before && devices?.find((d) => !pair.before?.has(d.id));
  return (
    <>
      <Group id="android-companion" title={label("android")}>
        <Setting label={label("pair_device")} hint={label("pair_hint")}>
          <button type="button" class="btn primary" onClick={() => setPair({ before: devices ? new Set(devices.map((row) => row.id)) : undefined })}><Icon name="plus" size={16} />{label("pair_device")}</button>
        </Setting>
        {failed && <p class="hint warn" role="alert">{label("list_failed")}</p>}
        {!failed && devices === null && <p class="hint" role="status">{label("loading")}</p>}
        {!failed && devices?.length === 0 && <p class="hint" role="status">{label("empty")}</p>}
        {!!devices?.length && <ul class="companion-list">
          {devices.map((d) => (
            <li key={d.id}>
              <div class="companion-device-head">
                <Icon name="devices" size={20} />
                <div class="companion-device-name">
                  <strong>{d.name || d.model || label("unnamed")}</strong>
                  {(d.model && d.model !== d.name || d.transport) && <span class="hint">
                    {[d.model !== d.name ? d.model : "", d.transport ? label(`transport_${d.transport}`) : ""].filter(Boolean).join(" · ")}
                  </span>}
                </div>
                <span class={`companion-status${d.online && !failed ? " on" : ""}`}>
                  {label(failed ? "unknown" : d.online ? "online" : "device_offline")}
                </span>
                <button type="button" class="btn small" disabled={failed} aria-label={t("android.manage_device", { name: d.name || d.model || label("unnamed") })}
                  onClick={() => setSelected(d.id)}>{label("manage")}</button>
              </div>
              {!failed && <Telemetry device={d} />}
            </li>
          ))}
        </ul>}
      </Group>
      <Group id="android-debug" title={label("wired_title")} hint={label("wired_hint")}>
        <AndroidDebugTools />
      </Group>
      {pair && <PairDialog linked={linked || undefined} onClose={() => { setPair(null); setEpoch((n) => n + 1); }} />}
      {device && !failed && <DeviceDialog key={device.id} device={device} onClose={() => setSelected(null)}
        onAction={(action) => {
          version.current++;
          setDevices((old) => old?.map((row) => row.id === device.id ? { ...row, action } : row) ?? []);
        }}
        onBrowsers={() => { setSelected(null); onBrowsers(); }}
        onSaved={(next) => {
          version.current++;
          setDevices((old) => old?.map((row) => row.id === next.id ? next : row) ?? [next]);
        }} onForgot={(id) => {
          version.current++;
          setDevices((old) => old?.filter((row) => row.id !== id) ?? []);
        }} />}
    </>
  );
}
