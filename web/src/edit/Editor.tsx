import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { POPOVERS } from "../core/engine";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { Boot, Logo } from "../core/logo";
import { allWidgets, BACKGROUND, SHOW_WHEN, TEXT_SIZE, widgetFor } from "../core/registry";
import { accentOf, actionMeta, api, deck, pageIndex, plugins, say, state, type Deck as DeckConfig, type Field, type Page, type Widget } from "../core/store";
import { isShown, place, tileStyle, useTheme } from "../deck/Deck";
import { AutomationStudio } from "./Automations";
import { Gestures, States } from "./Logic";
import { Extensions, QuickSettings } from "./Extensions";
import { Fields } from "./Fields";
import { Library } from "./Library";
import { actionLabels } from "./catalog";
import { PagesFromCatalogue } from "./Catalogue";
import { missingFields, WidgetSetup } from "./WidgetSetup";
import { Profiles } from "./Profiles";
import { Settings } from "./Settings";
import {
  addPage, carried, copied, copyWidget, currentPage, dialog, duplicatePage, duplicateWidget, findWidget, fits, menu, movePage, moveWidget, mutate, pasteWidget, patchWidget,
  panels, redo, removePage, removeWidget, saveNow, saving, selected, showPanel, spotUnder, steps, undo,
} from "./model";
import { AccessAsks } from "./Access";
import { AccentPicker, Modal, Select, Switch, ThemeField, Toast, Track } from "./ui";
import { ExtensionUpdates } from "./ExtensionUpdates";
import { WhatsNew } from "./WhatsNew";
import { editorColor, loadEditorAccent } from "../core/server";

const HUB = { w: 1024, h: 600 };
const SIZES: [number, number][] = [[1, 4], [2, 2], [4, 2], [2, 4], [4, 4], [8, 4], [2, 6]];
const units = (n: number) => (n / 2).toLocaleString(locale());

type Side = "left" | "right";
const PANEL_WIDTHS = "dashhub.editor.panelWidths";

function readPanelWidths(): Partial<Record<Side, number>> {
  try {
    const saved = JSON.parse(localStorage.getItem(PANEL_WIDTHS) ?? "{}");
    return Object.fromEntries((["left", "right"] as const)
      .filter((side) => typeof saved[side] === "number" && Number.isFinite(saved[side]))
      .map((side) => [side, Math.max(220, Math.min(800, saved[side]))]));
  } catch { return {}; }
}

function PanelResize({ side, onResize }: { side: Side; onResize: (side: Side, width: number) => void }) {
  const drag = useRef<{ x: number; width: number } | null>(null);
  useEffect(() => {
    const stop = () => { drag.current = null; };
    window.addEventListener("resize", stop);
    window.addEventListener("blur", stop);
    return () => { window.removeEventListener("resize", stop); window.removeEventListener("blur", stop); };
  }, []);
  const panel = () => document.querySelector<HTMLElement>(`.ed-${side}`);
  const label = t(side === "left" ? "editor.library" : "editor.selection_settings");
  return <div class={`ed-resize ${side}`} role="separator" aria-label={label} aria-orientation="vertical" tabindex={0}
    onPointerDown={(e) => {
      if (e.button !== 0) return;
      const width = panel()?.getBoundingClientRect().width;
      if (!width) return;
      drag.current = { x: e.clientX, width };
      e.currentTarget.setPointerCapture(e.pointerId);
      e.preventDefault();
    }}
    onPointerMove={(e) => {
      if (drag.current) onResize(side, drag.current.width + (e.clientX - drag.current.x) * (side === "left" ? 1 : -1));
    }}
    onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }} onLostPointerCapture={() => { drag.current = null; }}
    onKeyDown={(e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      e.stopPropagation();
      const delta = (e.key === "ArrowRight" ? 16 : -16) * (side === "left" ? 1 : -1);
      onResize(side, (panel()?.getBoundingClientRect().width ?? 320) + delta);
    }} />;
}

function openDialog(name: "plugins" | "settings" | "automations" | "profiles") {
  dialog.value = null;
  queueMicrotask(() => (dialog.value = name));
}

const EDGES: Record<string, [number, number, number, number]> = {
  n: [0, 1, 0, 0], s: [0, 0, 0, 1], w: [1, 0, 0, 0], e: [0, 0, 1, 0],
  nw: [1, 1, 0, 0], ne: [0, 1, 1, 0], sw: [1, 0, 0, 1], se: [0, 0, 1, 1],
};

type Ghost = { id: string; x: number; y: number; w: number; h: number; ok: boolean };

function Stage({ page }: { page: Page }) {
  const wrap = useRef<HTMLDivElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  const [ghost, setGhost] = useState<Ghost | null>(null);
  const live = useRef<Ghost | null>(null);

  useLayoutEffect(() => {
    const el = wrap.current!;
    const fit = () => setScale(Math.max(0, Math.min(1.25, (el.clientWidth - 56) / HUB.w, (el.clientHeight - 96) / HUB.h)));
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // The grid spot a library item lands on: centred on the pointer, kept inside the page.
  const spotAt = (px: number, py: number, w: number, h: number) => {
    const r = grid.current?.getBoundingClientRect();
    if (!r || px < r.left || px > r.right || py < r.top || py > r.bottom) return null;
    const stepX = (r.width + 8 * scale) / (page.cols * 2), stepY = (r.height + 8 * scale) / (page.rows * 2);
    const x = Math.max(0, Math.min(Math.round((px - r.left) / stepX - w / 2), page.cols * 2 - w));
    const y = Math.max(0, Math.min(Math.round((py - r.top) / stepY - h / 2), page.rows * 2 - h));
    return { x, y, ok: fits(page, { x, y, w, h }) };
  };
  spotUnder.find = spotAt;
  useEffect(() => () => void (spotUnder.find = null), []);
  const c = carried.value;
  const landing = c && spotAt(c.x, c.y, c.w, c.h);

  const begin = (e: PointerEvent, w: Widget, edge?: string) => {
    e.stopPropagation();
    if (e.button === 2) return;
    e.preventDefault();
    selected.value = w.id;
    showPanel("right", true);
    const rect = grid.current!.getBoundingClientRect();
    const stepX = (rect.width + 8 * scale) / (page.cols * 2), stepY = (rect.height + 8 * scale) / (page.rows * 2);
    const from = { x: e.clientX, y: e.clientY };
    const [l, u, r, b] = edge ? EDGES[edge] : [0, 0, 0, 0];
    const onMove = (ev: PointerEvent) => {
      const dx = Math.round((ev.clientX - from.x) / stepX), dy = Math.round((ev.clientY - from.y) / stepY);
      let box = { x: w.x + dx, y: w.y + dy, w: w.w, h: w.h };
      if (edge) {
        const left = l ? Math.min(dx, w.w - 1) : 0, top = u ? Math.min(dy, w.h - 1) : 0;
        box = { x: w.x + left, y: w.y + top, w: Math.max(1, w.w - left + (r ? dx : 0)), h: Math.max(1, w.h - top + (b ? dy : 0)) };
      }
      live.current = { id: w.id, ...box, ok: fits(page, box, w.id) };
      setGhost(live.current);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      const g = live.current;
      live.current = null;
      setGhost(null);
      if (g?.ok && (g.x !== w.x || g.y !== w.y || g.w !== w.w || g.h !== w.h)) patchWidget(w.id, { x: g.x, y: g.y, w: g.w, h: g.h });
      else if (g && !g.ok) say(t("editor.that_spot_is_taken_or_goes"));
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  return (
    <div class="stage" ref={wrap} onPointerDown={(e) => { if (e.button !== 2) selected.value = null; }}>
      <div class="hub-frame deck-tint" style={{ width: `${HUB.w * scale}px`, height: `${HUB.h * scale}px`, "--accent-raw": accentOf(deck.value!.theme) }}>
        <div class="hub" style={{ width: `${HUB.w}px`, height: `${HUB.h}px`, transform: `scale(${scale})`, "--k": scale }}>
          <nav class="rail" aria-label={t("editor.pages")}>
            {deck.value!.pages.map((p, i) => (
              <button type="button" key={p.id} class={`rail-btn${i === pageIndex.value ? " on" : ""}`} aria-label={p.name} title={p.name}
                aria-current={i === pageIndex.value ? "page" : undefined} onClick={() => { pageIndex.value = i; selected.value = null; }}>
                <Icon name={p.icon} size={24} />
              </button>
            ))}
          </nav>
          <div class="page">
            <div class="grid ed-grid" ref={grid} style={{ "--cols": page.cols * 2, "--rows": page.rows * 2 }}
              onContextMenu={(e) => {
                if (!copied.value) return;
                e.preventDefault();
                selected.value = null;
                menu.value = { x: e.clientX, y: e.clientY };
              }}>
              {page.widgets.map((w) => {
                const g = ghost?.id === w.id ? ghost : null;
                const Component = widgetFor(w.type);
                return (
                  <div key={w.id} role="button" tabIndex={0} aria-label={t("editor.name_w_by_h", { name: w.label || w.type, w: units(w.w), h: units(w.h) })}
                    class={`tile ed-tile${selected.value === w.id ? " sel" : ""}${g && !g.ok ? " bad" : ""}${g ? " moving" : ""}${isShown(w) ? "" : " cond-off"}`}
                    style={{ ...place({ ...w, ...(g ?? {}) }), ...tileStyle(w) }}
                    onPointerDown={(e) => begin(e, w)}
                    onContextMenu={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      selected.value = w.id;
                      showPanel("right", true);
                      menu.value = { x: e.clientX, y: e.clientY, id: w.id };
                    }}
                    onFocus={() => { selected.value = w.id; showPanel("right", true); }}>
                    <div class="ed-inner">
                      {Component ? <Component w={w} /> : <div class="missing"><Icon name="alert" size={22} /><span>{t("editor.extension_turned_off")}</span></div>}
                    </div>
                    {Object.keys(EDGES).map((edge) => <span key={edge} class={`ed-edge ed-${edge}`} onPointerDown={(e) => begin(e, w, edge)} />)}
                    {g && <span class="ed-size">{units(g.w)} × {units(g.h)}</span>}
                  </div>
                );
              })}
              {c && landing && (
                <div class={`ed-drop${landing.ok ? "" : " bad"}`} style={place({ ...landing, w: c.w, h: c.h })} aria-hidden="true">
                  <Icon name={c.icon} size={24} />
                </div>
              )}
              {!page.widgets.length && !c && <p class="ed-blank">{t("editor.this_page_is_empty_pick_an")}</p>}
            </div>
          </div>
        </div>
      </div>
      <p class="stage-note">{t("editor.drag_an_item_to_move_it")}</p>
    </div>
  );
}


const APPEARANCE = new Set(["icon", "iconOn", "iconSize", "showLabel", "bg", "bgOn", "size", "align", "direction", "showValue", "compact", "seek", "hours", "design", "textSize"]);
const BEHAVIOUR = new Set(["actions", "holdActions", "holdTime", "doubleActions", "rules", "cycle", "expand"]);
const BUTTON_LOGIC = new Set(["actions", "holdActions", "doubleActions", "rules", "cycle"]);

function Section({ title, children, closed }: { title: string; children: any; closed?: boolean }) {
  return (
    <details class="section" open={!closed}>
      <summary>{title}<Icon name="chevron-down" size={14} /></summary>
      <div class="section-body">{children}</div>
    </details>
  );
}

function Stepper({ label, value, min, max, text, onChange }: { label: string; value: number; min: number; max: number; text?: string; onChange: (v: number) => void }) {
  return (
    <div class="stepper">
      <span class="label">{label}</span>
      <button type="button" class="mini" aria-label={t("editor.decrease_label", { label })} disabled={value <= min} onClick={() => onChange(value - 1)}><Icon name="minus" size={14} /></button>
      <output>{text ?? units(value)}</output>
      <button type="button" class="mini" aria-label={t("editor.increase_label", { label })} disabled={value >= max} onClick={() => onChange(value + 1)}><Icon name="plus" size={14} /></button>
    </div>
  );
}

function WidgetPanel({ page, w }: { page: Page; w: Widget }) {
  const [setup, setSetup] = useState(false);
  const meta = allWidgets().find((m) => m.type === w.type);
  const fields: Field[] = [...(meta?.fields ?? []), ...(w.type === "text" ? [] : [TEXT_SIZE]), BACKGROUND];
  const owner = plugins.value.find((p) => p.id === (w.type.includes(".") ? w.type : w.control || w.actions?.[0]?.do || w.type).split(".")[0]);
  const needsSetup = owner && (!owner.enabled || missingFields(owner, w.type).length > 0);
  const groups: [string, Field[]][] = [
    [t("editor.content"), fields.filter((f) => !APPEARANCE.has(f.key) && !BEHAVIOUR.has(f.key))],
    [t("editor.behavior"), fields.filter((f) => BEHAVIOUR.has(f.key) && !(w.type === "button" && (BUTTON_LOGIC.has(f.key) || f.key === "holdTime")))],
    [t("editor.appearance"), fields.filter((f) => APPEARANCE.has(f.key))],
  ];
  const actionId = w.actions?.[0]?.do;
  const what = w.type === "button" ? actionLabels.value.get(actionId) ?? actionMeta.value.get(actionId)?.label ?? t("editor.button")
    : meta?.label ?? t("editor.extension_turned_off");
  const tryBox = (patch: Partial<Widget>) => {
    const box = { x: w.x, y: w.y, w: w.w, h: w.h, ...patch };
    if (fits(page, box, w.id)) patchWidget(w.id, patch);
    else say(t("editor.not_enough_room_there"));
  };
  return (
    <>
      <header class="insp-head">
        <span class="lib-icon"><Icon name={w.icon || meta?.icon || "alert"} size={20} /></span>
        <span class="lib-text"><span>{w.label || meta?.label || w.type}</span><span class="lib-hint">{what}</span></span>
        <button type="button" class="mini" title={t("editor.duplicate_ctrl_d")} aria-label={t("editor.duplicate")} onClick={() => duplicateWidget(w.id)}><Icon name="copy" size={16} /></button>
        <button type="button" class="mini danger" title={t("editor.delete_del")} aria-label={t("editor.delete")} onClick={() => removeWidget(w.id)}><Icon name="trash" size={16} /></button>
      </header>
      {needsSetup && owner && (
        <Section title={t("editor.widget_setup_required")}>
          <button type="button" class="btn" onClick={() => setSetup(true)}>{t("setup.configure_apps")}</button>
          {setup && <WidgetSetup key={owner.id} plugin={owner} type={w.type} close={() => setSetup(false)} done={() => {}} />}
        </Section>
      )}
      {groups.map(([title, list], i) => w.type === "button" && i === 1 ? (
        <>
          <Section key={title} title={title}>
            <Gestures w={w} onChange={(patch) => patchWidget(w.id, patch)}
              hold={<Fields fields={fields.filter((f) => f.key === "holdTime")} values={w} onChange={(patch) => patchWidget(w.id, patch)} />} />
            {list.length > 0 && <Fields fields={list} values={w} onChange={(patch) => patchWidget(w.id, patch)} />}
          </Section>
          <Section key="states" title={t("hub.states")} closed={!w.rules?.length}>
            <States w={w} onChange={(patch) => patchWidget(w.id, patch)} />
          </Section>
        </>
      ) : list.length > 0 && (
        <Section key={title} title={title}>
          <Fields fields={list} values={w} onChange={(patch) => patchWidget(w.id, patch)} />
        </Section>
      ))}
      {owner?.settings?.some((f) => f.quick) && (
        <Section title={t("editor.name_settings", { name: owner.name })}>
          <QuickSettings p={owner} />
          <span class="hint">{t("editor.these_settings_apply_to_the_whole")}</span>
        </Section>
      )}
      <Section title={t("editor.conditional_display")} closed={!w.showWhen?.path}>
        <Fields fields={[SHOW_WHEN]} values={w} onChange={(patch) => patchWidget(w.id, patch)} />
        <span class="hint">{t("logic.when_its_hidden_on_the_hub")}</span>
      </Section>
      <Section title={t("editor.size_and_position")} closed>
        <span class="chips">
          {SIZES.map(([sw, sh]) => (
            <button type="button" key={`${sw}-${sh}`} class={`chip${w.w === sw && w.h === sh ? " on" : ""}`} onClick={() => tryBox({ w: sw, h: sh })}>
              {units(sw)} × {units(sh)}
            </button>
          ))}
        </span>
        <div class="steppers">
          <Stepper label={t("editor.width")} value={w.w} min={1} max={page.cols * 2 - w.x} onChange={(v) => tryBox({ w: v })} />
          <Stepper label={t("editor.height")} value={w.h} min={1} max={page.rows * 2 - w.y} onChange={(v) => tryBox({ h: v })} />
          <Stepper label={t("editor.column")} value={w.x} min={0} max={page.cols * 2 - w.w} onChange={(v) => tryBox({ x: v })} />
          <Stepper label={t("editor.row")} value={w.y} min={0} max={page.rows * 2 - w.h} onChange={(v) => tryBox({ y: v })} />
        </div>
        <span class="hint">{t("editor.the_unit_is_one_button_0")}</span>
      </Section>
    </>
  );
}

const SHORTCUTS = { duplicate: "Ctrl+D", copy: "Ctrl+C", paste: "Ctrl+V" };

/** The menu of a tile, of a page tab, or of the grid (only Paste): opened by a right click, the Menu key or Shift+F10. */
function TileMenu({ at }: { at: { x: number; y: number; id?: string; page?: number } }) {
  const el = useRef<HTMLDivElement>(null);
  const pages = deck.value!.pages;
  const close = () => (menu.value = null);
  const [confirm, setConfirm] = useState(false);
  useLayoutEffect(() => {
    setConfirm(false);
    const pop = el.current!;
    pop.showPopover();
    const r = pop.getBoundingClientRect();
    pop.style.left = `${Math.max(8, Math.min(at.x, innerWidth - r.width - 8))}px`;
    pop.style.top = `${Math.max(8, Math.min(at.y, innerHeight - r.height - 8))}px`;
    pop.querySelector("button")?.focus();
    window.addEventListener("scroll", close, true);
    window.addEventListener("wheel", close, true);
    window.addEventListener("resize", close);
    return () => {
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("wheel", close, true);
      window.removeEventListener("resize", close);
    };
  }, [at]);
  const item = (icon: string, label: string, run: () => void, keys?: string, off?: boolean) => (
    <button type="button" role="menuitem" class="select-opt" disabled={off} onClick={() => { close(); run(); }}>
      <Icon name={icon} size={16} /><span class="select-text">{label}</span>{keys && <span class="select-hint">{keys}</span>}
    </button>
  );
  const id = at.id;
  const p = at.page;
  return (
    <div ref={el} popover="auto" role="menu" class="select-pop tile-menu" aria-label={t(p === undefined ? "editor.widget_menu" : "editor.page_menu")}
      onToggle={(e) => { if (e.newState === "closed") close(); }}
      onContextMenu={(e) => e.preventDefault()}
      onKeyDown={(e) => {
        const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
        if (!step) return;
        e.preventDefault();
        const all = Array.from(el.current!.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
        all[(all.indexOf(document.activeElement as HTMLButtonElement) + step + all.length) % all.length]?.focus();
      }}>
      {p !== undefined && (
        <>
          {item("chevron-left", t("editor.move_left"), () => movePage(p, -1), undefined, p === 0)}
          {item("chevron-right", t("editor.move_right"), () => movePage(p, 1), undefined, p === pages.length - 1)}
          {item("copy", t("editor.duplicate"), () => duplicatePage(p))}
          <hr />
          <button type="button" role="menuitem" class={`select-opt${confirm ? " danger" : ""}`} disabled={pages.length < 2}
            onClick={() => { if (!confirm) return setConfirm(true); close(); removePage(p); }}>
            <Icon name="trash" size={16} /><span class="select-text">{confirm ? t("editor.confirm_q") : t("editor.delete_page")}</span>
          </button>
        </>
      )}
      {id && item("copy", t("editor.duplicate"), () => duplicateWidget(id), SHORTCUTS.duplicate)}
      {id && item("note", t("access.copy"), () => copyWidget(id), SHORTCUTS.copy)}
      {p === undefined && item("download", t("editor.paste"), pasteWidget, SHORTCUTS.paste, !copied.value)}
      {id && pages.length > 1 && <p class="select-group">{t("editor.move_to_page")}</p>}
      {id && pages.map((p, i) => i !== pageIndex.value && item(p.icon, p.name, () => moveWidget(id, i)))}
      {id && <hr />}
      {id && item("trash", t("editor.delete"), () => removeWidget(id), t("editor.key_del"))}
    </div>
  );
}

function PagePanel({ page }: { page: Page }) {
  const index = pageIndex.value;
  const count = deck.value!.pages.length;
  const [confirm, setConfirm] = useState(false);
  useEffect(() => setConfirm(false), [page.id]);
  const set = (patch: Partial<Page>) => mutate((d) => Object.assign(d.pages[index], patch));
  const resize = (patch: { cols?: number; rows?: number }) => {
    const next = { cols: page.cols, rows: page.rows, ...patch };
    if (page.widgets.some((w) => w.x + w.w > next.cols * 2 || w.y + w.h > next.rows * 2)) return say(t("editor.some_items_wouldnt_fit_move_them"));
    set(next);
  };
  return (
    <>
      <header class="insp-head">
        <span class="lib-icon"><Icon name={page.icon} size={20} /></span>
        <span class="lib-text"><span>{page.name}</span><span class="lib-hint">{page.widgets.length > 1 ? t("editor.page_n_items", { n: page.widgets.length }) : t("editor.page_n_item", { n: page.widgets.length })}</span></span>
      </header>
      <Section title={t("editor.page")}>
        <Fields fields={[{ key: "name", label: t("editor.name"), kind: "text" }, { key: "icon", label: t("editor.icon_in_the_side_rail"), kind: "icon" }]} values={page} onChange={set} />
      </Section>
      <Section title={t("editor.grid")}>
        <div class="steppers">
          <Stepper label={t("editor.columns")} value={page.cols} min={2} max={12} text={String(page.cols)} onChange={(v) => resize({ cols: v })} />
          <Stepper label={t("editor.rows")} value={page.rows} min={2} max={8} text={String(page.rows)} onChange={(v) => resize({ rows: v })} />
        </div>
        <span class="hint">{t("editor.how_many_buttons_fit_across_and")}</span>
      </Section>
      <Section title={t("editor.order_and_delete")}>
        <div class="row wrap">
          <button type="button" class="btn" disabled={index === 0} onClick={() => movePage(index, -1)}><Icon name="chevron-left" size={14} />{t("editor.move_left")}</button>
          <button type="button" class="btn" disabled={index === count - 1} onClick={() => movePage(index, 1)}>{t("editor.move_right")}<Icon name="chevron-right" size={14} /></button>
          <button type="button" class="btn danger" disabled={count < 2} onClick={() => (confirm ? removePage(index) : setConfirm(true))}>
            <Icon name="trash" size={14} />{confirm ? t("editor.confirm") : t("editor.delete_page")}
          </button>
        </div>
      </Section>
      <p class="empty">{t("editor.click_an_item_in_the_preview")}</p>
    </>
  );
}


export function Editor() {
  const [catalogueOpen, setCatalogueOpen] = useState(false);
  const [panelWidths, setPanelWidths] = useState(readPanelWidths);
  const resizePanel = (side: Side, width: number) => {
    const max = Math.min(800, window.innerWidth < 1180 ? Math.max(0, window.innerWidth - 40) : (window.innerWidth - 280) / 2);
    setPanelWidths((previous) => {
      const next = { ...previous, [side]: Math.round(Math.min(max, Math.max(Math.min(220, max), width))) };
      try { localStorage.setItem(PANEL_WIDTHS, JSON.stringify(next)); } catch { /* Storage may be unavailable. */ }
      return next;
    });
  };
  const d = deck.value;
  useTheme(d, editorColor(accentOf(d?.theme)));
  useEffect(loadEditorAccent, []);
  const [install, setInstall] = useState(() => new URLSearchParams(location.search).get("install") ?? undefined);
  useEffect(() => {
    const media = matchMedia("(max-width: 1179px)");
    let desktopPanels = media.matches ? null : { ...panels.peek() };
    const onChange = (event: MediaQueryListEvent) => {
      if (event.matches) {
        desktopPanels = { ...panels.peek() };
        if (panels.peek().left && panels.peek().right) panels.value = { left: true, right: false };
      } else {
        if (!desktopPanels) {
          try {
            const saved = JSON.parse(localStorage.getItem("dashhub.editor.panels") ?? "{}");
            desktopPanels = { left: saved.left !== false, right: saved.right !== false };
          } catch { desktopPanels = { left: true, right: true }; }
        }
        panels.value = desktopPanels;
      }
    };
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);
  useEffect(() => {
    if (location.hash === "#automations") dialog.value = "automations";
    // Without popovers no list can open, so the owner has to hear it before hunting for a setting.
    if (!POPOVERS) say(t("editor.old_engine_toast"), { label: t("editor.settings"), run: () => openDialog("settings") });
    if (!install) return;
    history.replaceState(null, "", location.pathname);
    openDialog("plugins");
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      const key = e.key.toLowerCase();
      // Undo anywhere in the editor, except where the browser undoes the typing itself.
      if ((e.ctrlKey || e.metaKey) && !e.altKey && (key === "z" || key === "y") && !el.closest("input, textarea, select, dialog, [contenteditable]")) {
        e.preventDefault();
        if (key === "y" || e.shiftKey) redo();
        else undo();
        return;
      }
      if (el.closest("input, textarea, select, dialog, [popover]") || dialog.value) return;
      const combo = (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey;
      if (combo && key === "v" && copied.value) {
        e.preventDefault();
        return pasteWidget();
      }
      if (!selected.value) return;
      const page = currentPage();
      const w = page?.widgets.find((x) => x.id === selected.value);
      if (!page || !w) return;
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (step) {
        e.preventDefault();
        const box = { x: w.x + step[0], y: w.y + step[1], w: w.w, h: w.h };
        if (fits(page, box, w.id)) patchWidget(w.id, { x: box.x, y: box.y });
      } else if (e.key === "Delete") removeWidget(w.id);
      else if (e.key === "Escape") selected.value = null;
      else if (combo && key === "d") {
        e.preventDefault();
        duplicateWidget(w.id);
      } else if (combo && key === "c" && !getSelection()?.toString()) {
        e.preventDefault();
        copyWidget(w.id);
      } else if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
        e.preventDefault();
        const r = document.querySelector(".ed-tile.sel")?.getBoundingClientRect();
        if (r) menu.value = { x: r.left + r.width / 2, y: r.top + r.height / 2, id: w.id };
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // The page tabs fade on the side that still has tabs to scroll to, and the current tab stays in sight.
  const tabs = useRef<HTMLElement>(null);
  const fade = () => {
    const el = tabs.current;
    if (!el) return;
    el.classList.toggle("more-left", el.scrollLeft > 1);
    el.classList.toggle("more-right", el.scrollLeft + el.clientWidth < el.scrollWidth - 1);
  };
  useEffect(() => {
    const el = tabs.current;
    if (!el) return;
    el.querySelector(".pagetab.on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
    fade();
    const observer = new ResizeObserver(fade);
    observer.observe(el);
    return () => observer.disconnect();
  }, [pageIndex.value, d?.pages.length, dialog.value === "automations", panels.value]);

  // A tab dragged along the strip follows the pointer, and the others slide aside to show where it lands.
  const grab = (e: PointerEvent, from: number) => {
    const strip = tabs.current;
    if (e.button || !strip) return;
    const all = Array.from(strip.querySelectorAll<HTMLElement>(".pagetab"));
    const boxes = all.map((el) => el.getBoundingClientRect());
    const x0 = e.clientX;
    const scroll0 = strip.scrollLeft;
    const step = boxes[from].width + (parseFloat(getComputedStyle(strip).columnGap) || 0);
    let to = -1;
    const onMove = (ev: PointerEvent) => {
      if (to < 0 && Math.abs(ev.clientX - x0) < 6) return;
      const edge = strip.getBoundingClientRect();
      if (ev.clientX < edge.left + 28) strip.scrollLeft -= 14;
      else if (ev.clientX > edge.right - 28) strip.scrollLeft += 14;
      const dx = ev.clientX - x0 + strip.scrollLeft - scroll0;
      strip.classList.add("sorting");
      all[from].classList.add("dragging");
      to = from;
      all.forEach((el, i) => {
        const middle = boxes[i].left + boxes[i].width / 2;
        const shift = i === from ? dx : i > from && boxes[from].right + dx > middle ? -step : i < from && boxes[from].left + dx < middle ? step : 0;
        if (i !== from && shift) to += shift < 0 ? 1 : -1;
        el.style.transform = shift ? `translateX(${shift}px)` : "";
      });
    };
    const onUp = (ev: Event) => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      window.removeEventListener("keydown", onKey, true);
      strip.classList.remove("sorting");
      all[from].classList.remove("dragging");
      for (const el of all) el.style.transform = "";
      if (to < 0) return;
      // The click that ends a drag must not also select the tab under the pointer.
      const swallow = (c: Event) => c.stopPropagation();
      window.addEventListener("click", swallow, { capture: true, once: true });
      setTimeout(() => window.removeEventListener("click", swallow, true));
      if (ev.type === "pointerup") movePage(from, to - from);
    };
    const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") onUp(ev); };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
    window.addEventListener("keydown", onKey, true);
  };

  document.title = t("editor.dashhub_editor");
  if (!d) return <Boot text={t("editor.loading_your_setup")} />;
  if (dialog.value === "automations") return <AutomationStudio onClose={() => (dialog.value = null)} />;
  const page = currentPage()!;
  const widget = findWidget(d, selected.value);
  const status = { saved: t("editor.saved"), saving: t("editor.saving"), error: t("editor.not_saved") }[saving.value];
  const { left, right } = panels.value;
  const leftLabel = t(left ? "editor.hide_the_library" : "editor.show_the_library");
  const rightLabel = t(right ? "editor.hide_the_settings_panel" : "editor.show_the_settings_panel");

  return (
    <div class={`ed${left ? "" : " no-left"}${right ? "" : " no-right"}`} style={{
      ...(panelWidths.left && { "--left-width": `${panelWidths.left}px` }),
      ...(panelWidths.right && { "--right-width": `${panelWidths.right}px` }),
    }}>
      <header class="ed-top">
        <button type="button" class="btn ed-toggle" aria-pressed={left} aria-label={leftLabel} title={leftLabel} onClick={() => showPanel("left", !left)}>
          <Icon name="panel-left" size={18} />
        </button>
        <span class="brand"><Logo size={24} /><span>DashHub</span></span>
        <nav class="pagetabs" ref={tabs} aria-label={t("editor.pages")} onScroll={fade} onWheel={(e) => { if (!e.deltaX) e.currentTarget.scrollLeft += e.deltaY; }}>
          {d.pages.map((p, i) => (
            <button type="button" key={p.id} aria-current={i === pageIndex.value ? "page" : undefined}
              class={`pagetab${i === pageIndex.value ? " on" : ""}`}
              onPointerDown={(e) => grab(e, i)} onClick={() => { pageIndex.value = i; selected.value = null; }}
              onContextMenu={(e) => {
                e.preventDefault();
                pageIndex.value = i;
                selected.value = null;
                const r = e.currentTarget.getBoundingClientRect();
                menu.value = { x: e.clientX || r.left, y: e.clientY || r.bottom, page: i };
              }}>
              <Icon name={p.icon} size={16} /><span>{p.name}</span>
            </button>
          ))}
        </nav>
        <button type="button" class="pagetab add" aria-label={t("editor.new_page")} title={t("editor.new_page")} onClick={() => addPage()}><Icon name="plus" size={16} /></button>
        <button type="button" class="mini" disabled={!steps.value.undo} aria-label={t("editor.undo")} title={t("editor.undo_ctrl_z")} onClick={undo}><Icon name="undo" size={16} /></button>
        <button type="button" class="mini" disabled={!steps.value.redo} aria-label={t("editor.redo")} title={t("editor.redo_ctrl_y")} onClick={redo}><Icon name="redo" size={16} /></button>
        {saving.value === "error"
          ? <button type="button" class="save error" title={t("editor.retry")} onClick={saveNow}><span class="save-dot" />{status} · {t("editor.retry")}</button>
          : <span class={`save ${saving.value}`}><span class="save-dot" />{status}</span>}
        <button type="button" class="btn" aria-label={t("editor.catalogue_open")} title={t("editor.catalogue_open")} onClick={() => setCatalogueOpen(true)}><Icon name="sparkle" size={16} /></button>
        {catalogueOpen && <PagesFromCatalogue onClose={() => setCatalogueOpen(false)} />}
        <button type="button" class="btn" title={t("profiles.profiles")} onClick={() => openDialog("profiles")}><Icon name="layers" size={16} /><span>{t("profiles.profiles")}</span></button>
        <button type="button" class="btn" title={t("automate.studio_title")} onClick={() => openDialog("automations")}><Icon name="bolt" size={16} /><span>{t("automate.studio_title")}</span></button>
        <button type="button" class="btn" title={t("editor.extensions")} onClick={() => openDialog("plugins")}><Icon name="puzzle" size={16} /><span>{t("editor.extensions")}</span></button>
        <button type="button" class="btn" title={t("editor.settings")} onClick={() => openDialog("settings")}><Icon name="settings" size={16} /><span>{t("editor.settings")}</span></button>
        <button type="button" class="btn" disabled={saving.value === "saving"} onClick={() => { location.href = "/"; }}
          aria-label={t("setup.open_dashboard")} title={t("setup.open_dashboard")}>
          <Icon name="monitor" size={16} />
        </button>
        <button type="button" class="btn ed-toggle" aria-pressed={right} aria-label={rightLabel} title={rightLabel} onClick={() => showPanel("right", !right)}>
          <Icon name="panel-right" size={18} />
        </button>
      </header>

      <Library />
      {left && <PanelResize side="left" onResize={resizePanel} />}
      <Stage page={page} />

      <aside class="ed-right" aria-label={t("editor.selection_settings")}>
        {widget ? <WidgetPanel key={widget.id} page={page} w={widget} /> : <PagePanel page={page} />}
      </aside>
      {right && <PanelResize side="right" onResize={resizePanel} />}

      {dialog.value === "plugins" && (
        <Extensions install={install} onClose={() => { dialog.value = null; setInstall(undefined); }} />
      )}
      {dialog.value === "profiles" && <Profiles onClose={() => (dialog.value = null)} />}
      {dialog.value === "settings" && <Settings onClose={() => (dialog.value = null)} />}
      {!dialog.value && !install && <ExtensionUpdates />}
      {!dialog.value && !install && <WhatsNew />}
      {!dialog.value && <AccessAsks />}
      {menu.value && <TileMenu at={menu.value} />}
      <Toast />
    </div>
  );
}
