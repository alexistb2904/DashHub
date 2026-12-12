import type { ComponentChildren } from "preact";
import { Market } from "../edit/Market";
import { useEffect, useRef, useState } from "preact/hooks";
import { OldEngine } from "../core/engine";
import { lang, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { Boot, Logo } from "../core/logo";
import {
  castTo, checkPort, discoverDevices, editorAccent, editorColor, getNetwork, getSettings, loadEditorAccent, restartAndOpen, saveSettings,
  type CastDevice, type Network, type SettingsView,
} from "../core/server";
import { lightAt, type Theme } from "../core/theme";
import { accentOf, api, appearance, applyMode, deck, loadPlugins, plugins, state, systemAccent, type Deck, type PluginInfo } from "../core/store";
import { AccessList, useAccess, WebAddress } from "../edit/Access";
import { PageCode, useCast } from "../edit/Cast";
import { CompanionApps } from "../edit/CompanionApps";
import { AgentHooks } from "../edit/AgentHooks";
import { Fields } from "../edit/Fields";
import { Catalogue, CatalogueState, forYou, pickedLine, useCatalogue, type CatalogueData, type Pack, type Pick } from "../edit/Catalogue";
import { ACCENTS, Switch, ThemeField } from "../edit/ui";
import { EditorAccent, ScreenAccent } from "../edit/Settings";
import { ember } from "../widgets/core";

const STEPS = ["welcome", "linux", "macos", "pc", "hub", "apps", "market", "configure", "done", "theme"] as const;
type Step = (typeof STEPS)[number];
const LABELS: Record<Step, string> = {
  welcome: "setup.welcome", linux: "setup.linux", macos: "setup.mac_title", pc: "setup.this_pc", hub: "setup.screen", apps: "editor.extensions", market: "editor.market_get", configure: "setup.configure_apps", done: "setup.your_deck", theme: "setup.your_theme",
};

type Mode = "cast" | "web" | "app";
type Ctx = {
  view: SettingsView; setView: (v: SettingsView) => void;
  hubLit: boolean; setHubLit: (v: boolean) => void;
  seen: string | null; setSeen: (ip: string | null) => void;
  mode: Mode | null; setMode: (m: Mode) => void;
};

function Choice(props: { on?: boolean; icon?: string; image?: string; mark?: string; title: string; hint?: string; disabled?: boolean; onClick: () => void }) {
  const [failed, setFailed] = useState(false);
  return (
    <button type="button" class={`su-key${props.on ? " on" : ""}`} aria-pressed={props.on} disabled={props.disabled}
      onPointerDown={(e) => ember(e.currentTarget, e)} onClick={props.onClick}>
      <span class="ember" />
      {props.mark ? <span class="su-mark">{props.mark}</span>
        : props.image && !failed ? <img class="su-app-icon" src={props.image} width={28} height={28} alt="" onError={() => setFailed(true)} />
        : <Icon name={props.icon ?? "grid"} size={28} />}
      <span class="su-key-title">{props.title}</span>
      {props.hint && <span class="su-key-hint">{props.hint}</span>}
    </button>
  );
}

function FixedNote({ text }: { text: string }) {
  return <p class="su-note"><Icon name="wifi" size={16} /><span>{text}</span></p>;
}

function Link({ href, children }: { href: string; children: ComponentChildren }) {
  return <a class="su-link" href={href} target="_blank" rel="noreferrer">{children}<Icon name="chevron-right" size={14} /></a>;
}

async function save(patch: Parameters<typeof saveSettings>[0], ctx: Ctx) {
  const v = await saveSettings(patch);
  ctx.setView({ ...v, restart: v.restart || ctx.view.restart });
  return v;
}


function Welcome({ ctx }: { ctx: Ctx }) {
  const s = ctx.view.settings;
  const pick = async (language: string) => {
    await save({ language }, ctx);
    await loadPlugins(); 
  };
  return (
    <>
      <h1>{t("setup.welcome_to_dashhub")}</h1>
      <p class="su-lead">{t("setup.a_screen_near_you_becomes")}</p>
      <OldEngine />
      <h2>{t("setup.language")}</h2>
      <div class="su-keys">
        <Choice on={s.language === "auto"} icon="globe" title={t("setup.system")} hint={ctx.view.languages[ctx.view.system_language]} onClick={() => void pick("auto")} />
        {Object.entries(ctx.view.languages).map(([code, name]) => (
          <Choice key={code} on={s.language === code} mark={code.toUpperCase()} title={name} onClick={() => void pick(code)} />
        ))}
      </div>
    </>
  );
}

type LinuxDeps = {
  linux: boolean; distro?: string; family?: string | null; command?: string; can_install?: boolean;
  missing: { id: string; tool: string; package: string | null }[];
  ok?: boolean; error?: string;
};

const LINUX_ITEMS: Record<string, [icon: string, title: string, hint: string]> = {
  audio: ["volume", "setup.linux_audio", "setup.linux_audio_hint"],
  clipboard: ["copy", "setup.linux_clipboard", "setup.linux_clipboard_hint"],
  focus: ["monitor", "setup.linux_focus", "setup.linux_focus_hint"],
  screen: ["mouse", "setup.linux_screen", "setup.linux_screen_hint"],
  links: ["external", "setup.linux_links", "setup.linux_links_hint"],
  dialog: ["folder", "setup.linux_dialog", "setup.linux_dialog_hint"],
  ping: ["wifi", "setup.linux_ping", "setup.linux_ping_hint"],
  uinput: ["keyboard", "setup.linux_uinput", "setup.linux_uinput_hint"],
};

function LinuxStep({ deps, setDeps }: { deps: LinuxDeps; setDeps: (d: LinuxDeps) => void }) {
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const install = async () => {
    setBusy(true);
    try {
      setDeps(await api<LinuxDeps>("POST", "/api/admin/linux/install"));
    } catch (e) {
      setDeps({ ...deps, ok: false, error: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };
  const copy = async () => {
    await navigator.clipboard.writeText(deps.command ?? "");
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };
  const tools = deps.missing.filter((m) => !m.package && m.id !== "uinput").map((m) => m.tool);
  return (
    <>
      <h1>{t("setup.linux_title")}</h1>
      {deps.missing.length ? <>
        <p class="su-lead">{t("setup.linux_lead", { distro: deps.distro ?? "Linux" })}</p>
        <ul class="su-deps">
          {deps.missing.map((m) => {
            const [icon, title, hint] = LINUX_ITEMS[m.id] ?? ["settings", m.tool, ""];
            return (
              <li key={m.id}>
                <Icon name={icon} size={20} />
                <span><strong>{t(title)}</strong>{hint && t(hint)}</span>
                <code dir="ltr">{m.package ?? m.tool}</code>
              </li>
            );
          })}
        </ul>
        {deps.can_install && (
          <div class="su-row">
            <button type="button" class="btn primary" disabled={busy} onClick={() => void install()}>
              <Icon name="download" size={16} />{busy ? t("setup.linux_installing") : t("setup.linux_install")}
            </button>
          </div>
        )}
        {busy && <p class="su-hint" role="status">{t("setup.linux_password")}</p>}
        {deps.ok === false && <p class="su-hint warn" role="alert">
          {deps.error === "cancelled" ? t("setup.linux_cancelled") : t("setup.linux_failed")}
        </p>}
        {deps.ok && <p class="su-hint" role="status">{t("setup.linux_partial")}</p>}
        {deps.ok === false && deps.error && deps.error !== "cancelled" && <pre class="su-cmd su-cmd-log" dir="ltr">{deps.error}</pre>}
        {deps.command && <>
          <h2>{t("setup.linux_or_run")}</h2>
          <div class="su-cmd-box">
            <pre class="su-cmd" dir="ltr">{deps.command}</pre>
            <button type="button" class="btn ghost" onClick={() => void copy()}>
              <Icon name={copied ? "check" : "copy"} size={16} />{copied ? t("setup.linux_copied") : t("setup.linux_copy")}
            </button>
          </div>
        </>}
        {tools.length > 0 && !deps.family && <p class="su-hint">{t("setup.linux_unknown", { tools: tools.join(", ") })}</p>}
        <p class="su-note"><Icon name="alert" size={16} /><span>{t("setup.linux_skip_note")}</span></p>
      </> : <p class="su-ok"><Icon name="check" size={16} />{t("setup.linux_all_set")}</p>}
    </>
  );
}

type MacPermissions = { macos: boolean; arch?: string; accessibility?: boolean; screen?: boolean | null };
type AutomationResult = { automation: "granted" | "denied" | "unknown" | "not_running" };

function MacStep({ status, setStatus }: { status: MacPermissions; setStatus: (value: MacPermissions) => void }) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [media, setMedia] = useState<Record<string, AutomationResult["automation"]>>({});
  const refresh = async () => {
    try { setStatus(await api<MacPermissions>("GET", "/api/admin/macos/permissions")); }
    catch { setError(t("setup.mac_check_failed")); }
  };
  useEffect(() => {
    const onFocus = () => { void refresh(); };
    window.addEventListener("focus", onFocus);
    const timer = window.setInterval(onFocus, 3000);
    return () => { window.removeEventListener("focus", onFocus); window.clearInterval(timer); };
  }, []);
  const act = async (action: string, target?: string) => {
    setBusy(target ?? action);
    setError("");
    try {
      if (action === "automation") {
        const result = await api<AutomationResult>("POST", "/api/admin/macos/permissions", { action, target });
        if (target) setMedia((old) => ({ ...old, [target]: result.automation }));
      } else {
        setStatus(await api<MacPermissions>("POST", "/api/admin/macos/permissions", { action, target }));
      }
    } catch { setError(t("setup.mac_check_failed")); }
    finally { setBusy(""); }
  };
  const chip = status.arch === "arm64" ? "Apple Silicon" : status.arch === "x86_64" ? "Intel" : status.arch ?? "macOS";
  const automationLabels = { granted: "setup.mac_granted", denied: "setup.mac_denied", unknown: "setup.mac_unknown", not_running: "setup.mac_not_running" } as const;
  const button = (label: string, action: string, target?: string) =>
    <button type="button" class="btn" disabled={!!busy} onClick={() => void act(action, target)}>{t(label)}</button>;
  return <>
    <h1>{t("setup.mac_title")}</h1>
    <p class="su-lead">{t("setup.mac_intro")}</p>
    <p class="su-hint">{t("setup.mac_chip", { chip })}</p>
    <section class="su-app-config">
      <header><Icon name="keyboard" size={23} /><h2>{t("setup.mac_accessibility")}</h2></header>
      <p class="su-hint">{t("setup.mac_accessibility_hint")}</p>
      <p class={status.accessibility ? "su-ok" : "su-hint warn"} role="status">{t(status.accessibility ? "setup.mac_granted" : "setup.mac_not_granted")}</p>
      <div class="su-row">{button("setup.mac_request", "accessibility")}{button("setup.mac_open_settings", "open", "accessibility")}</div>
    </section>
    <section class="su-app-config">
      <header><Icon name="wifi" size={23} /><h2>{t("setup.mac_network")}</h2></header>
      <p class="su-hint">{t("setup.mac_network_hint")}</p>
      <div class="su-row">{button("setup.mac_open_settings", "open", "network")}</div>
    </section>
    <section class="su-app-config">
      <header><Icon name="music" size={23} /><h2>{t("setup.mac_automation")}</h2></header>
      <p class="su-hint">{t("setup.mac_automation_hint")}</p>
      {(["music", "spotify"] as const).map((id) => <div key={id} class="su-row">
        {button(id === "music" ? "setup.mac_allow_music" : "setup.mac_allow_spotify", "automation", id)}
        {media[id] && <span class="su-hint" role="status">{t(automationLabels[media[id]])}</span>}
      </div>)}
      <div class="su-row">{button("setup.mac_open_settings", "open", "automation")}</div>
    </section>
    <section class="su-app-config">
      <header><Icon name="monitor" size={23} /><h2>{t("setup.mac_screen")}</h2></header>
      <p class="su-hint">{t("setup.mac_screen_hint")}</p>
      {status.screen !== null && status.screen !== undefined && <p class="su-hint" role="status">{t(status.screen ? "setup.mac_granted" : "setup.mac_not_granted")}</p>}
      <div class="su-row">{button("setup.mac_open_settings", "open", "screen")}</div>
    </section>
    <section class="su-app-config">
      <header><Icon name="folder" size={23} /><h2>{t("setup.mac_files")}</h2></header>
      <p class="su-hint">{t("setup.mac_files_hint")}</p>
      <div class="su-row">{button("setup.mac_open_settings", "open", "files")}</div>
    </section>
    <section class="su-app-config">
      <header><Icon name="settings" size={23} /><h2>{t("setup.mac_login")}</h2></header>
      <p class="su-hint">{t("setup.mac_login_hint")}</p>
      <div class="su-row">{button("setup.mac_open_settings", "open", "login")}</div>
    </section>
    <p class="su-note"><Icon name="alert" size={16} /><span>{t("setup.mac_skip_note")}</span></p>
    <div class="su-row"><button type="button" class="btn" disabled={!!busy} onClick={() => void refresh()}>{t("setup.mac_refresh")}</button></div>
    {busy && <p class="su-hint" role="status">{t("setup.mac_wait_for_system")}</p>}
    {error && <p class="su-error" role="alert">{error}</p>}
  </>;
}

function ThisPc({ ctx, onReady }: { ctx: Ctx; onReady: (save: () => Promise<void>) => void }) {
  const s = ctx.view.settings;
  const [net, setNet] = useState<Network | null>(null);
  const [pcIp, setPcIp] = useState(s.pc_ip);
  const [port, setPort] = useState(String(s.port));
  const [free, setFree] = useState<boolean | null>(null);
  useEffect(() => void getNetwork().then(setNet), []);
  useEffect(() => {
    const id = setTimeout(() => void checkPort(Number(port) || 0).then((r) => setFree(r.free)), 250);
    return () => clearTimeout(id);
  }, [port]);
  onReady(async () => {
    const n = Number(port);
    if (!Number.isInteger(n) || n < 1024 || n > 65535 || free === false) {
      throw new Error(t("setup.this_port_cant_be_used_pick"));
    }
    if (pcIp !== s.pc_ip || n !== s.port) await save({ pc_ip: pcIp, port: n }, ctx);
  });
  const others = (net?.interfaces ?? []).filter((i) => i.ip !== net?.detected);
  return (
    <>
      <h1>{t("setup.this_pc")}</h1>
      <p class="su-lead">{t("setup.the_screen_loads_its_pages_from")}</p>
      <h2>{t("setup.this_pcs_address")}</h2>
      <div class="su-keys">
        <Choice on={pcIp === "auto"} icon="monitor" title={net?.detected ?? "…"} hint={t("setup.automatic")} onClick={() => setPcIp("auto")} />
        {others.map((i) => <Choice key={i.ip} on={pcIp === i.ip} icon="plug" title={i.ip} hint={i.name} onClick={() => setPcIp(i.ip)} />)}
      </div>
      <FixedNote text={t("setup.if_you_can_give_this_pc")} />
      <h2>{t("setup.port")}</h2>
      <div class="su-row">
        <input class="su-port" inputMode="numeric" aria-label={t("setup.port")} value={port} onInput={(e) => setPort(e.currentTarget.value.replace(/\D/g, ""))} />
        <button type="button" class="btn" onClick={() => void checkPort("random").then((r) => setPort(String(r.port)))}>{t("setup.random")}</button>
      </div>
      <p class={`su-hint${free === false ? " warn" : ""}`}>
        {free === false ? t("setup.another_app_already_uses_this_port") : t("setup.only_change_the_port_if_it")}
      </p>
    </>
  );
}

/** Saves the Cast screens picked here, keeping what each one already showed. */
function saveScreens(ips: string[], ctx: Ctx, names: Record<string, string>) {
  const before = ctx.view.settings.casts;
  const casts = ips.map((ip) => before.find((c) => c.ip === ip) ?? { ip, name: names[ip] ?? "", show: "" });
  const same = casts.length === before.length && casts.every((c, i) => c.ip === before[i].ip);
  return same ? Promise.resolve() : save({ casts }, ctx);
}

function useDevices(onFound?: (found: CastDevice[]) => void) {
  const [devices, setDevices] = useState<CastDevice[] | null>(null);
  const [scanning, setScanning] = useState(false);
  const scan = async () => {
    setScanning(true);
    try {
      const found = (await discoverDevices()).devices;
      setDevices(found);
      onFound?.(found);
    } finally {
      setScanning(false);
    }
  };
  useEffect(() => void scan(), []);
  return { devices, scanning, scan };
}

function Scanning() {
  return (
    <div class="su-key su-scan" role="status">
      <span class="su-radar" aria-hidden="true"><i /><i /><i /><Icon name="monitor" size={24} /></span>
      <span class="su-key-title">{t("setup.searching")}</span>
      <span class="su-key-hint">{t("setup.this_takes_a_few_seconds")}</span>
    </div>
  );
}

/** Nothing answered the search: the two ways forward, instead of a button that can't be pressed. */
function NoneFound({ ctx, scan }: { ctx: Ctx; scan: () => unknown }) {
  return (
    <div class="su-row">
      <button type="button" class="btn primary" onClick={() => void scan()}><Icon name="refresh" size={16} />{t("setup.search_again")}</button>
      <button type="button" class="btn" onClick={() => ctx.setMode("web")}><Icon name="globe" size={16} />{t("setup.use_a_browser_instead")}</button>
    </div>
  );
}

function CastPick({ ctx, ip, setIp, names }: { ctx: Ctx; ip: string; setIp: (ip: string) => void; names: Record<string, string> }) {
  const [manual, setManual] = useState(false);
  const [test, setTest] = useState<"idle" | "busy" | "ok" | "fail">("idle");
  const { devices, scanning, scan } = useDevices((found) => {
    for (const d of found) names[d.ip] = d.name;
    const touch = found.filter((d) => d.touch);
    if (!ip && touch.length === 1) setIp(touch[0].ip);
  });
  const show = async () => {
    setTest("busy");
    try {
      await saveScreens([ip], ctx, names);
      const r = await castTo(ip);
      setTest(r.ok ? "ok" : "fail");
      if (r.ok) ctx.setHubLit(true);
    } catch {
      setTest("fail");
    }
  };
  const known = devices?.some((d) => d.ip === ip);
  const typed = manual || (!!ip && devices !== null && !known);
  return (
    <>
      <p class="su-hint">{t("setup.dashhub_looks_for_cast_devices")}</p>
      <h2>{scanning ? t("setup.searching_the_network") : t("setup.devices_found")}</h2>
      <div class="su-keys" aria-busy={scanning}>
        {scanning && <Scanning />}
        {(devices ?? []).map((d) => (
          <Choice key={d.ip} on={ip === d.ip} icon={d.screen ? "monitor" : "volume"} title={d.name} disabled={!d.screen}
            hint={!d.screen ? t("setup.no_screen") : d.touch ? d.ip : t("setup.display_only_ip", { ip: d.ip })}
            onClick={() => { setIp(d.ip); setManual(false); setTest("idle"); }} />
        ))}
        <Choice on={typed} icon="plus" title={t("setup.enter_an_address")} hint={t("setup.if_yours_isnt_listed")} onClick={() => setManual(true)} />
      </div>
      {devices?.length === 0 && !scanning && <p class="su-hint">{t("setup.no_device_found_check_that_the")}</p>}
      {typed && (
        <div class="su-row">
          <input class="su-port" inputMode="decimal" placeholder="192.168.1.20" aria-label={t("setup.cast_device_address")} value={ip}
            onInput={(e) => { setIp(e.currentTarget.value.trim()); setTest("idle"); }} />
        </div>
      )}
      {devices?.length === 0 && !scanning && !typed ? <NoneFound ctx={ctx} scan={scan} /> : (
        <div class="su-row">
          <button type="button" class={`btn${ctx.hubLit ? "" : " primary"}`} disabled={!ip || test === "busy"} onClick={() => void show()}>
            <Icon name="play" size={16} />{test === "busy" ? t("setup.showing") : t("setup.show_it_on_the_device")}
          </button>
          <button type="button" class="btn ghost" disabled={scanning} onClick={() => void scan()}>{scanning ? t("setup.searching") : t("setup.search_again")}</button>
        </div>
      )}
      {test === "ok" && <p class="su-ok"><Icon name="check" size={16} />{t("setup.the_page_is_showing_on_your")}</p>}
      {test === "fail" && <CastFailed ip={ip} />}
      <FixedNote text={t("setup.do_the_same_for_the_cast")} />
    </>
  );
}

function CastPickMany({ ctx, ips, setIps, names }: { ctx: Ctx; ips: string[]; setIps: (ips: string[]) => void; names: Record<string, string> }) {
  const [manual, setManual] = useState(false);
  const [draft, setDraft] = useState("");
  const [test, setTest] = useState<Record<string, "busy" | "ok" | "fail">>({});
  const { devices, scanning, scan } = useDevices((found) => found.forEach((d) => (names[d.ip] = d.name)));
  const toggle = (ip: string) => {
    setIps(ips.includes(ip) ? ips.filter((x) => x !== ip) : [...ips, ip]);
    setTest(({ [ip]: _, ...rest }) => rest);
  };
  const add = () => {
    const ip = draft.trim();
    if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)) return;
    if (!ips.includes(ip)) setIps([...ips, ip]);
    setDraft("");
  };
  const show = async () => {
    setTest(Object.fromEntries(ips.map((ip) => [ip, "busy"])));
    try {
      await saveScreens(ips, ctx, names);
    } catch {
      return setTest(Object.fromEntries(ips.map((ip) => [ip, "fail"])));
    }
    await Promise.all(ips.map(async (ip) => {
      const r = await castTo(ip).catch(() => ({ ok: false }));
      setTest((now) => ({ ...now, [ip]: r.ok ? "ok" : "fail" }));
      if (r.ok) ctx.setHubLit(true);
    }));
  };
  const state = (ip: string) => test[ip] === "ok" ? t("setup.cast_phase_showing") : test[ip] === "fail" ? t("setup.no_answer") : test[ip] === "busy" ? t("setup.showing") : undefined;
  const typed = ips.filter((ip) => !devices?.some((d) => d.ip === ip));
  const failed = ips.find((ip) => test[ip] === "fail");
  const busy = Object.values(test).includes("busy");
  return (
    <>
      <p class="su-hint">{t("setup.tick_every_screen")}</p>
      <h2>{scanning ? t("setup.searching_the_network") : t("setup.devices_found")}</h2>
      <div class="su-keys" aria-busy={scanning}>
        {scanning && <Scanning />}
        {(devices ?? []).map((d) => (
          <Choice key={d.ip} on={ips.includes(d.ip)} icon={d.screen ? "monitor" : "volume"} title={d.name} disabled={!d.screen}
            hint={!d.screen ? t("setup.no_screen") : state(d.ip) ?? d.ip} onClick={() => toggle(d.ip)} />
        ))}
        {typed.map((ip) => <Choice key={ip} on icon="monitor" title={ip} hint={state(ip) ?? t("setup.typed_address")} onClick={() => toggle(ip)} />)}
        <Choice on={manual} icon="plus" title={t("setup.enter_an_address")} hint={t("setup.if_yours_isnt_listed")} onClick={() => setManual(true)} />
      </div>
      {devices?.length === 0 && !scanning && <p class="su-hint">{t("setup.no_device_found_check_that_the")}</p>}
      {manual && (
        <div class="su-row">
          <input class="su-port" inputMode="decimal" placeholder="192.168.1.20" aria-label={t("setup.cast_device_address")} value={draft}
            onInput={(e) => setDraft(e.currentTarget.value)} onKeyDown={(e) => e.key === "Enter" && add()} />
          <button type="button" class="btn" onClick={add}><Icon name="plus" size={16} />{t("setup.add_screen")}</button>
        </div>
      )}
      {devices?.length === 0 && !scanning && !ips.length && !manual ? <NoneFound ctx={ctx} scan={scan} /> : (
        <div class="su-row">
          <button type="button" class={`btn${ctx.hubLit ? "" : " primary"}`} disabled={!ips.length || busy} onClick={() => void show()}>
            <Icon name="play" size={16} />{busy ? t("setup.showing") : t("setup.show_it_on_n_screens", { n: ips.length })}
          </button>
          <button type="button" class="btn ghost" disabled={scanning} onClick={() => void scan()}>{scanning ? t("setup.searching") : t("setup.search_again")}</button>
        </div>
      )}
      {failed && <CastFailed ip={failed} />}
      <p class="su-note"><Icon name="layers" size={16} /><span>{t("setup.each_screen_follows_the_pc_for_now")}</span></p>
      <FixedNote text={t("setup.do_the_same_for_the_cast")} />
    </>
  );
}

/** After a failed test: say what was checked, and offer the page address as a QR code instead. */
function CastFailed({ ip }: { ip: string }) {
  const { cast } = useCast(5000);
  const screen = cast?.casts.find((c) => c.ip === ip);
  const why = screen?.reachable === false ? t("setup.the_device_doesnt_answer_at_ip", { ip })
    : screen?.reachable ? t("setup.the_device_answers_but_refused_the_cast") : t("setup.the_device_didnt_answer_check_that");
  return (
    <>
      <p class="su-hint warn" role="alert">{why}</p>
      {cast && <PageCode url={cast.url} />}
    </>
  );
}

function BrowserPick({ ctx }: { ctx: Ctx }) {
  const s = ctx.view.settings;
  const [live, refreshAccess] = useAccess();
  const [net, setNet] = useState<Network | null>(null);
  useEffect(() => void getNetwork().then(setNet), []);
  const allowed = live.connected.find((ip) => s.clients.some((c) => c.ip === ip)) ?? (s.others !== "none" ? live.connected[0] : undefined);
  useEffect(() => ctx.setSeen(allowed ?? null), [allowed]);
  return (
    <>
      <h2>{t("access.address_to_open")}</h2>
      <WebAddress view={ctx.view} detected={net?.detected} bare />
      <p class="su-hint">{t("setup.echo_show_hint")}</p>
      <h2>{t("access.who_can_use_it")}</h2>
      <p class="su-hint su-hint-top">{t("access.only_devices_you_allow")}</p>
      <AccessList settings={s} live={live} onSave={(patch) => save(patch, ctx)} refresh={refreshAccess} />
      <FixedNote text={t("access.dashhub_recognizes_devices_by_their_ip")} />
    </>
  );
}

function Hub({ ctx, onReady }: { ctx: Ctx; onReady: (save: () => Promise<void>) => void }) {
  const s = ctx.view.settings;
  const [ip, setIp] = useState(s.hub_ip);
  const [many, setMany] = useState(s.casts.length > 1);
  const [ips, setIps] = useState(s.casts.map((c) => c.ip));
  const names = useRef<Record<string, string>>({});
  onReady(async () => {
    if (ctx.mode !== "cast") return;
    if (many) await saveScreens(ips, ctx, names.current);
    else if (ip) await saveScreens([ip], ctx, names.current);
  });
  return (
    <>
      <h1>{t("setup.your_screen")}</h1>
      <p class="su-lead">{t("setup.dashhub_shows_up_on_a_cast")}</p>
      <div class="su-keys">
        <Choice on={ctx.mode === "cast"} icon="broadcast" title={t("setup.cast_device")} hint={t("setup.nest_hub_chromecast_tv")} onClick={() => ctx.setMode("cast")} />
        <Choice on={ctx.mode === "web"} icon="globe" title={t("setup.web_browser")} hint={t("setup.tablet_phone_other_pc")} onClick={() => ctx.setMode("web")} />
        <Choice on={ctx.mode === "app"} icon="smartphone" title={t("setup.android_app")} hint={t("setup.android_app_hint")} onClick={() => ctx.setMode("app")} />
      </div>
      {ctx.mode === "app" && <CompanionApps />}
      {ctx.mode === "web" && <BrowserPick ctx={ctx} />}
      {ctx.mode === "cast" && <>
        <h2>{t("setup.how_many_screens")}</h2>
        <div class="su-keys">
          <Choice on={!many} icon="monitor" title={t("setup.one_screen")} hint={t("setup.one_screen_hint")} onClick={() => setMany(false)} />
          <Choice on={many} icon="layers" title={t("setup.several_screens")} hint={t("setup.several_screens_hint")} onClick={() => setMany(true)} />
        </div>
        {many ? <CastPickMany ctx={ctx} ips={ips} setIps={setIps} names={names.current} /> : <CastPick ctx={ctx} ip={ip} setIp={setIp} names={names.current} />}
      </>}
    </>
  );
}

type Starter = "keep" | "blank" | "catalogue";

const APPS: Record<string, string> = {
  discord: "discord", agents: "bot", obs: "record", streamlabs: "video", twitch: "twitch", youtube: "youtube",
  media: "music", spotify: "spotify", sonar: "headphones", homeassistant: "home", elgato: "sun", hue: "lightbulb", weather: "cloud-sun",
};
type Detection = Record<string, { detected: boolean; configured: boolean; app?: { path: string; process: string } }>;
type Ready = (save: () => Promise<void>) => void;

function iconFor(p: PluginInfo) {
  return APPS[p.id] ?? p.icon;
}

function configurableApps(apps: string[]) {
  return apps.filter((id) => id === "agents" || plugins.value.find((p) => p.id === id)?.settings?.length);
}

function AppSelection({ ctx, onReady, onApply, selections, setSelection }: {
  ctx: Ctx; onReady: Ready; onApply: (apps: string[]) => void; selections: Record<string, boolean>;
  setSelection: (id: string, selected: boolean) => void;
}) {
  const [results, setResults] = useState<Detection | null>(null);
  const [query, setQuery] = useState("");
  useEffect(() => {
    let live = true;
    api<Detection>("GET", "/api/admin/setup/apps").then(
      (found) => { if (live) setResults(found); },
      () => { if (live) setResults({}); },
    );
    return () => { live = false; };
  }, []);
  const available = plugins.value.filter((p) => !p.builtin && !p.removable && !p.load_error).sort((a, b) =>
    Number(!!results?.[b.id]?.detected) - Number(!!results?.[a.id]?.detected) || a.name.localeCompare(b.name, locale()));
  const checked = (p: PluginInfo) => selections[p.id] ?? (p.enabled || (!ctx.view.settings.onboarded &&
    !ctx.view.settings.disabled.includes(p.id) && !!results?.[p.id]?.detected));
  const needle = query.trim().toLocaleLowerCase(locale());
  const shown = available.filter((p) => `${p.name} ${p.description}`.toLocaleLowerCase(locale()).includes(needle));
  onReady(async () => {
    const chosen = available.filter(checked).map((p) => p.id);
    for (const p of available) {
      // Keep existing choices on a reopened wizard unless the owner changes them here.
      if ((ctx.view.settings.onboarded || !results) && selections[p.id] === undefined) continue;
      const enabled = chosen.includes(p.id);
      if (p.enabled !== enabled) await api("PUT", `/api/admin/plugin/${p.id}`, { enabled });
    }
    await loadPlugins();
    onApply(chosen.filter((id) => id in APPS || selections[id] === true || plugins.value.find((p) => p.id === id)?.missing?.length));
  });
  return (
    <>
      <h1>{t("editor.extensions")}</h1>
      <p class="su-lead">{t("setup.apps_intro")}</p>
      <input type="search" class="search" value={query} aria-label={t("editor.search_extensions")}
        placeholder={t("editor.search_extensions")} onInput={(e) => setQuery(e.currentTarget.value)} />
      <div class="su-choices">
        {shown.map((p) => {
          const result = results?.[p.id];
          const image = result?.app && `/api/admin/app-icon?${new URLSearchParams(result.app)}`;
          return <Choice key={p.id} on={!!checked(p)} icon={iconFor(p)} image={image} title={p.id === "media" ? t("setup.mac_media") : p.name}
            hint={result?.detected ? t("setup.detected") : result?.configured ? t("setup.already_enabled") : undefined}
            onClick={() => setSelection(p.id, !checked(p))} />;
        })}
      </div>
      {!shown.length && <p class="su-hint">{t("editor.nothing_matches_query", { query })}</p>}
      {!results && <p class="su-hint" role="status">{t("setup.detecting_apps")}</p>}
    </>
  );
}

function DiscordGuide() {
  return (
    <>
      <p class="su-hint">{t("setup.discord_intro")}</p>
      <ol class="su-steps">
        <li>{t("setup.open_the_discord_developer_portal_and")} <Link href="https://discord.com/developers/applications">{t("setup.open_the_portal")}</Link></li>
        <li>{t("setup.discord_new_application")}</li>
        <li>{t("setup.discord_open_oauth2")}</li>
        <li>{t("setup.in_oauth2_add_the_redirect_url", { url: "http://localhost" })}</li>
        <li>{t("setup.still_in_oauth2_copy_the_client")}</li>
        <li>{t("setup.discord_public_client")}</li>
        <li>{t("setup.discord_then_opens_a_window_on")}</li>
      </ol>
      <p class="su-hint">{t("setup.discord_full_guide")} <Link href="https://dashhub.alexistb.com/docs/discord">{t("setup.open_the_guide")}</Link></p>
    </>
  );
}

function ConfigureApps({ apps, onReady }: { apps: string[]; onReady: Ready }) {
  const [drafts, setDrafts] = useState<Record<string, Record<string, any>>>({});
  const [current, setCurrent] = useState(apps[0]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const timer = window.setInterval(() => { void loadPlugins().catch(() => {}); }, 3000);
    return () => window.clearInterval(timer);
  }, []);
  const selected = plugins.value.filter((p) => apps.includes(p.id));
  const p = selected.find((item) => item.id === current) ?? selected[0];
  const saveDraft = async (id: string) => {
    if (!drafts[id]) return;
    await api("PUT", `/api/admin/plugin/${id}`, { config: drafts[id] });
    await loadPlugins();
    setDrafts((value) => Object.fromEntries(Object.entries(value).filter(([pid]) => pid !== id)));
  };
  onReady(async () => {
    for (const id of apps) await saveDraft(id);
  });
  return (
    <>
      <h1>{t("setup.configure_apps")}</h1>
      <p class="su-lead">{t("setup.configure_intro")}</p>
      <div class="su-app-tabs" role="group" aria-label={t("setup.apps")}>
        {selected.map((item) => <button key={item.id} type="button" class={`btn${item.id === p?.id ? " primary" : ""}`}
          aria-pressed={item.id === p?.id} onClick={() => { setCurrent(item.id); setError(""); }}>
          <Icon name={iconFor(item)} size={18} />{item.name}
        </button>)}
      </div>
      {p && (
        <section class="su-app-config" key={p.id}>
          <header><Icon name={iconFor(p)} size={23} /><h2>{p.name}</h2></header>
          {p.id === "discord" && <DiscordGuide />}
          {p.id === "media" && <p class="su-hint">{t("setup.mac_automation_hint")}</p>}
          {p.setup_help && <p class="su-hint">{p.setup_help}</p>}
          {p.settings?.length ? <Fields fields={p.settings} values={{ ...p.config, ...drafts[p.id] }}
            onChange={(patch) => setDrafts((value) => ({ ...value, [p.id]: { ...value[p.id], ...patch } }))} /> : null}
          {p.secrets_set?.length ? <p class="su-hint">{t("editor.a_secret_is_already_saved_its")}</p> : null}
          {p.settings?.length ? <div class="su-row">
            <button type="button" class="btn" disabled={!drafts[p.id] || saving} onClick={async () => {
              setSaving(true);
              setError("");
              try { await saveDraft(p.id); } catch (e) { setError((e as Error).message); } finally { setSaving(false); }
            }}><Icon name="check" size={16} />{t("editor.save")}</button>
            {p.id === "spotify" && <Link href="/p/spotify/setup">{t("setup.sign_in_spotify")}</Link>}
          </div> : null}
          {p.status && <p class="su-hint" role="status">{p.status}</p>}
          {error && <p class="su-error" role="alert">{error}</p>}
          {p.id === "agents" && <AgentHooks />}
        </section>
      )}
    </>
  );
}

function ThemeStep({ ctx, accent, setAccent, theme, setTheme }: {
  ctx: Ctx; accent: string; setAccent: (c: string) => void; theme: Theme; setTheme: (next: Theme) => void;
}) {
  return (
    <>
      <h1>{t("setup.your_theme")}</h1>
      <p class="su-lead">{t("setup.theme_intro")}</p>
      <h2>{t("editor.theme")}</h2>
      <ThemeField theme={theme} set={setTheme} />
      <h2>{t("settings.screen_accent")}</h2>
      <ScreenAccent value={accent} onChange={setAccent} />
      <h2>{t("settings.editor_accent")}</h2>
      <EditorAccent screens={accentOf({ accent })!} />
      <p class="su-hint">{editorAccent.value === "system" && systemAccent.value
        ? t("setup.windows_colors", { os: appearance.value?.os ?? "Windows" }) : t("settings.editor_accent_hint")}</p>
      {ctx.view.managed && (
        <label class="su-switch">
          <Switch checked={ctx.view.settings.autostart} label={t("setup.start_dashhub_when_you_sign_in")}
            onChange={(autostart) => void save({ autostart }, ctx)} />
          <span>{t("setup.start_dashhub_when_you_sign_in_2")}</span>
        </label>
      )}
    </>
  );
}

function DeckStep({ ctx, starter, setStarter, pick, setPick, onData }: {
  ctx: Ctx; starter: Starter; setStarter: (mode: Starter) => void; pick: Pick; setPick: (pick: Pick) => void;
  onData: (data: CatalogueData | null) => void;
}) {
  const { data, error, retry } = useCatalogue();
  const onboarded = ctx.view.settings.onboarded;
  useEffect(() => onData(data), [data]);
  // A first run starts on the profile that best fits the apps found, its pages already picked.
  useEffect(() => {
    if (!data || onboarded || pick.templates.length || starter !== "catalogue") return;
    const best = forYou(data)[0];
    if (best) setPick({ templates: best.pages, pack: best.id });
  }, [data]);
  const choose = (next: Pick) => { setPick(next); setStarter("catalogue"); };
  const usePack = (pack: Pack) => {
    const before = data?.profiles.find((p) => p.id === pick.pack);
    const kept = pick.templates.filter((id) => !before?.pages.includes(id));
    if (starter === "catalogue" && pick.pack === pack.id) return choose({ templates: kept });
    choose({ templates: [...pack.pages, ...kept.filter((id) => !pack.pages.includes(id))], pack: pack.id });
  };
  return (
    <>
      <h1>{t("setup.your_deck")}</h1>
      <p class="su-lead">{t("setup.catalogue_intro")}</p>
      <div class="su-alts" role="group" aria-label={t("setup.other_starts")}>
        {onboarded && (
          <button type="button" class={`su-alt${starter === "keep" ? " on" : ""}`} aria-pressed={starter === "keep"} onClick={() => setStarter("keep")}>
            <Icon name="grid" size={18} />{t("setup.keep_my_pages")}
          </button>
        )}
        <button type="button" class={`su-alt${starter === "blank" ? " on" : ""}`} aria-pressed={starter === "blank"} onClick={() => setStarter("blank")}>
          <Icon name="plus" size={18} />{t("setup.blank_page")}
        </button>
      </div>
      {data ? (
        <Catalogue data={data} pick={starter === "catalogue" ? pick : { templates: [] }} onPick={choose} start={pick.pack}
          packAction={{
            label: (p) => t(starter === "catalogue" && pick.pack === p.id ? "editor.catalogue_profile_chosen" : "editor.catalogue_use_profile"),
            on: (p) => starter === "catalogue" && pick.pack === p.id, run: usePack,
          }} />
      ) : <CatalogueState error={error} retry={retry} />}
      {onboarded && starter !== "keep" && <p class="su-hint">{t("setup.your_current_pages_are_kept_in")}</p>}
    </>
  );
}

function HubPreview({ ctx, step }: { ctx: Ctx; step: Step }) {
  const s = ctx.view.settings;
  const lit = ctx.hubLit || !!ctx.seen;
  const tips: Partial<Record<Step, string>> = {
    pc: t("setup.only_the_devices_you_allow_can"),
    hub: ctx.mode === "cast" ? t("setup.once_the_page_shows_on_a") : ctx.mode === "app" ? t("setup.app_tip") : ctx.mode ? t("setup.a_device_allowed_to_view") : undefined,
    done: t("setup.the_deck_you_pick_shows_here"),
  };
  return (
    <aside class="su-hub" aria-label={t("setup.screen_preview")}>
      <div class={`su-device${lit ? " lit" : ""}`}>
        <div class="su-screen">
          {lit
            ? <iframe src="/" title={t("setup.screen_preview")} tabIndex={-1} aria-hidden="true" />
            : <span class="su-screen-empty">{t("setup.your_pages_will_show_up_here")}</span>}
        </div>
      </div>
      <p class="su-device-state">
        <span class={`su-dot${lit ? " on" : ""}`} />
        {ctx.hubLit ? (s.casts.length > 1 ? t("setup.showing_on_n_screens", { n: s.casts.length }) : t("setup.showing_on_ip", { ip: s.hub_ip }))
          : ctx.seen ? t("setup.open_on_ip", { ip: ctx.seen })
          : s.hub_ip ? t("setup.device_selected_ip", { ip: s.hub_ip }) : t("setup.no_screen_yet")}
      </p>
      {tips[step] && <p class="su-tip">{tips[step]}</p>}
    </aside>
  );
}

export function Setup() {
  const [view, setView] = useState<SettingsView | null>(null);
  const [index, setIndex] = useState(0);
  const [reached, setReached] = useState(0);
  const [hubLit, setHubLit] = useState(false);
  const [seen, setSeen] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode | null>(null);
  const [selections, setSelections] = useState<Record<string, boolean>>({});
  const apps = useRef<string[]>([]);
  const [starter, setStarter] = useState<Starter>("catalogue");
  const [pick, setPick] = useState<Pick>({ templates: [] });
  const [catalogue, setCatalogue] = useState<CatalogueData | null>(null);
  // A first run starts on the Windows light or dark choice, until the owner picks something else.
  const auto = view && !view.settings.onboarded ? appearance.value : undefined;
  const [picked, setAccent] = useState<string | null>(null);
  const accent = picked ?? deck.value?.theme.accent ?? ACCENTS[0];
  // The wizard is part of the editor: it wears the editor's accent, the screens' one shows on their swatches and preview.
  const chrome = editorColor(accentOf({ accent })) ?? accent;
  useEffect(() => document.documentElement.style.setProperty("--accent-raw", chrome), [chrome]);
  const [themeChoice, setTheme] = useState<Theme | null>(null);
  const pickedTheme = themeChoice ?? (auto?.light ? { ...deck.value?.theme, mode: "light" } as Theme : null);
  const theme: Theme = { ...(pickedTheme ?? deck.value?.theme), accent };
  const lit = lightAt(theme, new Date(), (state.value as any).weather?.sky);
  useEffect(() => applyMode(lit ? "light" : "dark"), [lit]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [linux, setLinux] = useState<LinuxDeps | null>(null);
  const [mac, setMac] = useState<MacPermissions | null>(null);
  const pending = useRef<(() => Promise<void>) | null>(null);
  const applied = useRef("");
  const rail = useRef<HTMLOListElement>(null);
  const onReady = (fn: () => Promise<void>) => (pending.current = fn);

  useEffect(() => {
    void api<LinuxDeps>("GET", "/api/admin/linux").then(setLinux, () => {});
    void api<MacPermissions>("GET", "/api/admin/macos/permissions").then(setMac, () => setMac({ macos: false }));
    loadEditorAccent();
    void getSettings().then((v) => {
      setView(v);
      if (v.settings.onboarded) {
        setStarter("keep");
        if (new URLSearchParams(location.search).get("step") === "apps") {
          setIndex(STEPS.indexOf("apps"));
          setReached(STEPS.indexOf("apps"));
        }
      }
      setHubLit(!!v.settings.hub_ip && v.settings.onboarded);
      if (v.settings.hub_ip || v.settings.casts.length) setMode("cast");
      else if (v.settings.clients.length || v.settings.others !== "none") setMode("web");
    });
  }, []);
  const ready = view !== null;
  useEffect(() => {
    rail.current?.querySelector('[aria-current="step"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [index, ready]);
  void lang.value;
  document.title = t("setup.welcome_to_dashhub");
  if (!view || !mac) return <Boot text={t("editor.loading")} />;

  if (view.settings.onboarded && mac.macos && new URLSearchParams(location.search).get("step") === "macos") {
    return <div class="ed su"><main class="su-main"><div class="su-step"><MacStep status={mac} setStatus={setMac} /></div><footer class="su-foot"><button class="btn primary" type="button" onClick={() => { location.href = "/edit"; }}>{t("setup.open_the_editor")}</button></footer></main></div>;
  }
  const step = STEPS[index];
  const configurable = configurableApps(apps.current);
  // Shown on Linux when a tool was missing at launch, and kept after an install so the result stays visible.
  const showLinux = !!linux?.linux && (linux.missing.length > 0 || linux.ok !== undefined);
  // The step that connects the apps stays in the list even when no chosen app needs it, so the count never changes on the way.
  const visibleSteps = STEPS.filter((s) => (s !== "linux" || showLinux) && (s !== "macos" || mac.macos));
  const onScreen = hubLit || !!seen;
  const go = (s: Step) => { setError(null); pending.current = null; setIndex(STEPS.indexOf(s)); };
  const ctx: Ctx = { view, setView, hubLit, setHubLit, seen, setSeen, mode, setMode };
  const chosen = starter === "catalogue" && pick.templates.length > 0;
  const finish = async () => {
    setBusy(true);
    setError(null);
    try {
      const choice = JSON.stringify([starter, pick]);
      if (starter !== "keep" && applied.current !== choice) {
        deck.value = (starter === "blank"
          ? await api<{ deck: Deck }>("POST", "/api/admin/starter", { kind: "blank" })
          : await api<{ deck: Deck }>("POST", "/api/admin/catalogue/apply", {
            templates: pick.templates, profile: pick.pack ? { pack: pick.pack } : undefined, mode: "replace",
          })).deck;
        applied.current = choice;
      }
      const d = deck.value;
      if (d && ((picked && d.theme.accent !== picked) || pickedTheme)) {
        await api("PUT", "/api/admin/deck", { ...d, theme });
        deck.value = { ...d, theme };
      }
      const v = await saveSettings({ onboarded: true });
      if (v.restart || view.restart || sessionStorage.getItem("dashhub.setup.marketRestart")) {
        await restartAndOpen("/edit");
        sessionStorage.removeItem("dashhub.setup.marketRestart");
      } else location.href = "/edit";
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  const next = async (keep: boolean) => {
    setBusy(true);
    setError(null);
    try {
      if (keep && pending.current) await pending.current();
      if (!keep && step === "apps") apps.current = [];
      pending.current = null;
      let nextIndex = step === "market" && configurableApps(apps.current).length === 0 ? STEPS.indexOf("done") : index + 1;
      while (nextIndex < STEPS.length - 1 && ((STEPS[nextIndex] === "linux" && !showLinux) || (STEPS[nextIndex] === "macos" && !mac.macos))) nextIndex++;
      setIndex(nextIndex);
      setReached(Math.max(reached, nextIndex));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div class={`ed su${onScreen ? "" : " no-hub"}`}>
      <nav class="su-rail" aria-label={t("setup.steps")}>
        <div class="su-brand"><Logo size={30} intro />DashHub</div>
        <ol ref={rail}>
          {visibleSteps.map((s, n) => {
            const i = STEPS.indexOf(s);
            return (
            <li key={s}>
              <button type="button" class={`su-stepbtn${i === index ? " on" : ""}`} aria-current={i === index ? "step" : undefined}
                disabled={busy || i > reached || (s === "configure" && !configurable.length)} onClick={() => go(s)}>
                <span class="su-num">{i < index ? <Icon name="check" size={14} /> : n + 1}</span>
                {t(LABELS[s])}
              </button>
            </li>
            );
          })}
        </ol>
        <a class="btn ghost su-help" href="https://discord.gg/M5Wr5Np6JK" target="_blank" rel="noreferrer" title={t("setup.help_on_discord")}>
          <Icon name="discord" size={16} /><span>{t("setup.help_on_discord")}</span>
        </a>
        {index < STEPS.indexOf("done") && <button type="button" class="btn ghost su-skipall" disabled={busy} onClick={() => go("done")}>{t("setup.skip_setup")}</button>}
      </nav>

      <main class="su-main">
        <div class="su-step" key={`${step}-${lang.value}`} inert={busy}>
          {step === "welcome" && <Welcome ctx={ctx} />}
          {step === "linux" && linux && <LinuxStep deps={linux} setDeps={setLinux} />}
          {step === "macos" && mac.macos && <MacStep status={mac} setStatus={setMac} />}
          {step === "pc" && <ThisPc ctx={ctx} onReady={onReady} />}
          {step === "hub" && <Hub ctx={ctx} onReady={onReady} />}
          {step === "apps" && <AppSelection ctx={ctx} onReady={onReady}
            selections={selections} setSelection={(id, on) => setSelections((choices) => ({ ...choices, [id]: on }))}
            onApply={(selected) => { apps.current = selected; }} />}
          {step === "market" && <Market onInstalled={() => sessionStorage.setItem("dashhub.setup.marketRestart", "1")} />}
          {step === "configure" && <ConfigureApps apps={configurable} onReady={onReady} />}
          {step === "done" && <DeckStep ctx={ctx} starter={starter} setStarter={setStarter} pick={pick} setPick={setPick}
            onData={setCatalogue} />}
          {step === "theme" && <ThemeStep ctx={ctx} accent={accent} setAccent={setAccent} theme={theme} setTheme={setTheme} />}
        </div>
        <footer class="su-foot">
          {step === "done" ? (
            <span class={`su-count su-picked${chosen ? " on" : ""}`} role="status">
              <Icon name={starter === "keep" ? "grid" : starter === "blank" ? "plus" : "layers"} size={16} />
              {starter === "keep" ? t("setup.starts_keep") : starter === "blank" ? t("setup.starts_blank")
                : chosen ? pickedLine(pick, catalogue) : t("setup.pick_something")}
            </span>
          ) : <span class="su-count">{t("setup.step_n_of_total", { n: visibleSteps.indexOf(step) + 1, total: visibleSteps.length })}</span>}
          {step === "done" && chosen && (
            <button type="button" class="btn ghost" disabled={busy} onClick={() => setPick({ templates: [] })}>{t("editor.catalogue_clear")}</button>
          )}
          {error && <span class="su-error" role="alert">{error}</span>}
          {step === "theme" ? (
            <button type="button" class="btn primary" disabled={busy || (starter === "catalogue" && !pick.templates.length)} onClick={() => void finish()}>
              {busy ? t("setup.opening") : t("setup.open_the_editor")}<Icon name="chevron-right" size={16} />
            </button>
          ) : step === "done" ? (
            <button type="button" class="btn su-next primary" disabled={busy || (starter === "catalogue" && !pick.templates.length)} onClick={() => void next(true)}>
              {t("hub.continue")}<Icon name="chevron-right" size={16} />
            </button>
          ) : (
            <>
              {step !== "welcome" && <button type="button" class="btn su-next" disabled={busy} onClick={() => void next(false)}>{t("setup.skip")}</button>}
              <button type="button" class={`btn su-next${step === "hub" && !hubLit && !seen ? "" : " primary"}`} disabled={busy} onClick={() => void next(true)}>
                {step === "welcome" ? t("setup.get_started") : t("hub.continue")}<Icon name="chevron-right" size={16} />
              </button>
            </>
          )}
        </footer>
      </main>

      {onScreen && <HubPreview ctx={ctx} step={step} />}
    </div>
  );
}
