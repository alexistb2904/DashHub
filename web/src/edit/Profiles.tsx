import { useId, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { appName, type Profile, type Trigger } from "../core/profiles";
import { allWidgets } from "../core/registry";
import { actionMeta, api, deck, plugins, say, type Action, type Deck, type Widget } from "../core/store";
import { Fields } from "./Fields";
import { CondList } from "./Logic";
import { addFromCatalogue, Catalogue, CatalogueState, pickedLine, useCatalogue, type Pick } from "./Catalogue";
import { mutate, uid } from "./model";
import { Modal, Switch } from "./ui";

type Preview = {
  name: string; pages: { name: string; widgets: number }[]; sequences: string[]; automations: number;
  requires: string[]; missing: string[]; review: { page: string; item: string; action: string }[]; legacy: boolean;
};

const list = (): Profile[] => deck.value?.profiles ?? [];
const save = (next: Profile[]) => mutate((d) => (d.profiles = next));

async function download(profile?: string) {
  const data = await api("GET", `/api/admin/export${profile ? `?profile=${profile}` : ""}`);
  const text = JSON.stringify(data, null, 1);
  const name = `dashhub-${String(data.profile.name).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "") || "profile"}.json`;
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([text], { type: "application/json" })), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  say(t("profiles.exported_name", { name }));
}

function* walk(list?: Action[]): Generator<Action> {
  for (const a of list ?? []) {
    if (!a || typeof a !== "object") continue;
    yield a;
    for (const key of ["then", "else", "actions"]) yield* walk(a[key]);
    for (const branch of a.branches ?? []) yield* walk(branch?.then);
  }
}

/** What an imported profile keeps turned off until the owner approves it: its sensitive widgets, the actions they and their sequences run, and its API requests. */
function pending(d: Deck, p: Profile) {
  const widgets = d.pages.filter((x) => p.pages.includes(x.id)).flatMap((x) => x.widgets);
  const actions = widgets.flatMap((w) => [...walk(w.actions), ...walk(w.holdActions), ...walk(w.doubleActions)]);
  const called = new Set<string>();
  for (let i = 0; i < actions.length; i++) {
    const a = actions[i];
    const seq = a.do === "flow.call" && !called.has(a.sequence) && d.sequences?.find((s) => s.id === a.sequence);
    if (seq) { called.add(seq.id); actions.push(...walk(seq.actions)); }
  }
  const read = JSON.stringify(widgets);
  const apis = (d.apis ?? []).filter((x) => x.review && read.includes(`api.${x.name}`));
  return { widgets: widgets.filter((w) => w.review), actions: actions.filter((a) => a.review), apis };
}

function Review({ p }: { p: Profile }) {
  const { widgets, actions, apis } = pending(deck.value!, p);
  const label = (w: Widget) => w.label || allWidgets().find((m) => m.type === w.type)?.label || w.type;
  const names = [...new Set([...widgets.map(label), ...actions.map((a) => actionMeta.value.get(a.do)?.label ?? a.do), ...apis.map((x) => `api.${x.name}`)])];
  const approve = () => mutate((d) => {
    const own = d.profiles?.find((x) => x.id === p.id);
    if (!own) return;
    const left = pending(d, own);
    for (const w of left.widgets) delete w.review;
    for (const a of left.actions.filter((a) => !a.todo)) { delete a.off; delete a.review; }
    for (const x of left.apis.filter((x) => !x.todo)) { x.enabled = true; delete x.review; }
    const rest = pending(d, own);
    if (!rest.widgets.length && !rest.actions.length && !rest.apis.length) delete own.review;
  });
  if (!names.length) return null;
  return (
    <section class="prof-card prof-review" role="region" aria-label={t("profiles.to_approve")}>
      <div class="prof-card-head">
        <h3><Icon name="shield" size={16} />{t("profiles.to_approve")}</h3>
        <span class="hint">{t("profiles.to_approve_hint")}</span>
      </div>
      <span class="chips">{names.map((n) => <span key={n} class="chip">{n}</span>)}</span>
      <div class="row">
        <button type="button" class="btn primary small" onClick={approve}><Icon name="check" size={14} />{t("profiles.turn_them_on")}</button>
      </div>
    </section>
  );
}

const pluginName = (id: string) => plugins.value.find((p) => p.id === id)?.name ?? id;

type Mode = Trigger | "any";
const TRIGGERS: [Mode, string, string][] = [
  ["manual", "profiles.trigger_manual", "user"],
  ["foreground", "profiles.trigger_foreground", "window"],
  ["launch", "profiles.trigger_launch", "rocket"],
  ["fullscreen", "profiles.trigger_fullscreen", "monitor"],
  ["any", "profiles.trigger_any", "gamepad"],
];
const TRIGGER_HINTS = {
  foreground: "profiles.trigger_foreground_hint", fullscreen: "profiles.trigger_fullscreen_hint",
  launch: "profiles.trigger_launch_hint", manual: "profiles.trigger_manual_hint", any: "profiles.trigger_any_hint",
};
const modeOf = (p: Profile): Mode => (p.trigger !== "manual" && p.anyFullscreen ? "any" : p.trigger ?? "foreground");

function AppList({ apps, onChange }: { apps: string[]; onChange: (apps: string[]) => void }) {
  return (
    <>
      {apps.length > 0 && (
        <span class="chips">
          {apps.map((app) => (
            <span key={app} class="chip on">{app}
              <button type="button" class="chip-x" aria-label={t("profiles.remove_app", { app })} onClick={() => onChange(apps.filter((x) => x !== app))}><Icon name="x" size={12} /></button>
            </span>
          ))}
        </span>
      )}
      <Fields fields={[{ key: "add", label: t("profiles.add_an_app"), kind: "process" }]} values={{ add: "" }}
        onChange={({ add }) => add && !apps.some((app) => appName(app) === appName(add)) && onChange([...apps, add])} />
    </>
  );
}

// "steam.exe, steam, steam.app, discord.exe…" reads as "steam, discord +3": one name per app, the first two.
function appsLine(apps: string[]) {
  const names = [...new Set(apps.map(appName))];
  return names.slice(0, 2).join(", ") + (names.length > 2 ? ` +${names.length - 2}` : "");
}

const pagesLine = (p: Profile) => t(p.pages.length === 1 ? "profiles.one_page" : "profiles.n_pages", { n: p.pages.length });

function Detail({ p, onChange, onRemove }: { p: Profile; onChange: (p: Profile) => void; onRemove: () => void }) {
  const pages = deck.value!.pages;
  const [confirm, setConfirm] = useState(false);
  const mode = modeOf(p);
  const defaultId = useId();
  const own = pages.filter((x) => p.pages.includes(x.id));
  const togglePage = (id: string) => onChange({ ...p, pages: p.pages.includes(id) ? p.pages.filter((x) => x !== id) : pages.filter((x) => x.id === id || p.pages.includes(x.id)).map((x) => x.id) });
  return (
    <div class="ext-detail prof-detail">
      <header class="prof-head">
        <input class="auto-name" value={p.name} aria-label={t("profiles.profile_name")} onInput={(e) => onChange({ ...p, name: e.currentTarget.value })} />
        <button type="button" class="btn small" onClick={() => void download(p.id).catch((e) => say(e.message))}><Icon name="download" size={14} />{t("profiles.export")}</button>
        <button type="button" class="btn small danger" onClick={() => (confirm ? onRemove() : setConfirm(true))}>
          <Icon name="trash" size={14} />{confirm ? t("editor.confirm") : t("profiles.delete_profile")}
        </button>
      </header>
      {confirm && <span class="hint prof-confirm">{t("profiles.its_pages_stay_in_the_deck")}</span>}
      <Review p={p} />

      <section class="prof-card">
        <div class="prof-card-head">
          <h3>{t("editor.pages")}</h3>
          <span class="hint">{p.pages.length ? t("profiles.screens_on_this_profile_show_n", { n: p.pages.length }) : t("profiles.no_page_yet_screens_show_all")}</span>
        </div>
        <span class="chips">
          {pages.map((page) => (
            <button type="button" key={page.id} class={`chip${p.pages.includes(page.id) ? " on" : ""}`} aria-pressed={p.pages.includes(page.id)} onClick={() => togglePage(page.id)}>
              <Icon name={page.icon} size={14} />{page.name}
            </button>
          ))}
        </span>
        {own.length > 1 && <div class="prof-sub">
          <div class="field inline">
            <label class="label" for={defaultId}>{t("profiles.default_page")}</label>
            <select id={defaultId} class="select-btn" name="defaultPage" value={own.some((x) => x.id === p.defaultPage) ? p.defaultPage : own[0].id} aria-describedby={`${defaultId}-hint`}
              onChange={(e) => onChange({ ...p, defaultPage: e.currentTarget.value })}>
              {own.map((page) => <option key={page.id} value={page.id}>{page.name}</option>)}
            </select>
          </div>
          <span class="hint" id={`${defaultId}-hint`}>{t("profiles.default_page_hint")}</span>
        </div>}
      </section>

      <section class="prof-card">
        <div class="prof-card-head"><h3>{t("profiles.switch_mode")}</h3></div>
        <div class="prof-triggers" role="radiogroup" aria-label={t("profiles.switch_mode")}>
          {TRIGGERS.map(([value, label, icon]) => (
            <button type="button" key={value} role="radio" aria-checked={mode === value} class={`prof-trigger${mode === value ? " on" : ""}`}
              onClick={() => onChange({ ...p, trigger: value === "any" ? "fullscreen" : value, anyFullscreen: value === "any" })}>
              <Icon name={icon} size={18} />
              <span><strong>{t(label)}</strong><span class="hint">{t(TRIGGER_HINTS[value])}</span></span>
            </button>
          ))}
        </div>
        {mode !== "manual" && <>
          {mode === "any" ? <div class="prof-sub">
            <h4>{t("profiles.apps_left_out")}</h4>
            <AppList apps={p.exclude ?? []} onChange={(exclude) => onChange({ ...p, exclude })} />
            <span class="hint">{t("profiles.apps_left_out_hint")}</span>
          </div> : <div class="prof-sub">
            <h4>{t("profiles.apps_that_switch_to_it")}</h4>
            <AppList apps={p.apps} onChange={(apps) => onChange({ ...p, apps })} />
            <span class="hint">{t("profiles.apps_hint")}</span>
          </div>}
          <div class="prof-sub">
            <h4>{t("profiles.only_if")}</h4>
            <span class="hint">{t("profiles.only_if_hint")}</span>
            {p.only?.conds.length
              ? <CondList flat conds={p.only.conds} join={p.only.join} onChange={(conds, join) => onChange({ ...p, only: conds.length ? { conds, join } : undefined })} />
              : <button type="button" class="btn dashed small prof-add" onClick={() => onChange({ ...p, only: { conds: [{ path: "", op: "true" }], join: "and" } })}>
                <Icon name="plus" size={14} />{t("editor.condition")}
              </button>}
          </div>
        </>}
      </section>

      <section class="prof-card">
        <div class="prof-card-head"><h3>{t("profiles.display")}</h3></div>
        <Fields fields={[{ key: "icon", label: t("editor.icon_in_the_side_rail"), kind: "icon" }]} values={p} onChange={(patch) => onChange({ ...p, ...patch })} />
        <div class="prof-sub">
          <div class="field inline">
            <span class="label">{t("profiles.hide_navigation")}</span>
            <Switch checked={!!p.immersive} label={t("profiles.hide_navigation")} onChange={(immersive) => onChange({ ...p, immersive })} />
          </div>
          <span class="hint">{t("profiles.hide_navigation_hint")}</span>
        </div>
      </section>
    </div>
  );
}

function ImportPreview({ file, preview, onDone, onCancel }: { file: unknown; preview: Preview; onDone: (id: string) => void; onCancel: () => void }) {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const out = await api<{ profile: string; deck: Deck }>("POST", "/api/admin/import", file);
      deck.value = out.deck;
      onDone(out.profile);
    } catch (e) {
      say((e as Error).message);
      setBusy(false);
    }
  };
  const widgets = preview.pages.reduce((n, p) => n + p.widgets, 0);
  return (
    <div class="ext-detail auto-detail">
      <h3 class="settings-title">{t("profiles.import_name", { name: preview.name })}</h3>
      <p class="auto-when">{t("profiles.n_pages_n_items", { pages: preview.pages.length, items: widgets })}{preview.legacy ? ` · ${t("profiles.older_deck_file")}` : ""}</p>
      <section>
        <h4>{t("editor.pages")}</h4>
        <span class="chips">{preview.pages.map((p, i) => <span key={i} class="chip">{p.name || t("editor.page")} · {p.widgets}</span>)}</span>
        {(preview.sequences.length > 0 || preview.automations > 0) && (
          <span class="hint">{t("profiles.also_n_sequences_n_automations", { s: preview.sequences.length, a: preview.automations })}</span>
        )}
      </section>
      {preview.missing.length > 0 && (
        <section>
          <h4>{t("profiles.missing_extensions")}</h4>
          <span class="chips">{preview.missing.map((id) => <span key={id} class="chip">{pluginName(id)}</span>)}</span>
          <span class="hint warn">{t("profiles.missing_hint")}</span>
        </section>
      )}
      {preview.review.length > 0 && (
        <section>
          <h4>{t("profiles.switched_off_until_you_check")}</h4>
          <ul class="import-review">
            {preview.review.map((r, i) => (
              <li key={i}><Icon name="alert" size={14} /><span>{[r.page, r.item].filter(Boolean).join(" · ")}</span><code dir="ltr">{r.action}</code></li>
            ))}
          </ul>
          <span class="hint">{t("profiles.review_hint")}</span>
        </section>
      )}
      <div class="row end import-foot">
        <span class="hint">{t("profiles.nothing_runs_during_the_import")}</span>
        <button type="button" class="btn ghost" disabled={busy} onClick={onCancel}>{t("profiles.cancel")}</button>
        <button type="button" class="btn primary" disabled={busy} onClick={() => void run()}><Icon name="upload" size={14} />{t("profiles.import_as_a_new_profile")}</button>
      </div>
    </div>
  );
}

/** The catalogue in the detail pane: a profile's whole set in one click, or a few pages gathered into a new profile. */
function FromCatalogue({ onDone, onCancel }: { onDone: (id: string) => void; onCancel: () => void }) {
  const { data, error, retry } = useCatalogue();
  const [pick, setPick] = useState<Pick>({ templates: [] });
  const [busy, setBusy] = useState(false);
  const create = async (templates: string[], pack?: string) => {
    setBusy(true);
    try {
      const out = await addFromCatalogue(templates, pack ? { pack } : { name: t("profiles.new_profile"), icon: "layers" });
      say(t("profiles.profile_created", { name: out.profile!.name }));
      onDone(out.profile!.id);
    } catch (e) {
      say((e as Error).message);
      setBusy(false);
    }
  };
  const n = pick.templates.length;
  return (
    <div class="ext-detail prof-catalogue">
      <h3 class="settings-title">{t("profiles.from_catalogue")}</h3>
      {data ? (
        <Catalogue data={data} pick={pick} onPick={setPick} busy={busy}
          packAction={{ label: () => t("editor.catalogue_create_profile"), icon: "plus", run: (p) => void create(p.pages, p.id) }} />
      ) : <CatalogueState error={error} retry={retry} />}
      <div class="row end prof-catalogue-foot">
        <span class="hint" role="status">{pickedLine(pick, null)}</span>
        <button type="button" class="btn ghost" disabled={busy} onClick={onCancel}>{t("profiles.cancel")}</button>
        <button type="button" class="btn primary" disabled={busy || !n} onClick={() => void create(pick.templates)}>
          <Icon name="plus" size={14} />{t("profiles.create_a_profile")}
        </button>
      </div>
    </div>
  );
}

export function Profiles({ onClose }: { onClose: () => void }) {
  const items = list();
  const [current, setCurrent] = useState<string | undefined>(items[0]?.id);
  const [incoming, setIncoming] = useState<{ file: unknown; preview: Preview } | null>(null);
  const [browsing, setBrowsing] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const selected = items.find((p) => p.id === current) ?? items[0];
  const replace = (p: Profile) => save(items.map((x) => (x.id === p.id ? p : x)));
  const add = () => {
    const p: Profile = { id: uid(), name: t("profiles.new_profile"), icon: "layers", pages: [], apps: [] };
    save([...items, p]);
    setCurrent(p.id);
    setIncoming(null);
    setBrowsing(false);
  };
  const read = async (file?: File) => {
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      setIncoming({ file: data, preview: await api<Preview>("POST", "/api/admin/import/preview", data) });
      setBrowsing(false);
    } catch (e) {
      say(e instanceof SyntaxError ? t("profiles.this_file_isnt_valid_json") : (e as Error).message);
    } finally {
      if (input.current) input.current.value = "";
    }
  };
  return (
    <Modal title={t("profiles.profiles")} wide onClose={onClose}>
      <div class="ext prof">
        <div class="auto-side">
          <ul class="ext-list" role="tablist" aria-label={t("profiles.profiles")}>
            {items.map((p) => (
              <li key={p.id}>
                <button type="button" role="tab" aria-selected={!incoming && !browsing && p.id === selected?.id} class={`ext-row auto-row${!incoming && !browsing && p.id === selected?.id ? " on" : ""}`}
                  onClick={() => { setCurrent(p.id); setIncoming(null); setBrowsing(false); }}>
                  <Icon name={p.icon} size={18} />
                  <span class="auto-row-text">
                    <span class="ext-name">{p.name || t("logic.untitled")}</span>
                    <span class="auto-row-when">{modeOf(p) === "any" || modeOf(p) === "manual" ? t(TRIGGERS.find(([m]) => m === modeOf(p))![1]) : pagesLine(p) + (p.apps.length ? ` · ${appsLine(p.apps)}` : "")}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <button type="button" class="btn dashed" onClick={add}><Icon name="plus" size={14} />{t("profiles.new_profile")}</button>
          <button type="button" class={`btn${browsing ? " primary" : ""}`} aria-pressed={browsing}
            onClick={() => { setBrowsing(true); setIncoming(null); }}><Icon name="sparkle" size={14} />{t("profiles.from_catalogue")}</button>
          <button type="button" class="btn" onClick={() => input.current?.click()}><Icon name="upload" size={14} />{t("profiles.import")}</button>
          <button type="button" class="btn ghost" onClick={() => void download().catch((e) => say(e.message))}><Icon name="download" size={14} />{t("profiles.export_every_page")}</button>
          <input ref={input} type="file" accept=".json,application/json" hidden onChange={(e) => void read(e.currentTarget.files?.[0])} />
        </div>
        {browsing ? (
          <FromCatalogue onCancel={() => setBrowsing(false)} onDone={(id) => { setBrowsing(false); setCurrent(id); }} />
        ) : incoming ? (
          <ImportPreview file={incoming.file} preview={incoming.preview} onCancel={() => setIncoming(null)}
            onDone={(id) => { setIncoming(null); setCurrent(id); say(t("profiles.imported_check_the_switched_off")); }} />
        ) : selected ? (
          <Detail key={selected.id} p={selected} onChange={replace} onRemove={() => { save(items.filter((x) => x.id !== selected.id)); setCurrent(undefined); }} />
        ) : (
          <div class="ext-detail auto-empty">
            <span class="es-icon"><Icon name="layers" size={26} /></span>
            <h3>{t("profiles.no_profile_yet")}</h3>
            <p>{t("profiles.a_profile_groups_pages")}</p>
            <div class="row">
              <button type="button" class="btn primary" onClick={() => setBrowsing(true)}><Icon name="sparkle" size={14} />{t("profiles.from_catalogue")}</button>
              <button type="button" class="btn" onClick={add}><Icon name="plus" size={14} />{t("profiles.create_a_profile")}</button>
            </div>
          </div>
        )}
      </div>
    </Modal>
  );
}
