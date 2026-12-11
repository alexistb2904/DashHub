import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { restartAndOpen } from "../core/server";
import { api, plugins, say, state, type PluginInfo } from "../core/store";
import { AgentHooks } from "./AgentHooks";
import { ActivityHistory } from "./ActivityHistory";
import { computerBrightness, editorPlugins } from "./catalog";
import type { ExtensionUpdate } from "./ExtensionUpdates";
import { Fields } from "./Fields";
import { fuzzy } from "./search";
import { Market } from "./Market";
import { SoundManager } from "./SoundManager";
import { Modal, Switch } from "./ui";
import { ExtensionVision } from "./Vision";

const put = (id: string, body: unknown) => api("PUT", `/api/admin/plugin/${id}`, body).catch((e) => say(e.message));

function UpdateCheck({ p }: { p: PluginInfo }) {
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState(false);
  const [installed, setInstalled] = useState(false);
  const found = ((state.value.extension_updates ?? []) as ExtensionUpdate[]).find((u) => u.slug === p.id);
  const run = async (job: () => Promise<unknown>, failed: string) => {
    setBusy(true);
    try {
      await job();
    } catch {
      say(t(failed));
    } finally {
      setBusy(false);
    }
  };
  if (installed) return (
    <div class="ext-update">
      <p role="status">{t("editor.ext_updates_done")}</p>
      <button type="button" class="btn primary" onClick={() => restartAndOpen("/edit").catch((e) => say(e.message))}>{t("editor.market_restart")}</button>
    </div>
  );
  if (found) return (
    <div class="ext-update">
      <p>{t("editor.ext_update_available", { version: found.to.version })}</p>
      <button type="button" class="btn primary" disabled={busy}
        onClick={() => run(async () => { await api("POST", "/api/admin/market/install", { slug: p.id, tag: found.to.tag }); setInstalled(true); }, "editor.ext_updates_failed_one")}>
        {t(busy ? "editor.ext_updates_updating" : "editor.ext_update_install")}
      </button>
      <p class="hint warn" role="note">{t("editor.ext_updates_disclaimer")}</p>
    </div>
  );
  return (
    <div class="ext-update">
      {checked && <p class="hint" role="status">{t("editor.ext_up_to_date")}</p>}
      <button type="button" class="btn" disabled={busy}
        onClick={() => run(async () => { await api("POST", "/api/admin/market/updates", { slug: p.id }); setChecked(true); }, "editor.ext_check_failed")}>
        {t(busy ? "editor.ext_checking" : "editor.ext_check_updates")}
      </button>
    </div>
  );
}

// A status line often names a page to open on this PC (a sign-in, a setup page): it becomes a link.
const linked = (text: string) => text.split(/(https?:\/\/[^\s"<>]+[^\s"<>.,;:!?)])/).map((part, i) =>
  i % 2 ? <a key={i} href={part} target="_blank" rel="noopener noreferrer">{part}</a> : part);

function Detail({ p }: { p: PluginInfo }) {
  const [draft, setDraft] = useState<Record<string, any>>(p.config ?? {});
  const [dirty, setDirty] = useState(false);
  const brightness = p.id === "windows" ? computerBrightness.value : undefined;
  const { widgets, presets, actions, controls } = p.adds;
  const provides = [
    widgets && (widgets > 1 ? t("editor.n_widgets", { n: widgets }) : t("editor.n_widget", { n: widgets })),
    presets && (presets > 1 ? t("editor.n_ready_made_items", { n: presets }) : t("editor.n_ready_made_item", { n: presets })),
    actions && (actions > 1 ? t("editor.n_actions", { n: actions }) : t("editor.n_action", { n: actions })),
    controls && (controls > 1 ? t("editor.n_slider_settings", { n: controls }) : t("editor.n_slider_setting", { n: controls })),
  ].filter(Boolean) as string[];
  if (p.load_error) return (
    <div class="ext-detail">
      <h3>{p.name}</h3>
      <p class="hint warn" role="alert">{t("editor.ext_load_error", { error: p.load_error })}</p>
      {p.removable && <Uninstall p={p} />}
    </div>
  );
  return (
    <div class="ext-detail">
      <header class="ext-head">
        <span class="lib-key"><Icon name={p.icon} size={24} /></span>
        <div class="ext-title">
          <h3>{p.name}{p.version && <span class="ext-version">v{p.version.replace(/^v/, "")}</span>}</h3>
          <p>{p.description}</p>
        </div>
        {p.builtin ? <span class="tag">{t("editor.always_on")}</span> : <Switch checked={p.enabled} label={t("editor.turn_on_name", { name: p.name })} onChange={(on) => put(p.id, { enabled: on })} />}
      </header>
      {p.version && <UpdateCheck key={p.id} p={p} />}
      {p.enabled ? p.status && <p class="plugin-status">{linked(p.status)}</p> : (
        <div class="plugin-off">
          <p>{t("editor.off_it_does_nothing")}</p>
          <button type="button" class="btn primary" onClick={() => put(p.id, { enabled: true })}>{t("editor.turn_on")}</button>
        </div>
      )}
      <section class={p.enabled ? undefined : "ext-off"}>
        <h4>{t("editor.what_it_adds")}</h4>
        {provides.length ? <span class="chips">{provides.map((x) => <span key={x} class="chip static">{x}</span>)}</span>
          : <p class="hint">{t("editor.nothing_to_add_to_a_page")}</p>}
        {p.id === "activity" && p.enabled && <p class="act-start"><Icon name="grid" size={16} />{t("activity.how_to_start")}</p>}
      </section>
      {brightness && (
        <section>
          <h4>{brightness.name}</h4>
          <p class="hint">{brightness.description}</p>
        </section>
      )}
      {p.id === "activity" && p.enabled && <ActivityHistory />}
      <section>
        <h4>{t("editor.settings")}</h4>
        {p.setup_help && <p class="hint">{p.setup_help}</p>}
        {!(p.settings?.length) ? <p class="hint">{t("editor.this_extension_has_no_settings")}</p>
          : (
            <>
              <Fields fields={p.settings!} values={draft} onChange={(patch) => { setDraft({ ...draft, ...patch }); setDirty(true); }} />
              {p.secrets_set?.length ? <span class="hint">{t("editor.a_secret_is_already_saved_its")}</span> : null}
              <div class="row end">
                <button type="button" class="btn primary" disabled={!dirty} onClick={async () => { await put(p.id, { config: draft }); setDirty(false); say(t("editor.settings_saved")); }}>
                  {t("editor.save")}
                </button>
              </div>
            </>
          )}
      </section>
      {p.id === "soundboard" && p.enabled && (
        <section>
          <h4>{t("sounds.manager")}</h4>
          <p class="hint">{t("sounds.manage_hint")}</p>
          <ManageSounds />
        </section>
      )}
      <ExtensionVision key={p.id} plugin={p.id} />
      {p.credits?.length ? (
        <section>
          <h4>{t("editor.credits")}</h4>
          <p class="hint">{t("editor.this_extension_uses_data_from")}</p>
          <span class="chips">
            {p.credits.map((c) => <a key={c.url} class="chip" href={c.url} target="_blank" rel="noopener noreferrer">{c.name}</a>)}
          </span>
        </section>
      ) : null}
      {p.id === "agents" && (
        <section>
          <h4>{t("hooks.agent_hooks")}</h4>
          <AgentHooks />
        </section>
      )}
      {p.removable && <Uninstall p={p} />}
    </div>
  );
}

function Uninstall({ p }: { p: PluginInfo }) {
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const remove = async () => {
    setBusy(true);
    setError(false);
    try {
      await api("DELETE", `/api/admin/plugin/${encodeURIComponent(p.id)}`);
      plugins.value = plugins.value.filter((plugin) => plugin.id !== p.id);
      say(t("editor.ext_uninstalled", { name: p.name }));
    } catch {
      setError(true);
      setBusy(false);
    }
  };
  return (
    <section>
      {confirm && <p class="hint">{t("editor.ext_uninstall_confirm", { name: p.name })}</p>}
      {error && <p class="hint warn" role="alert">{t("editor.ext_uninstall_failed")}</p>}
      <div class="row">
        <button type="button" class="btn danger" disabled={busy} onClick={() => confirm ? void remove() : setConfirm(true)}>
          {t(confirm ? "editor.ext_uninstall_now" : "editor.ext_uninstall")}
        </button>
        {confirm && <button type="button" class="btn" disabled={busy} onClick={() => { setConfirm(false); setError(false); }}>{t("editor.market_cancel")}</button>}
      </div>
    </section>
  );
}

const MARKET = "@market";
const LAST_EXTENSION = "dashhub.editor.lastExtension";

export function Extensions({ onClose, install }: { onClose: () => void; install?: string }) {
  const catalog = editorPlugins.value;
  const [current, setCurrent] = useState(() => {
    if (install) return MARKET;
    let saved: string | null = null;
    try { saved = localStorage.getItem(LAST_EXTENSION); } catch { /* Storage may be unavailable. */ }
    return (saved && (!catalog.length || catalog.some((p) => p.id === saved)) ? saved : undefined)
      ?? catalog.find((p) => !p.builtin)?.id ?? catalog[0]?.id;
  });
  const selectExtension = (id: string) => {
    setCurrent(id);
    if (id !== MARKET) {
      try { localStorage.setItem(LAST_EXTENSION, id); } catch { /* Storage may be unavailable. */ }
    }
  };
  const [query, setQuery] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const selected = current === MARKET ? null : catalog.find((p) => p.id === current) ?? catalog[0];
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); search.current?.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const searching = query.trim() !== "";
  const brightnessName = computerBrightness.value?.name ?? "";
  const shown = searching
    ? catalog.map((p) => ({
      p, score: fuzzy(query, `${p.name} ${p.description ?? ""} ${p.id}`) + fuzzy(query, p.name) +
        (p.id === "windows" ? fuzzy(query, brightnessName) : 0),
    })).filter((r) => r.score > 0).sort((a, b) => b.score - a.score).map((r) => r.p)
    : catalog;
  return (
    <Modal title={t("editor.extensions")} wide onClose={onClose}>
      <div class="ext">
        <div class="settings-side ext-side">
          <label class="settings-search">
            <Icon name="search" size={16} />
            <input ref={search} type="search" value={query} placeholder={t("editor.search_extensions")} aria-label={t("editor.search_extensions")}
              onInput={(e) => setQuery(e.currentTarget.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && shown[0]) { selectExtension(shown[0].id); setQuery(""); }
                else if (e.key === "Escape" && query) { e.preventDefault(); e.stopPropagation(); setQuery(""); }
              }} />
            {!query && <kbd>Ctrl K</kbd>}
          </label>
          <ul class="ext-list" role="tablist" aria-label={t("editor.extensions")}>
            {shown.map((p) => (
              <li key={p.id}>
                <button type="button" role="tab" aria-selected={p.id === selected?.id} class={`ext-row${p.id === selected?.id ? " on" : ""}${p.enabled ? "" : " off"}`}
                  onClick={() => selectExtension(p.id)}>
                  <Icon name={p.icon} size={18} />
                  <span class="ext-name">{p.name}</span>
                  {!p.enabled && <span class="tag">{t(p.load_error ? "editor.ext_error" : "editor.off_2")}</span>}
                </button>
              </li>
            ))}
            {searching && !shown.length && <li class="hint ext-none" role="status">{t("editor.no_extension_matches")}</li>}
            <li>
              <button type="button" role="tab" aria-selected={current === MARKET} class={`ext-row${current === MARKET ? " on" : ""}`} onClick={() => setCurrent(MARKET)}>
                <Icon name="download" size={18} />
                <span class="ext-name">{t("editor.market_get")}</span>
              </button>
            </li>
          </ul>
        </div>
        {current === MARKET ? <Market initial={install} /> : selected && <Detail key={`${selected.id}-${JSON.stringify(selected.config)}`} p={selected} />}
      </div>
    </Modal>
  );
}

export function ManageSounds() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" class="btn" onClick={() => setOpen(true)}><Icon name="music" size={16} />{t("sounds.manage")}</button>
      {open && <SoundManager onClose={() => setOpen(false)} />}
    </>
  );
}

export function QuickSettings({ p, only }: { p: PluginInfo; only?: string[] }) {
  const fields = (p.settings ?? []).filter((f) => (only ? only.includes(f.key) : f.quick));
  const [draft, setDraft] = useState<Record<string, any>>(p.config ?? {});
  const timer = useRef(0);
  useEffect(() => () => clearTimeout(timer.current), []);
  const saved = JSON.stringify(p.config ?? {});
  useEffect(() => setDraft(JSON.parse(saved)), [saved]);
  if (!fields.length) return null;
  return (
    <Fields fields={fields} values={draft} onChange={(patch) => {
      const next = { ...draft, ...patch };
      setDraft(next);
      clearTimeout(timer.current);
      timer.current = window.setTimeout(() => put(p.id, { config: next }), 400);
    }} />
  );
}
