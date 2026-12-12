import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { api, deck } from "../core/store";
import { Select, Setting } from "./ui";

type Device = { serial: string; state: "device" | "unauthorized" | "offline"; model: string; wireless: boolean; installed?: boolean | null };
type AndroidResult = { devices?: Device[]; error?: string };
type Install = { serial: string; phase: "download" | "install" | "done" | "error"; progress: number; error?: string };
type Status = { adb: boolean; active: string | null; install?: Install | null };
const ERRORS = ["missing", "address", "device", "code", "command", "unavailable", "app", "no_apk", "download", "install"];

export function AndroidDebugTools() {
  const [opened, setOpened] = useState(false);
  const [available, setAvailable] = useState<boolean | undefined>(undefined);
  const [devices, setDevices] = useState<Device[] | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [profile, setProfile] = useState("");
  const [endpoint, setEndpoint] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState(false);
  const [install, setInstall] = useState<Install | null>(null);
  const profiles = deck.value?.profiles ?? [];
  useEffect(() => {
    if (!opened) return;
    const request = new AbortController();
    void api<Status>("GET", "/api/admin/android", undefined, request.signal)
      .then(({ adb, active, install }) => { setAvailable(adb); setActive(active); setInstall(install ?? null); }, () => {});
    return () => request.abort();
  }, [opened]);

  const installing = install?.phase === "download" || install?.phase === "install";
  useEffect(() => {
    if (!installing) return;
    const timer = setInterval(() => {
      void api<Status>("GET", "/api/admin/android").then(async (next) => {
        setInstall(next.install ?? null);
        if (next.install?.phase === "done") setDevices((await api<AndroidResult>("POST", "/api/admin/android", { action: "scan" })).devices ?? []);
      }, () => {});
    }, 700);
    return () => clearInterval(timer);
  }, [installing]);

  async function action(kind: string, extra: object = {}) {
    if (busy) return;
    setBusy(true);
    setError(false);
    setStatus("");
    try {
      const current = await api<Status>("GET", "/api/admin/android");
      setAvailable(current.adb);
      setActive(current.active);
      if (!current.adb && kind !== "stop") return;
      const out = await api<AndroidResult>("POST", "/api/admin/android", { action: kind, ...extra });
      if (out.devices) setDevices(out.devices);
      if (kind === "install") setInstall({ serial: String((extra as { serial: string }).serial), phase: "download", progress: 0 });
      if (kind === "open" && "serial" in extra) {
        setActive(String(extra.serial));
        setStatus(t("android.accept_phone"));
      }
      if (kind === "stop") {
        setActive(null);
        setStatus(t("android.stopped"));
      }
      if (kind === "pair") {
        setEndpoint("");
        setStatus(t("android.paired"));
      }
      if (kind === "connect") {
        setDevices((await api<AndroidResult>("POST", "/api/admin/android", { action: "scan" })).devices ?? []);
        setStatus(t("android.connected"));
      }
    } catch (reason) {
      const msg = (reason as Error).message;
      let key = "command";
      try {
        const parsed = JSON.parse(msg) as AndroidResult;
        if (parsed.error && ERRORS.includes(parsed.error)) key = parsed.error;
      } catch { /* Older servers may return plain text. */ }
      setError(true);
      const errors: Record<string, string> = {
        missing: t("android.error_missing"), address: t("android.error_address"), device: t("android.error_device"),
        code: t("android.error_code"), unavailable: t("android.error_unavailable"), app: t("android.error_app"),
        command: kind === "open" ? t("android.error_open") : t("android.error_command"),
      };
      setStatus(errors[key]);
    } finally {
      if (kind === "pair") setCode("");
      setBusy(false);
    }
  }

  const roster = (wireless: boolean) => {
    const found = devices?.filter((device) => device.wireless === wireless);
    return <>
      <div class="row">
        <button type="button" class="btn" disabled={busy} onClick={() => void action("scan")}>{t("android.scan")}</button>
        {active && <button type="button" class="btn" disabled={busy} onClick={() => void action("stop")}>{t("android.stop")}</button>}
      </div>
      {available === false && <p class="hint">{t("android.error_missing")} <a href="https://developer.android.com/tools/releases/platform-tools" target="_blank" rel="noopener noreferrer">Android Platform Tools</a></p>}
      {found?.length === 0 && <p class="hint">{t("android.no_devices")}</p>}
      {!!found?.length && <Select label={t("android.profile")} value={profile} options={[
        { value: "", label: t("android.default_profile") },
        ...profiles.map((p) => ({ value: p.id, label: p.name })),
      ]} onChange={setProfile} />}
      {found?.map((d) => {
        const mine = install?.serial === d.serial ? install : null;
        const missing = d.state === "device" && d.installed === false && mine?.phase !== "done";
        return <div key={d.serial} class="adb-device">
          <div class="row">
            <span>{d.model || d.serial}</span>
            {d.state !== "device"
              ? <span class="hint">{d.state === "unauthorized" ? t("android.authorize") : t("android.offline")}</span>
              : missing
                ? <button type="button" class="btn primary" disabled={busy || installing} onClick={() => void action("install", { serial: d.serial })}>{t("android.install")}</button>
                : <button type="button" class="btn" disabled={busy || installing} onClick={() => void action("open", { serial: d.serial, profile })}>{t("android.open")}</button>}
          </div>
          {missing && !mine && <p class="hint">{t("android.not_installed")}</p>}
          {mine && <InstallProgress state={mine} />}
        </div>;
      })}
    </>;
  };

  return (
    <>
      <details class="advanced set-more" onToggle={(e) => { if (e.currentTarget.open) setOpened(true); }}>
        <summary><Icon name="chevron-down" size={14} />{t("android.transport_usb")}</summary>
        <Setting id="android-devices" stack label={t("android.usb")} hint={t("android.usb_hint")}>
          {roster(false)}
        </Setting>
      </details>
      <details class="advanced set-more" onToggle={(e) => { if (e.currentTarget.open) setOpened(true); }}>
        <summary><Icon name="chevron-down" size={14} />{t("android.transport_adb-wifi")}</summary>
        <Setting id="android-wireless" stack label={t("android.wireless")} hint={t("android.wireless_hint")}>
          <label for="android-endpoint">{t("android.endpoint")}</label>
          <input id="android-endpoint" value={endpoint} placeholder="192.168.1.12:37123" autoComplete="off" onInput={(e) => setEndpoint(e.currentTarget.value)} />
          <label for="android-code">{t("android.code")}</label>
          <input id="android-code" value={code} type="password" inputMode="numeric" maxLength={6} autoComplete="off" onInput={(e) => setCode(e.currentTarget.value)} />
          <div class="row">
            <button type="button" class="btn" disabled={busy || !endpoint.trim() || !/^\d{6}$/.test(code)} onClick={() => void action("pair", { endpoint: endpoint.trim(), code })}>{t("android.pair")}</button>
            <button type="button" class="btn" disabled={busy || !endpoint.trim() || !!code} onClick={() => void action("connect", { endpoint: endpoint.trim() })}>{t("android.connect")}</button>
          </div>
          {roster(true)}
        </Setting>
      </details>
      {status && <p class={error ? "hint warn" : "hint"} role={error ? "alert" : "status"}>{status}</p>}
    </>
  );
}

function InstallProgress({ state }: { state: Install }) {
  const percent = Math.round(state.progress * 100);
  if (state.phase === "error") {
    const key = ERRORS.includes(state.error ?? "") ? `android.error_${state.error}` : "android.error_download";
    return <p class="hint warn" role="alert">{t(key)}</p>;
  }
  return <div class="adb-install" role="status">
    {state.phase !== "done" && <progress max={100} value={state.phase === "download" ? percent : undefined} />}
    <p class="hint">{state.phase === "download" ? t("android.install_download", { n: percent })
      : state.phase === "install" ? t("android.install_running") : t("android.install_done")}</p>
  </div>;
}
