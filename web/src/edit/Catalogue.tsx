import type { ComponentChildren } from "preact";
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import type { Profile } from "../core/profiles";
import { allWidgets } from "../core/registry";
import { api, deck, loadPlugins, pageIndex, plugins, say, type Page, type Widget } from "../core/store";
import { mutate, selected as selectedTile } from "./model";
import { Modal } from "./ui";

export type Need = { id: string; name: string; installed: boolean; enabled: boolean; setup: boolean };
export type Template = { id: string; name: string; description: string; icon: string; tags: string[]; needs: Need[]; page: Page };
export type Pack = { id: string; name: string; description: string; icon: string; pages: string[]; more: string[]; match: number };
export type CatalogueData = { profiles: Pack[]; templates: Template[] };
/** What the owner picked: pages in order, and the profile they came with. */
export type Pick = { templates: string[]; pack?: string };

const FOR_YOU = "for-you", ALL = "all";

export function useCatalogue() {
  const [data, setData] = useState<CatalogueData | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const request = new AbortController();
    api<CatalogueData>("GET", "/api/admin/catalogue", undefined, request.signal).then(setData, (e) => {
      if (!request.signal.aborted) setError((e as Error).message);
    });
    return () => request.abort();
  }, [attempt]);
  return { data, error, retry: () => { setError(""); setAttempt(attempt + 1); } };
}

/** The three profiles that best match the apps and extensions found on this PC. Everyday stands in when none does. */
export function forYou(data: CatalogueData) {
  const found = data.profiles.filter((p) => p.match > 0).sort((a, b) => b.match - a.match);
  return found.length ? found.slice(0, 3) : data.profiles.slice(0, 1);
}

const WIDGET_ICONS: Record<string, string> = {
  "media.player": "music", "media.lyrics": "note", clock: "clock", timer: "timer", pomodoro: "timer", slider: "sliders",
  rings: "cpu", graph: "line-chart", gauge: "speed", value: "type", "agents.sessions": "bot", "agents.usage": "battery",
  "notifications.list": "bell",
};

function tileName(w: Widget, metas: ReturnType<typeof allWidgets>) {
  if (typeof w.label === "string" && w.label) return w.label;
  // Report widgets share one type: the preset with the same report names them better.
  const report = typeof w.report === "string" && plugins.value.flatMap((p) => p.presets)
    .find((p) => p.widget.type === w.type && p.widget.report === w.report);
  return report ? report.label : metas.find((m) => m.type === w.type)?.label ?? "";
}

/** A scaled plan of a page: each tile at its own place and size, with its icon and, when it fits, its name. */
export function PagePreview({ page, labels = true }: { page: Page; labels?: boolean }) {
  const metas = allWidgets();
  return (
    <div class="page-preview" style={{ "--cols": page.cols * 2, "--rows": page.rows * 2 }} aria-hidden="true">
      {page.widgets.map((w) => {
        const name = labels ? tileName(w, metas) : "";
        return (
          <span key={w.id} class={`pp-tile${w.type === "button" ? " pp-key" : ""}`}
            style={{ gridColumn: `${w.x + 1} / span ${w.w}`, gridRow: `${w.y + 1} / span ${w.h}` }}>
            <Icon name={w.icon || WIDGET_ICONS[w.type] || metas.find((m) => m.type === w.type)?.icon || "grid"} size={14} />
            {name && <span class="pp-name">{name}</span>}
          </span>
        );
      })}
    </div>
  );
}

const pluginIcon = (id: string) => plugins.value.find((p) => p.id === id)?.icon ?? "puzzle";

function Needs({ needs }: { needs: Need[] }) {
  if (!needs.length) return null;
  const off = needs.filter((n) => n.installed && !n.enabled).map((n) => n.name);
  const missing = needs.filter((n) => !n.installed).map((n) => n.name);
  const setup = needs.filter((n) => n.installed && n.setup).map((n) => n.name);
  const state = (n: Need) => (!n.installed ? "missing" : !n.enabled ? "off" : n.setup ? "setup" : "on");
  const titles = { missing: "editor.catalogue_missing", off: "editor.catalogue_will_turn_on", setup: "editor.catalogue_setup", on: "" };
  return (
    <>
      <span class="cat-needs">
        {needs.map((n) => (
          <span key={n.id} class={`cat-need ${state(n)}`} title={titles[state(n)] ? `${n.name}: ${t(titles[state(n)])}` : n.name}>
            <Icon name={pluginIcon(n.id)} size={12} />{n.name}
          </span>
        ))}
      </span>
      {(off.length > 0 || missing.length > 0 || setup.length > 0) && (
        <span class="cat-note">
          {[off.length ? t("editor.catalogue_turns_on", { names: off.join(", ") }) : "",
            setup.length ? t("editor.catalogue_needs_setup", { names: setup.join(", ") }) : "",
            missing.length ? t("editor.catalogue_not_installed", { names: missing.join(", ") }) : ""].filter(Boolean).join(" · ")}
        </span>
      )}
    </>
  );
}

function Card({ item, on, onToggle }: { item: Template; on: boolean; onToggle: () => void }) {
  return (
    <li class="cat-cell">
      <button type="button" class={`cat-card${on ? " on" : ""}`} aria-pressed={on} onClick={onToggle}>
        <span class="cat-shot">
          <PagePreview page={item.page} />
          <span class="cat-check" aria-hidden="true"><Icon name={on ? "check" : "plus"} size={14} /></span>
        </span>
        <span class="cat-title"><Icon name={item.icon} size={16} /><span>{item.name}</span></span>
        <span class="cat-desc">{item.description}</span>
        <Needs needs={item.needs} />
      </button>
    </li>
  );
}

export type PackAction = { label: (pack: Pack) => string; icon?: string; on?: (pack: Pack) => boolean; run: (pack: Pack) => void };

function PackCard({ pack, items, action, busy }: { pack: Pack; items: Template[]; action: PackAction; busy?: boolean }) {
  const on = !!action.on?.(pack);
  const count = items.length;
  return (
    <section class={`cat-pack${on ? " on" : ""}`} aria-label={pack.name}>
      <header class="cat-pack-head">
        <span class="cat-pack-icon"><Icon name={pack.icon} size={20} /></span>
        <span class="cat-pack-text">
          <h3>{pack.name}<span class="cat-pack-count">{t(count === 1 ? "profiles.one_page" : "profiles.n_pages", { n: count })}</span></h3>
          <span class="cat-desc">{pack.description}</span>
        </span>
        <button type="button" class="btn cat-pack-use" aria-pressed={action.on ? on : undefined}
          disabled={busy} onClick={() => action.run(pack)}>
          <Icon name={on ? "check" : action.icon ?? "layers"} size={16} />{action.label(pack)}
        </button>
      </header>
      <ul class="cat-pack-pages" style={{ "--n": Math.max(count, 1) }}>
        {items.map((item) => (
          <li key={item.id}>
            <PagePreview page={item.page} />
            <span>{item.name}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Catalogue({ data, pick, onPick, packAction, start, busy, children }: {
  data: CatalogueData; pick: Pick; onPick: (next: Pick) => void; packAction: PackAction;
  start?: string; busy?: boolean; children?: ComponentChildren;
}) {
  const [filter, setFilter] = useState(start ?? FOR_YOU);
  const [query, setQuery] = useState("");
  const chips = useRef<HTMLDivElement>(null);
  const byId = useMemo(() => new Map(data.templates.map((x) => [x.id, x])), [data]);
  const mine = useMemo(() => forYou(data), [data]);
  const list = (ids: string[]) => [...new Set(ids)].map((id) => byId.get(id)).filter((x): x is Template => !!x);
  useEffect(() => {
    chips.current?.querySelector('[aria-checked="true"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [filter]);

  const needle = query.trim().toLocaleLowerCase(locale());
  const packsById = new Map(data.profiles.map((p) => [p.id, p]));
  let packs: Pack[] = [];
  let shown: Template[];
  let heading: string;
  if (needle) {
    const hit = (s: string) => s.toLocaleLowerCase(locale()).includes(needle);
    packs = data.profiles.filter((p) => hit(p.name));
    shown = data.templates.filter((x) => hit(`${x.name} ${x.description} ${x.needs.map((n) => n.name).join(" ")} ${x.tags.map((id) => packsById.get(id)?.name ?? "").join(" ")}`));
    heading = t("editor.catalogue_all_pages");
  } else if (filter === ALL) {
    shown = data.templates;
    heading = t("editor.catalogue_all_pages");
  } else if (filter === FOR_YOU) {
    packs = mine;
    shown = list(mine.flatMap((p) => [...p.pages, ...p.more]));
    heading = t("editor.catalogue_pages_for_you");
  } else {
    const pack = packsById.get(filter)!;
    packs = [pack];
    shown = list([...pack.pages, ...pack.more]);
    heading = t("editor.catalogue_pages_of", { name: pack.name });
  }
  const toggle = (id: string) => onPick(pick.templates.includes(id)
    ? { ...pick, templates: pick.templates.filter((x) => x !== id) }
    : { ...pick, templates: [...pick.templates, id] });
  const choices: [string, string, string][] = [
    [FOR_YOU, "sparkle", t("editor.catalogue_for_you")], [ALL, "grid", t("editor.catalogue_all")],
    ...data.profiles.map((p): [string, string, string] => [p.id, p.icon, p.name]),
  ];
  const move = (e: KeyboardEvent) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = choices[(choices.findIndex(([id]) => id === filter) + step + choices.length) % choices.length][0];
    setFilter(next);
    setQuery("");
    requestAnimationFrame(() => chips.current?.querySelector<HTMLElement>('[aria-checked="true"]')?.focus());
  };
  return (
    <div class="cat">
      <div class="cat-bar">
        <div class="cat-filters" ref={chips} role="radiogroup" aria-label={t("editor.catalogue_filter")} onKeyDown={move}
          onWheel={(e) => { if (!e.deltaX) e.currentTarget.scrollLeft += e.deltaY; }}>
          {choices.map(([id, icon, label]) => {
            const on = !needle && filter === id;
            return (
              <button type="button" key={id} role="radio" aria-checked={on} tabIndex={on || (needle && id === FOR_YOU) ? 0 : -1}
                class={`cat-filter${on ? " on" : ""}`} onClick={() => { setFilter(id); setQuery(""); }}>
                <Icon name={icon} size={16} />{label}
              </button>
            );
          })}
        </div>
        <input type="search" class="cat-search" value={query} aria-label={t("editor.catalogue_search")}
          placeholder={t("editor.catalogue_search")} onInput={(e) => setQuery(e.currentTarget.value)} />
      </div>
      {packs.length > 0 && (
        <div class={`cat-packs${packs.length > 1 ? " many" : ""}`}>
          {packs.map((p) => <PackCard key={p.id} pack={p} items={list(p.pages)} action={packAction} busy={busy} />)}
        </div>
      )}
      <h3 class="cat-heading">{heading}<span>{shown.length}</span></h3>
      {shown.length ? (
        <ul class="cat-grid">
          {shown.map((item) => <Card key={item.id} item={item} on={pick.templates.includes(item.id)} onToggle={() => toggle(item.id)} />)}
        </ul>
      ) : <p class="cat-empty">{t("editor.nothing_matches_query", { query })}</p>}
      {children}
    </div>
  );
}

/** Loading and error states shared by the three places that show the catalogue. */
export function CatalogueState({ error, retry }: { error: string; retry: () => void }) {
  return error ? (
    <div class="cat-state">
      <p class="hint warn" role="alert">{error}</p>
      <button type="button" class="btn" onClick={retry}>{t("editor.market_retry")}</button>
    </div>
  ) : <p class="cat-state hint" role="status">{t("editor.loading")}</p>;
}

type Built = { pages: Page[]; profile: Profile | null; enabled: string[] };

/** Build the pages on the PC (it turns on what they need), then add them to the deck being edited, as one undo step. */
export async function addFromCatalogue(templates: string[], profile?: { pack?: string; name?: string; icon?: string }) {
  const out = await api<Built>("POST", "/api/admin/catalogue/apply", { templates, profile, mode: "build" });
  if (out.enabled.length) await loadPlugins();
  const first = deck.value?.pages.length ?? 0;
  mutate((d) => {
    d.pages.push(...out.pages);
    if (out.profile) d.profiles = [...(d.profiles ?? []), out.profile];
  }, true);
  if (!out.profile) {
    pageIndex.value = first;
    selectedTile.value = null;
  }
  return out;
}

/** The selection line: how many pages, and with which profile. */
export function pickedLine(pick: Pick, data: CatalogueData | null) {
  const n = pick.templates.length;
  const count = t(n === 0 ? "editor.catalogue_selected_none" : n === 1 ? "editor.catalogue_selected_one" : "editor.catalogue_selected_n", { n });
  const pack = pick.pack && data?.profiles.find((p) => p.id === pick.pack);
  return pack ? `${count} · ${t("editor.catalogue_with_profile", { name: pack.name })}` : count;
}

/** The editor's window: pick pages, or a profile's whole set, and add them after the current pages. */
export function PagesFromCatalogue({ onClose }: { onClose: () => void }) {
  const { data, error, retry } = useCatalogue();
  const [pick, setPick] = useState<Pick>({ templates: [] });
  const [busy, setBusy] = useState(false);
  const add = async (templates: string[]) => {
    setBusy(true);
    try {
      await addFromCatalogue(templates);
      say(t(templates.length === 1 ? "editor.catalogue_added_one" : "editor.catalogue_added_n", { n: templates.length }));
      onClose();
    } catch (e) {
      say((e as Error).message);
      setBusy(false);
    }
  };
  const n = pick.templates.length;
  return (
    <Modal title={t("editor.catalogue")} wide onClose={onClose} footer={data && <>
      <span class="hint" role="status">{pickedLine(pick, null)}</span>
      {n > 0 && <button type="button" class="btn ghost" disabled={busy} onClick={() => setPick({ templates: [] })}>{t("editor.catalogue_clear")}</button>}
      <button type="button" class="btn primary" disabled={busy || !n} onClick={() => void add(pick.templates)}>
        <Icon name="plus" size={16} />{t(n === 0 ? "editor.catalogue_add_none" : n === 1 ? "editor.catalogue_add_one" : "editor.catalogue_add_n", { n })}
      </button>
    </>}>
      {data ? (
        <Catalogue data={data} pick={pick} onPick={setPick} busy={busy}
          packAction={{ label: () => t("editor.catalogue_add_pages"), icon: "plus", run: (p) => void add(p.pages) }} />
      ) : <CatalogueState error={error} retry={retry} />}
    </Modal>
  );
}
