import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { discoverDevices, type CastDevice, type CastScreen, type Settings } from "../core/server";
import type { Profile } from "../core/profiles";
import { api, deck, say, type Rail } from "../core/store";
import { Modal, Switch } from "./ui";
import { RailPicker } from "./Access";

type Phase = "off" | "idle" | "connecting" | "showing" | "waiting" | "failed";
type Reason = "loading" | "missing" | "wrong" | "busy" | "unreachable" | "refused" | null;
export type Screen = CastScreen & {
  url: string; phase: Phase; error: string | null; failures: number; last_ok: number | null; reason: Reason; busy: string | null;
  page: boolean; confirmed: boolean; lost: boolean; can: "none" | "view" | "control"; reachable?: boolean;
};
export type CastState = { url: string; casts: Screen[] };

const IPV4 = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;
const PHASES: Record<Phase, string> = {
  off: "setup.cast_phase_idle", idle: "setup.cast_phase_idle", connecting: "setup.cast_phase_connecting",
  showing: "setup.cast_phase_showing", waiting: "setup.cast_phase_waiting", failed: "setup.cast_phase_failed",
};

export const getCast = (check = false) => api<CastState>("GET", `/api/admin/cast${check ? "?check=1" : ""}`);

export function useCast(every = 3000) {
  const [cast, setCast] = useState<CastState | null>(null);
  const [reachable, setReachable] = useState<Record<string, boolean | undefined>>({});
  const check = async () => {
    const out = await getCast(true).catch(() => null);
    if (out) { setCast(out); setReachable(Object.fromEntries(out.casts.map((c) => [c.ip, c.reachable]))); }
  };
  useEffect(() => {
    let alive = true;
    const poll = () => void getCast().then((c) => alive && setCast(c)).catch(() => {});
    poll();
    void check();
    const id = setInterval(poll, every);
    return () => { alive = false; clearInterval(id); };
  }, [every]);
  return { cast: cast && { ...cast, casts: cast.casts.map((c) => ({ ...c, reachable: reachable[c.ip] })) }, check };
}

export function PageCode({ url }: { url: string }) {
  return (
    <div class="cast-qr">
      <img src="/api/admin/qr" width={148} height={148} alt={t("setup.qr_code_of_the_page_address")} />
      <div class="cast-qr-text">
        <strong>{t("setup.open_it_in_a_browser")}</strong>
        <code dir="ltr">{url}</code>
        <span class="hint">{t("setup.scan_it_or_type_the_address")}</span>
      </div>
    </div>
  );
}

/** What the owner needs to know about a screen: it shows our pages, we are still finding out, something else plays, or it is not ours. */
function link(c?: Screen): "ok" | "checking" | "waiting" | "lost" {
  if (!c) return "checking";
  if (c.phase === "showing" && c.page && c.confirmed) return "ok";
  if (c.phase === "waiting") return "waiting";
  return c.lost || c.reachable === false || c.phase === "failed" || c.phase === "idle" || c.phase === "off" ? "lost" : "checking";
}
const LINKS = { ok: "access.connected", checking: "settings.checking", waiting: "setup.cast_phase_waiting", lost: "access.not_connected" };

function diagnose(c: Screen): string | null {
  if (c.reachable === false || c.reason === "unreachable") return t("setup.the_device_doesnt_answer_at_ip", { ip: c.ip });
  if (c.phase === "failed") return t("setup.the_device_answers_but_refused_the_cast");
  if (c.phase === "waiting") return t("setup.cast_waits_for", { app: c.busy ?? "" });
  if (c.phase !== "showing" || c.confirmed) return null;
  if (c.lost) return t("settings.cast_lost");
  if (c.reason === "loading") return t("setup.cast_loading");
  if (c.page) return t("setup.cast_wrong_pages");
  return c.reason === "missing" ? t("setup.cast_reloaded") : t("setup.the_page_shows_but_hasnt_connected");
}

type Step = { on: boolean; pending?: boolean; label: string; fix?: string };

/** The chain from the network to the page, in order. The first link that fails says why and carries the button that repairs it. */
function CastStatus({ screen, url, check }: { screen: Screen; url: string; check: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const problem = diagnose(screen);
  const run = async (cast: boolean) => {
    setBusy(true);
    try {
      if (cast) {
        const out = await api<{ ok: boolean; error?: string }>("POST", "/api/admin/cast", { ip: screen.ip });
        if (!out.ok) say(out.error ? t("setup.cast_failed_because", { error: out.error }) : t("setup.the_device_didnt_answer_check_that"));
      }
      await check();
    } finally {
      setBusy(false);
    }
  };
  const steps: Step[] = [
    { on: screen.reachable !== false && screen.phase !== "off", pending: screen.reachable === undefined, label: t("setup.device_answers_on_the_network", { ip: screen.ip }) },
    { on: screen.phase === "showing", pending: screen.phase === "connecting" && screen.reachable !== false, label: t("setup.dashhub_page_showing"), fix: "setup.fix_show" },
    { on: screen.page, pending: screen.reason === "loading" && !screen.lost, label: t("setup.page_connected_to_this_pc"), fix: "setup.fix_connect" },
    { on: screen.confirmed, label: t("setup.right_pages_loaded"), fix: "setup.fix_reload" },
    { on: screen.can === "control", label: screen.can === "control" ? t("setup.this_screen_can_act") : t("setup.this_screen_can_only_view") },
  ];
  const broken = steps.findIndex((s, i) => !s.on && i < 4);
  return (
    <section class="cast-status" aria-label={t("setup.cast_diagnosis")}>
      <div class="cast-status-head">
        <span class="label">{t("setup.cast_diagnosis")}</span>
        {(broken < 0 || screen.phase !== "showing") && <span class={`cast-phase${broken < 0 ? " on" : ""}`}>{t(PHASES[screen.phase])}</span>}
        <button type="button" class="btn ghost small" disabled={busy} onClick={() => void run(false)}>
          <Icon name="refresh" size={14} />{t("setup.check_again")}
        </button>
      </div>
      <ol class="cast-steps">
        {steps.map((s, i) => {
          const here = i === broken && !s.pending;
          const state = s.on ? "on" : here ? "broken" : i === broken ? "pending" : "off";
          return (
            <li key={i} class={`cast-step ${state}`}>
              <span class="cast-mark" aria-hidden="true">{s.on ? <Icon name="check" size={14} /> : here ? <Icon name="alert" size={14} /> : null}</span>
              <span class="cast-step-text">
                <span>{s.label}</span>
                <span class="sr">{s.on ? t("setup.done") : t("setup.not_yet")}</span>
                {here && problem && <span class="cast-why" role="status">{problem}</span>}
              </span>
              {here && (
                <button type="button" class="btn small" disabled={busy} onClick={() => void run(!!s.fix)}>
                  {busy ? t("setup.showing") : t(s.fix ?? "setup.check_again")}
                </button>
              )}
            </li>
          );
        })}
      </ol>
      {broken < 0 && problem && <p class="hint warn" role="status">{problem}</p>}
      {problem && (
        <details class="cast-more">
          <summary>{t("setup.open_it_in_a_browser")}</summary>
          <PageCode url={url} />
        </details>
      )}
      {broken < 0 && (
        <button type="button" class="btn ghost small cast-again" disabled={busy} onClick={() => void run(true)}>
          <Icon name="broadcast" size={14} />{busy ? t("setup.showing") : t("setup.cast_again")}
        </button>
      )}
    </section>
  );
}

type Show = "pc" | "profile" | "pages";
const SHOWS: [Show, string][] = [["pc", "setup.shows_follows_the_pc"], ["profile", "setup.a_profile"], ["pages", "setup.some_pages"]];
const showOf = (show: string): Show => (show.startsWith("profile:") ? "profile" : show.startsWith("pages:") ? "pages" : "pc");
const idsOf = (show: string) => show.slice(show.indexOf(":") + 1).split(",");

/** One line for a screen's row: what it shows, by name. */
function summary(show: string) {
  const d = deck.value;
  if (showOf(show) === "profile") {
    const profile = d?.profiles?.find((p) => p.id === idsOf(show)[0]);
    if (profile) return t("setup.shows_profile", { name: profile.name });
  }
  if (showOf(show) === "pages") {
    const pages = (d?.pages ?? []).filter((p) => idsOf(show).includes(p.id));
    if (pages.length === 1) return t("setup.shows_page", { name: pages[0].name });
    if (pages.length) return t("setup.shows_n_pages", { n: pages.length });
  }
  return t("setup.shows_follows_the_pc");
}

function ScreenDialog({ cast, screen, url, check, onSave, onRemove, onClose }: {
  cast: CastScreen; screen?: Screen; url?: string; check: () => Promise<void>;
  onSave: (patch: Partial<CastScreen>) => void; onRemove: () => void; onClose: () => void;
}) {
  const profiles = deck.value?.profiles ?? [];
  const pages = deck.value?.pages ?? [];
  const [kind, setKind] = useState<Show>(showOf(cast.show));
  const [profile, setProfile] = useState(kind === "profile" ? idsOf(cast.show)[0] : profiles[0]?.id ?? "");
  const [picked, setPicked] = useState<string[]>(kind === "pages" ? idsOf(cast.show) : []);
  const [patient, setPatient] = useState(!!cast.patient);
  const [commands, setCommands] = useState(cast.commands !== false);
  const [rail, setRail] = useState<Rail>({ side: cast.side, size: cast.size });
  const chosen = pages.filter((p) => picked.includes(p.id));
  const show = kind === "profile" && profiles.some((p) => p.id === profile) ? `profile:${profile}`
    : kind === "pages" && chosen.length ? `pages:${chosen.map((p) => p.id).join(",")}` : "";
  const ready = kind === "pc" || show !== "";
  const pagesIn = (p: Profile) => (p.pages.length ? pages.filter((x) => p.pages.includes(x.id)) : pages);
  const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
  const name = cast.name || cast.ip;

  return (
    <Modal title={cast.name ? `${cast.name} · ${cast.ip}` : name} onClose={onClose} footer={<>
      <button type="button" class="btn ghost danger cast-remove" onClick={onRemove}><Icon name="x" size={16} />{t("setup.remove_this_screen")}</button>
      <button type="button" class="btn" onClick={onClose}>{t("setup.cancel")}</button>
      <button type="button" class="btn primary" disabled={!ready} onClick={() => onSave({ show, patient, commands, ...rail })}>{t("editor.save")}</button>
    </>}>
      {screen && url ? <CastStatus screen={screen} url={url} check={check} /> : cast.name && <p class="hint">{cast.ip}</p>}
      <section class="cast-part" aria-label={t("setup.what_this_screen_shows")}>
      <span class="label">{t("setup.what_this_screen_shows")}</span>
      <div class="segmented" role="radiogroup" aria-label={t("setup.what_this_screen_shows")}>
        {SHOWS.map(([value, label]) => (
          <button type="button" key={value} role="radio" aria-checked={kind === value} class={kind === value ? "on" : ""} onClick={() => setKind(value)}>{t(label)}</button>
        ))}
      </div>
      {kind === "pc" && <p class="hint">{t("setup.follows_the_pc_hint")}</p>}
      {kind === "profile" && (profiles.length ? <>
        <div class="cast-choices" role="radiogroup" aria-label={t("setup.a_profile")}>
          {profiles.map((p) => (
            <button type="button" key={p.id} role="radio" aria-checked={profile === p.id} class={`cast-choice${profile === p.id ? " on" : ""}`} onClick={() => setProfile(p.id)}>
              <Icon name={p.icon} size={18} />
              <span class="cast-choice-text">
                <strong>{p.name}</strong>
                <span>{t("setup.pages_list", { pages: pagesIn(p).map((x) => x.name).join(", ") })}</span>
              </span>
              {profile === p.id && <Icon name="check" size={16} />}
            </button>
          ))}
        </div>
        <p class="hint">{t("setup.profile_pages_hint")}</p>
      </> : <p class="hint">{t("setup.no_profile_yet")}</p>)}
      {kind === "pages" && <>
        <span class="chips" role="group" aria-label={t("setup.some_pages")}>
          {pages.map((p) => (
            <button type="button" key={p.id} class={`chip${picked.includes(p.id) ? " on" : ""}`} aria-pressed={picked.includes(p.id)} onClick={() => toggle(p.id)}>{p.name}</button>
          ))}
        </span>
        <p class={`hint${chosen.length ? "" : " warn"}`}>{chosen.length ? t("setup.this_screen_shows_n_pages", { n: chosen.length }) : t("setup.pick_at_least_one_page")}</p>
      </>}
      </section>
      <label class="cast-option">
        <span class="cast-step-text">
          <strong>{t("setup.dont_interrupt")}</strong>
          <span class="hint">{t("setup.dont_interrupt_hint")}</span>
        </span>
        <Switch checked={patient} label={t("setup.dont_interrupt")} onChange={setPatient} />
      </label>
      <label class="cast-option">
        <span class="cast-step-text">
          <strong>{t("access.show_agent_commands")}</strong>
          <span class="hint">{t("access.show_agent_commands_hint")}</span>
        </span>
        <Switch checked={commands} label={t("access.show_agent_commands")} onChange={setCommands} />
      </label>
      <div class="cast-option">
        <span class="cast-step-text">
          <strong>{t("access.rail")}</strong>
          <span class="hint">{t("access.rail_hint")}</span>
        </span>
        <RailPicker value={rail} onChange={setRail} />
      </div>
    </Modal>
  );
}

/** The Cast screens DashHub keeps showing. A click on one opens what it shows: what the PC follows, one profile or some pages. */
export function CastScreens({ settings, onSave }: { settings: Settings; onSave: (patch: Partial<Settings>) => Promise<boolean> }) {
  const { cast, check } = useCast();
  const [devices, setDevices] = useState<CastDevice[] | null>(null);
  const [scanning, setScanning] = useState(false);
  const [draft, setDraft] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [taking, setTaking] = useState<string | null>(null);
  const saved = settings.casts;
  const reconnect = async (ip: string) => {
    setTaking(ip);
    try {
      const out = await api<{ ok: boolean; error?: string }>("POST", "/api/admin/cast", { ip });
      if (!out.ok) say(out.error ? t("setup.cast_failed_because", { error: out.error }) : t("setup.the_device_didnt_answer_check_that"));
      await check();
    } finally {
      setTaking(null);
    }
  };
  const live = new Map((cast?.casts ?? []).map((c) => [c.ip, c]));
  const put = async (casts: CastScreen[]) => {
    const ok = await onSave({ casts });
    if (ok) void check();
    return ok;
  };
  const scan = async () => {
    setScanning(true);
    try {
      setDevices((await discoverDevices()).devices);
    } finally {
      setScanning(false);
    }
  };
  const add = async (ip: string, name = "") => {
    if (!IPV4.test(ip)) return say(t("setup.enter_an_address_like"));
    if (await put([...saved.filter((c) => c.ip !== ip), { ip, name, show: "" }])) setOpen(ip);
  };
  const found = (devices ?? []).filter((x) => x.screen && !saved.some((c) => c.ip === x.ip));
  const editing = saved.find((c) => c.ip === open);

  return (
    <div class="access">
      <div class="access-list" role="list">
        {saved.map((c) => {
          const screen = live.get(c.ip);
          const state = link(screen);
          const name = c.name || c.ip;
          return (
            <div role="listitem" key={c.ip} class="access-row cast-row">
              <button type="button" class="cast-open" aria-haspopup="dialog" onClick={() => setOpen(c.ip)}>
                <span class={`access-dot ${state}`} />
                <span class="cast-name">
                  <strong>{name}</strong>
                  <span>{summary(c.show)}{c.name && ` · ${c.ip}`}</span>
                </span>
              </button>
              <span class={`cast-link ${state}`} role="status">{t(screen?.phase === "idle" ? PHASES.idle : LINKS[state])}</span>
              {(state === "lost" || state === "waiting") && (
                <button type="button" class="btn small" disabled={taking === c.ip} title={t("settings.reconnect_hint")} onClick={() => void reconnect(c.ip)}>
                  <Icon name="refresh" size={14} />{taking === c.ip ? t("settings.reconnecting") : t("settings.reconnect")}
                </button>
              )}
              <button type="button" class="mini" aria-label={t("settings.manage_name", { name })} title={t("settings.manage_name", { name })} onClick={() => setOpen(c.ip)}>
                <Icon name="settings" size={16} />
              </button>
            </div>
          );
        })}
        {!saved.length && <p class="hint access-empty">{t("setup.no_cast_device_chosen")}</p>}
      </div>
      {found.length > 0 && (
        <div class="field">
          <span class="label">{t("setup.found_on_the_network")}</span>
          <span class="chips">
            {found.map((x) => (
              <button type="button" key={x.ip} class="chip" onClick={() => void add(x.ip, x.name)}>
                <Icon name="plus" size={14} />{x.name} · {x.ip}
              </button>
            ))}
          </span>
        </div>
      )}
      {devices?.length === 0 && <span class="hint">{t("setup.no_cast_device_found_check_that")}</span>}
      <div class="field">
        <label class="label" for="cast-ip">{t("setup.cast_device_address")}</label>
        <div class="row">
          <input id="cast-ip" inputMode="decimal" placeholder="192.168.1.20" value={draft}
            onInput={(e) => setDraft(e.currentTarget.value)} onKeyDown={(e) => e.key === "Enter" && void add(draft.trim()).then(() => setDraft(""))} />
          <button type="button" class="btn" onClick={() => void add(draft.trim()).then(() => setDraft(""))}><Icon name="plus" size={16} />{t("setup.add_screen")}</button>
          <button type="button" class="btn ghost" disabled={scanning} onClick={() => void scan()}>
            <Icon name="broadcast" size={16} />{scanning ? t("setup.searching") : t("setup.search")}
          </button>
        </div>
      </div>
      {editing && (
        <ScreenDialog key={editing.ip} cast={editing} screen={live.get(editing.ip)} url={cast?.url} check={check} onClose={() => setOpen(null)}
          onRemove={() => void put(saved.filter((x) => x.ip !== editing.ip)).then(() => setOpen(null))}
          onSave={(patch) => void put(saved.map((x) => (x.ip === editing.ip ? { ...x, ...patch } : x))).then((ok) => ok && setOpen(null))} />
      )}
    </div>
  );
}
