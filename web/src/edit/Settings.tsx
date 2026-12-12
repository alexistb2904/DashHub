import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { OldEngine } from "../core/engine";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { accentOf, actionMeta, api, appearance, deck, plugins, say, state, systemAccent } from "../core/store";
import { SLEEP_SHOWS, SleepFace, sleepShows } from "../deck/Link";
import { useAccess } from "./Access";
import { ApiLimits } from "./Apis";
import { CheckSpeed, Devices, General } from "./Connection";
import { CompanionApps } from "./CompanionApps";
import { ManageSounds, QuickSettings } from "./Extensions";
import { Fields } from "./Fields";
import { mutate } from "./model";
import { fuzzy } from "./search";
import { AccentPicker, Group, Modal, Select, Setting, Switch, ThemeField, Track } from "./ui";
import { Updates } from "./Updates";
import { Vision } from "./Vision";
import { Suggest } from "./WhatsNew";
import { deviceLabel, editorAccent, saveSettings, setEditorAccent } from "../core/server";

const TABS = [
  { id: "general", icon: "settings", label: "editor.general" },
  { id: "appearance", icon: "palette", label: "editor.appearance" },
  { id: "sounds", icon: "volume", label: "editor.sounds" },
  { id: "devices", icon: "devices", label: "settings.devices" },
  { id: "companions", icon: "devices", label: "android.apps_title" },
  { id: "performance", icon: "speed", label: "settings.performance" },
  { id: "vision", icon: "eye", label: "vision.title" },
  { id: "updates", icon: "download", label: "updates.title" },
  { id: "suggest", icon: "send", label: "settings.suggest" },
  { id: "help", icon: "help", label: "settings.help" },
] as const;
type Tab = (typeof TABS)[number]["id"];

// Every setting the search can land on: its tab, the id of its row and its label. Its other names live in settings.kw_<id>.
const INDEX: [tab: Tab, id: string, label: string][] = [
  ["general", "language", "setup.language"], ["general", "keyboard", "setup.screen_keyboard"],
  ["general", "autostart", "setup.start_dashhub_when_you_sign_in"], ["general", "setup-again", "setup.run_setup_again"],
  ["general", "restore", "editor.restore_default_layout"],
  ["appearance", "theme", "editor.theme"], ["appearance", "accent", "settings.screen_accent"], ["appearance", "editor-accent", "settings.editor_accent"], ["appearance", "transition", "editor.page_transition"],
  ["appearance", "dim", "settings.dim_after"], ["appearance", "brightness", "editor.brightness_when_dimmed"],
  ["appearance", "wake", "editor.first_tap_only_wakes"], ["appearance", "sleep", "editor.sleep_screen_shows"],
  ["sounds", "sound-where", "editor.where_sounds_play"], ["sounds", "sound-notify", "editor.sound_for_notifications"],
  ["sounds", "sound-attention", "editor.sound_when_an_agent_needs_you"], ["sounds", "sound-done", "editor.sound_when_an_agent_is_done"],
  ["sounds", "sound-error", "editor.sound_when_an_agent_hits_an_error"], ["sounds", "soundboard", "sounds.manager"],
  ["devices", "screens", "setup.cast_screens"], ["devices", "browsers", "settings.browsers"], ["devices", "address", "access.address_to_open"],
  ["companions", "android-companion", "android.pair_device"], ["companions", "android-debug", "android.adb"],
  ["devices", "others", "access.every_other_device_on_the_network"], ["devices", "network", "settings.network"],
  ["performance", "speed", "setup.check_speed"], ["performance", "limits", "settings.api_limits"],
  ["vision", "vision", "vision.title"],
  ["updates", "updates", "updates.title"],
  ["suggest", "suggest", "updates.suggest_label"],
  ["help", "discord", "setup.help_on_discord"], ["help", "logs", "editor.app_logs"], ["help", "macos", "setup.mac_title"],
];

const SLEEP_LABELS: Record<string, string> = { date: "editor.sleep_show_date", weather: "editor.sleep_show_weather", hours: "editor.sleep_show_hours" };

const systemLabel = () => t("settings.accent_system", { os: appearance.value?.os ?? "Windows" });

// The screens' accent picker offers the PC's accent too, and keeps showing that choice on a PC whose system gives none.
export function ScreenAccent({ value, onChange }: { value: string; onChange: (c: string) => void }) {
  const auto = systemAccent.value || value === "system" ? { color: accentOf({ accent: "system" })!, label: systemLabel(), icon: "computer" } : undefined;
  return <AccentPicker value={value} auto={auto} onChange={onChange} />;
}

export function EditorAccent({ screens, value = editorAccent.value, onChange }: { screens: string; value?: string; onChange?: (c: string) => void }) {
  const auto = systemAccent.value ? { color: systemAccent.value, label: systemLabel(), icon: "computer" }
    : { color: screens, label: t("settings.accent_same_as_screens"), icon: "tv" };
  const save = (c: string) => {
    const before = editorAccent.value;
    setEditorAccent(c);
    saveSettings({ editor_accent: c }).catch((e: Error) => { setEditorAccent(before); say(e.message); });
  };
  return <AccentPicker value={value} auto={auto} onChange={onChange ?? save} />;
}

function Appearance() {
  const d = deck.value!;
  const shows = sleepShows();
  const weather = state.value.weather;
  return (
    <>
      <Group title={t("settings.look")}>
        <Setting id="theme" stack label={t("editor.theme")}>
          <ThemeField theme={d.theme} set={(next) => mutate((x) => (x.theme = next))} />
        </Setting>
        <Setting id="accent" label={t("settings.screen_accent")} hint={t("settings.accent_hint")}>
          <ScreenAccent value={d.theme.accent} onChange={(c) => mutate((x) => (x.theme.accent = c))} />
        </Setting>
        <Setting id="editor-accent" label={t("settings.editor_accent")} hint={t("settings.editor_accent_hint")}>
          <EditorAccent screens={accentOf(d.theme)!} />
        </Setting>
        <Setting id="transition" label={t("editor.page_transition")} info={t("editor.page_transition_hint")}>
          <Select label={t("editor.page_transition")} value={d.transition ?? "normal"}
            options={(["normal", "fast", "none"] as const).map((v) => ({ value: v, label: t(`editor.page_transition_${v}`) }))}
            onChange={(v) => mutate((x) => { if (v === "fast" || v === "none") x.transition = v; else delete x.transition; })} />
        </Setting>
      </Group>
      <Group title={t("settings.standby")}>
        <Setting id="dim" for="idle-s" label={t("settings.dim_after")} hint={t("settings.dim_after_hint")}>
          <div class="row">
            <input id="idle-s" type="number" min={0} value={d.idle.seconds} onInput={(e) => mutate((x) => (x.idle.seconds = Math.max(0, Number(e.currentTarget.value) || 0)))} />
            <span class="api-unit">{t("editor.api_unit_s")}</span>
          </div>
        </Setting>
        <Setting id="brightness" label={t("editor.brightness_when_dimmed_n", { n: Math.round(d.idle.level * 100) })}>
          <Track label={t("editor.brightness_when_dimmed")} value={d.idle.level} min={0} max={0.8} step={0.05} onChange={(v) => mutate((x) => (x.idle.level = Math.round(v * 20) / 20))} />
        </Setting>
        <Setting id="wake" label={t("editor.first_tap_only_wakes")} hint={t("settings.wake_hint")}>
          <Switch checked={Boolean(d.idle.wake_only)} label={t("editor.first_tap_only_wakes")} onChange={(on) => mutate((x) => (x.idle.wake_only = on))} />
        </Setting>
        <Setting id="sleep" label={t("editor.sleep_screen_shows")} hint={t(weather ? "editor.sleep_screen_hint" : "editor.sleep_screen_needs_weather")}>
          <span class="chips">
            {SLEEP_SHOWS.map((key) => {
              const on = shows.includes(key);
              return (
                <button type="button" key={key} class={`chip${on ? " on" : ""}`} aria-pressed={on}
                  onClick={() => mutate((x) => (x.idle.sleep = SLEEP_SHOWS.filter((k) => (k === key ? !on : shows.includes(k)))))}>
                  {t(SLEEP_LABELS[key])}
                </button>
              );
            })}
          </span>
          <div class="sleep-preview" aria-hidden="true" inert>
            <SleepFace shows={shows} weather={weather && { ...weather, hours: weather.hours?.slice(1, 6) }} />
          </div>
        </Setting>
      </Group>
    </>
  );
}

const SOUND_EVENTS = [
  ["notify", "editor.sound_for_notifications"], ["attention", "editor.sound_when_an_agent_needs_you"],
  ["done", "editor.sound_when_an_agent_is_done"], ["error", "editor.sound_when_an_agent_hits_an_error"],
] as const;

function Sounds() {
  const sounds = deck.value!.sounds ?? {};
  const choices = (actionMeta.value.get("sound.play")?.fields.find((f) => f.key === "sound")?.choices ?? [])
    .filter(([v]) => v !== "url").map(([value, label]) => ({ value, label }));
  const set = (key: string, value: string) => mutate((x) => (x.sounds = { ...x.sounds, [key]: value }));
  return (
    <Group>
      <Setting id="sound-where" label={t("editor.where_sounds_play")}>
        <Fields fields={[{ key: "where", label: "", kind: "remote", url: "/api/admin/speakers" }]}
          values={{ where: sounds.where || "screens" }} onChange={(patch) => set("where", patch.where)} />
      </Setting>
      {SOUND_EVENTS.map(([key, label]) => {
        const heard = sounds[key] || (key === "notify" ? "" : sounds.notify);
        return (
          <Setting key={key} id={`sound-${key}`} for={`sound-${key}`} label={t(label)}>
            <div class="row">
              <Select id={`sound-${key}`} value={sounds[key] ?? ""} onChange={(v) => set(key, v)} options={[
                ...(key === "notify" ? [] : [{ value: "", label: t("editor.same_as_notifications") }]),
                { value: key === "notify" ? "" : "none", label: t("editor.no_sound") },
                ...choices,
              ]} />
              <button type="button" class="mini" title={t("editor.listen")} aria-label={t("editor.listen")}
                disabled={!heard || heard === "none"} onClick={() => void new Audio(`/sounds/${heard}.wav`).play().catch(() => {})}>
                <Icon name="play" size={16} />
              </button>
            </div>
          </Setting>
        );
      })}
    </Group>
  );
}

function Soundboard() {
  const board = plugins.value.find((p) => p.id === "soundboard" && p.enabled);
  if (!board) return null;
  return (
    <Group id="soundboard" title={board.name} hint={t("sounds.manage_hint")}>
      <QuickSettings p={board} only={["device", "monitor"]} />
      <div class="row"><ManageSounds /></div>
    </Group>
  );
}

function Performance() {
  return (
    <>
      <Group><CheckSpeed /></Group>
      <Group id="limits" title={t("settings.api_limits")} hint={t("editor.api_limits_hint")}><ApiLimits /></Group>
    </>
  );
}

function Help({ mac }: { mac: boolean }) {
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState(false);
  const refresh = async () => {
    setBusy(true);
    setError(false);
    try {
      setContent((await api<{ content: string }>("GET", "/api/admin/logs")).content);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => { void refresh(); }, []);
  return (
    <>
      <Group>
        <Setting id="discord" label={t("setup.help_on_discord")} hint={t("settings.discord_hint")}>
          <a class="btn" href="https://discord.gg/M5Wr5Np6JK" target="_blank" rel="noreferrer"><Icon name="discord" size={16} />{t("settings.open_discord")}<Icon name="external" size={14} /></a>
        </Setting>
        {mac && (
          <Setting id="macos" label={t("setup.mac_title")} hint={t("setup.mac_intro")}>
            <a class="btn" href="/setup?step=macos">{t("setup.mac_review")}</a>
          </Setting>
        )}
      </Group>
      <Group id="logs" title={t("editor.app_logs")} hint={t("settings.logs_hint")}>
        <div class="row">
          <button type="button" class="btn" disabled={busy} onClick={() => void refresh()}><Icon name="refresh" size={16} />{t("editor.app_logs_refresh")}</button>
          <button type="button" class="btn ghost" disabled={!content} onClick={() => void navigator.clipboard.writeText(content)}><Icon name="copy" size={16} />{t("access.copy")}</button>
        </div>
        {error && <p class="hint warn" role="alert">{t("editor.app_logs_failed")}</p>}
        {content ? <pre class="app-logs" tabIndex={0} aria-label={t("editor.app_logs")}>{content}</pre>
          : !busy && !error && <p class="hint" role="status">{t("editor.app_logs_empty")}</p>}
      </Group>
    </>
  );
}

function SettingsBody() {
  const [tab, setTab] = useState<Tab>("general");
  const [mac, setMac] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [target, setTarget] = useState<string | null>(null);
  const search = useRef<HTMLInputElement>(null);
  const searching = query.trim() !== "";
  const [live, refreshAccess] = useAccess(3000, tab === "devices" || searching);
  useEffect(() => { void api<{ macos: boolean }>("GET", "/api/admin/macos/permissions").then((v) => setMac(v.macos), () => {}); }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); search.current?.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  // A panel may still be loading when the search lands on it, so the row is looked for until it shows up.
  useEffect(() => {
    if (!target) return;
    let tries = 0;
    const id = setInterval(() => {
      const el = document.getElementById(`set-${target}`);
      if (!el && ++tries < 30) return;
      clearInterval(id);
      setTarget(null);
      if (!el) return;
      const fold = el.closest("details");
      if (fold) fold.open = true;
      el.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      el.classList.remove("found");
      void el.offsetWidth;
      el.classList.add("found");
    }, 60);
    return () => clearInterval(id);
  }, [target]);

  const found = useMemo(() => {
    if (!searching) return [];
    const settings = INDEX.filter(([, id]) => id !== "macos" || mac)
      .map(([at, id, label]) => {
        const name = t(label), where = t(TABS.find((x) => x.id === at)!.label);
        return { at, id, name, where, score: fuzzy(query, `${name} ${where} ${t(`settings.kw_${id.replace(/-/g, "_")}`)}`) + fuzzy(query, name) };
      });
    const casts = new Set(live.casts ?? []);
    const ips = new Set([...(live.clients ?? []).map((c) => c.ip), ...live.refused, ...casts]);
    const devices = [...ips].map((ip) => {
      const name = deviceLabel(ip, live.names?.[ip]);
      return { at: "devices" as const, id: `${casts.has(ip) ? "cast" : "device"}-${ip}`, name,
        where: t("settings.devices"), score: 2 * fuzzy(query, name) };
    });
    return [...settings, ...devices].filter((r) => r.score > 0).sort((a, b) => b.score - a.score).slice(0, 8);
  }, [query, mac, live, searching]);
  const go = (r: (typeof found)[number]) => { setTab(r.at); setQuery(""); setTarget(r.id); };
  const current = TABS.find((x) => x.id === tab)!;

  return (
    <div class={`ext settings${tab === "vision" && !searching ? " vision-settings" : ""}`}>
      <div class="settings-side">
        <label class="settings-search">
          <Icon name="search" size={16} />
          <input ref={search} type="search" value={query} placeholder={t("settings.search")} aria-label={t("settings.search")}
            aria-controls="settings-panel" onInput={(e) => { setQuery(e.currentTarget.value); setActive(0); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setActive(Math.min(active + 1, found.length - 1)); }
              else if (e.key === "ArrowUp") { e.preventDefault(); setActive(Math.max(active - 1, 0)); }
              else if (e.key === "Enter" && found[active]) go(found[active]);
              else if (e.key === "Escape" && query) { e.preventDefault(); setQuery(""); }
            }} />
          {!query && <kbd>Ctrl K</kbd>}
        </label>
        <ul class={`ext-list${searching ? " quiet" : ""}`} role="tablist" aria-label={t("editor.settings")} style={{ "--at": TABS.findIndex((x) => x.id === tab) }}>
          {TABS.map((s) => (
            <li key={s.id}>
              <button type="button" role="tab" aria-selected={tab === s.id} aria-controls="settings-panel" class={`ext-row${tab === s.id ? " on" : ""}`}
                onClick={() => { setTab(s.id); setQuery(""); }}>
                <Icon name={s.icon} size={18} />
                <span class="ext-name">{t(s.label)}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div class="ext-detail" id="settings-panel" role="tabpanel" key={searching ? "search" : tab}>
        {searching ? (
          <>
            <header class="settings-head">
              <h3>{t("settings.results")}</h3>
              <p role="status">{found.length ? t("settings.results_hint") : t("settings.no_result")}</p>
            </header>
            <ul class="settings-found">
              {found.map((r, i) => (
                <li key={r.id}>
                  <button type="button" class={i === active ? "active" : ""} onPointerMove={() => i !== active && setActive(i)} onClick={() => go(r)}>
                    <Icon name={TABS.find((x) => x.id === r.at)!.icon} size={18} />
                    <span class="settings-found-name">{r.name}</span>
                    <span class="settings-found-where">{r.where}</span>
                    <Icon name="chevron-right" size={16} />
                  </button>
                </li>
              ))}
            </ul>
            {!found.length && (
              <a class="btn" href="https://discord.gg/M5Wr5Np6JK" target="_blank" rel="noreferrer"><Icon name="discord" size={16} />{t("setup.help_on_discord")}</a>
            )}
          </>
        ) : (
          <>
            <header class="settings-head">
              <h3>{t(current.label)}</h3>
              <p>{t(tab === "companions" ? "android.about" : `settings.about_${tab}`)}</p>
            </header>
            {tab === "general" ? <General /> : tab === "appearance" ? <Appearance /> : tab === "sounds" ? <><Sounds /><Soundboard /></> : tab === "devices" ? <Devices live={live} refresh={refreshAccess} /> : tab === "companions" ? <CompanionApps />
              : tab === "performance" ? <Performance /> : tab === "vision" ? <Vision /> : tab === "updates" ? <><OldEngine /><Updates /></> : tab === "suggest" ? <div id="set-suggest"><Suggest plain /></div> : <Help mac={mac} />}
          </>
        )}
      </div>
    </div>
  );
}

export function Settings({ onClose }: { onClose: () => void }) {
  return <Modal title={t("editor.settings")} wide onClose={onClose}><SettingsBody /></Modal>;
}
