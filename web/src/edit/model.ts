import { signal } from "@preact/signals";
import { t } from "../core/i18n";
import { allWidgets } from "../core/registry";
import { api, deck, pageIndex, say, type Deck, type Page, type Widget } from "../core/store";
import { moving, without } from "./drag";

export const selected = signal<string | null>(null);
export const dialog = signal<"plugins" | "settings" | "automations" | "profiles" | null>(null);
export const saving = signal<"saved" | "saving" | "error">("saved");

export const uid = () => Math.random().toString(16).slice(2, 10);

// Below this width the side panels float over the page instead of taking room beside it, so only one is open at a time.
const narrow = () => matchMedia("(max-width: 1179px)").matches;
const PANELS = "dashhub.editor.panels";
function savedPanels() {
  try {
    return JSON.parse(localStorage.getItem(PANELS) ?? "{}");
  } catch {
    return {};
  }
}
const kept = savedPanels();
export const panels = signal({ left: !narrow() && kept.left !== false, right: !narrow() && kept.right !== false });
export function showPanel(side: "left" | "right", open: boolean) {
  const other = side === "left" ? "right" : "left";
  panels.value = { ...panels.peek(), [side]: open, ...(open && narrow() ? { [other]: false } : {}) };
  if (!narrow()) localStorage.setItem(PANELS, JSON.stringify(panels.value));
}

export type Spot = { x: number; y: number };
export type Carried = { label: string; icon: string; w: number; h: number; add: (at?: Spot) => void; x: number; y: number };
// A library item being dragged to the page, and how the page turns a pointer position into a grid spot.
export const carried = signal<Carried | null>(null);
export const spotUnder: { find: ((x: number, y: number, w: number, h: number) => (Spot & { ok: boolean }) | null) | null } = { find: null };

let timer = 0;
function scheduleSave(wait = 350) {
  saving.value = "saving";
  clearTimeout(timer);
  timer = window.setTimeout(async () => {
    try {
      await api("PUT", "/api/admin/deck", deck.value);
      saving.value = "saved";
    } catch (e) {
      saving.value = "error";
      say(t("editor.couldnt_save_error", { error: (e as Error).message }));
    }
  }, wait);
}
export const saveNow = () => scheduleSave(0);

// Undo: the decks before each change. Changes that follow one another closely (typing, a slider) count as one step.
const STEPS = 50, SAME_STEP = 500;
const past: Deck[] = [], future: Deck[] = [];
let known: Deck | null = null, stamp = 0;
export const steps = signal({ undo: 0, redo: 0 });
const count = () => (steps.value = { undo: past.length, redo: future.length });

export function mutate(change: (draft: Deck) => void, apart = false) {
  if (!deck.value) return;
  // The deck was replaced from outside (an import, a restore): the older steps no longer lead to it.
  if (deck.value !== known) past.length = 0;
  const now = Date.now();
  if (apart || !past.length || deck.value !== known || now - stamp > SAME_STEP) past.push(deck.value);
  if (past.length > STEPS) past.shift();
  stamp = apart ? 0 : now;
  future.length = 0;
  const draft = structuredClone(deck.value);
  change(draft);
  if (moving.item) Object.assign(draft, without(draft, moving.item));
  known = deck.value = draft;
  count();
  scheduleSave();
}

function step(from: Deck[], to: Deck[]) {
  if (deck.value !== known) past.length = future.length = 0;
  if (!deck.value || !from.length) return count(), false;
  to.push(deck.value);
  known = deck.value = from.pop()!;
  stamp = 0;
  if (!findWidget(known, selected.value)) selected.value = null;
  pageIndex.value = Math.min(pageIndex.value, known.pages.length - 1);
  count();
  scheduleSave();
  return true;
}
export const undo = () => step(past, future);
export const redo = () => step(future, past);

export const currentPage = () => deck.value?.pages[Math.min(pageIndex.value, (deck.value?.pages.length ?? 1) - 1)];

export function findWidget(d: Deck, id: string | null): Widget | undefined {
  for (const p of d.pages) for (const w of p.widgets) if (w.id === id) return w;
}

export function patchWidget(id: string, patch: Record<string, unknown>) {
  mutate((d) => {
    const w = findWidget(d, id);
    if (w) Object.assign(w, patch);
  });
}

export function overlaps(page: Page, box: { x: number; y: number; w: number; h: number }, ignore?: string) {
  return page.widgets.some(
    (o) => o.id !== ignore && box.x < o.x + o.w && o.x < box.x + box.w && box.y < o.y + o.h && o.y < box.y + box.h,
  );
}

export function fits(page: Page, box: { x: number; y: number; w: number; h: number }, ignore?: string) {
  return box.x >= 0 && box.y >= 0 && box.w >= 1 && box.h >= 1 && box.x + box.w <= page.cols * 2 && box.y + box.h <= page.rows * 2 && !overlaps(page, box, ignore);
}

function freeSpot(page: Page, w: number, h: number) {
  for (let y = 0; y + h <= page.rows * 2; y++) for (let x = 0; x + w <= page.cols * 2; x++) if (!overlaps(page, { x, y, w, h })) return { x, y };
  return null;
}

function drop(base: Record<string, any> & { type: string; w: number; h: number }, at?: Spot) {
  const page = currentPage();
  if (!page) return;
  if (at) {
    if (!fits(page, { ...at, w: base.w, h: base.h })) return say(t("editor.that_spot_is_taken_or_goes"));
    const widget = { ...structuredClone(base), id: uid(), ...at } as Widget;
    mutate((d) => d.pages[pageIndex.value].widgets.push(widget));
    selected.value = widget.id;
    return;
  }
  const size = [[base.w, base.h], [2, 2], [1, 1]].find(([w, h]) => freeSpot(page, w, h));
  if (!size) return say(t("editor.this_page_is_full_free_up"), { label: t("editor.add_to_a_new_page"), run: () => { addPage(); drop(base); } });
  const widget = { ...structuredClone(base), id: uid(), ...freeSpot(page, size[0], size[1])!, w: size[0], h: size[1] } as Widget;
  mutate((d) => d.pages[pageIndex.value].widgets.push(widget));
  selected.value = widget.id;
}

export function newWidget(type: string) {
  const meta = allWidgets().find((m) => m.type === type);
  if (!meta) return null;
  const defaults = Object.fromEntries(meta.fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
  const extra = type === "button" ? { label: t("editor.button"), icon: "star", actions: [] } : type === "slider" ? { label: t("editor.volume"), icon: "volume" } : {};
  return { type, w: meta.w, h: meta.h, ...defaults, ...extra };
}

export function addPreset(widget: Record<string, any>, at?: Spot) {
  drop(widget as { type: string; w: number; h: number }, at);
}

export function removeWidget(id: string) {
  mutate((d) => d.pages.forEach((p) => (p.widgets = p.widgets.filter((w) => w.id !== id))), true);
  selected.value = null;
  say(t("editor.widget_deleted"), { label: t("editor.undo"), run: () => { if (undo()) selected.value = id; } });
}

export function duplicateWidget(id: string) {
  const page = currentPage();
  const source = page?.widgets.find((w) => w.id === id);
  if (!page || !source) return;
  const spot = freeSpot(page, source.w, source.h);
  if (!spot) return say(t("editor.not_enough_room_for_a_copy"));
  const copy = { ...structuredClone(source), id: uid(), ...spot };
  mutate((d) => d.pages[pageIndex.value].widgets.push(copy));
  selected.value = copy.id;
}

// The widget last copied, and the menu opened on a tile or on the page (no id).
export const copied = signal<Widget | null>(null);
export const menu = signal<{ x: number; y: number; id?: string; page?: number } | null>(null);

export function copyWidget(id: string) {
  const source = deck.value && findWidget(deck.value, id);
  if (!source) return;
  copied.value = structuredClone(source);
  say(t("editor.widget_copied"));
}

export function pasteWidget() {
  if (copied.value) drop(copied.value);
}

export function moveWidget(id: string, to: number) {
  const target = deck.value?.pages[to];
  const source = deck.value && findWidget(deck.value, id);
  if (!target || !source || target.widgets.includes(source)) return;
  const spot = freeSpot(target, source.w, source.h);
  if (!spot) return say(t("editor.that_page_is_full"));
  mutate((d) => {
    d.pages.forEach((p) => (p.widgets = p.widgets.filter((w) => w.id !== id)));
    d.pages[to].widgets.push({ ...structuredClone(source), ...spot });
  }, true);
  selected.value = null;
  say(t("editor.moved_to_page", { page: target.name }), { label: t("editor.undo"), run: undo });
}

export function addPage(template?: Page) {
  mutate((d) => d.pages.push(template
    ? { ...template, id: uid(), widgets: template.widgets.map((w) => ({ ...w, id: uid() })) }
    : { id: uid(), name: t("editor.page_n", { n: d.pages.length + 1 }), icon: "grid", cols: 8, rows: 5, widgets: [] }));
  pageIndex.value = (deck.value?.pages.length ?? 1) - 1;
  selected.value = null;
}

export function duplicatePage(index: number) {
  const source = deck.value?.pages[index];
  if (!source) return;
  const copy = structuredClone(source);
  mutate((d) => d.pages.splice(index + 1, 0, { ...copy, id: uid(), widgets: copy.widgets.map((w) => ({ ...w, id: uid() })) }));
  pageIndex.value = index + 1;
  selected.value = null;
}

export function removePage(index: number) {
  if ((deck.value?.pages.length ?? 0) < 2) return say(t("editor.you_need_to_keep_at_least"));
  mutate((d) => d.pages.splice(index, 1));
  pageIndex.value = Math.max(0, index - 1);
  selected.value = null;
}

export function movePage(index: number, by: number) {
  const target = index + by;
  if (!by || target < 0 || target >= (deck.value?.pages.length ?? 0)) return;
  mutate((d) => d.pages.splice(target, 0, d.pages.splice(index, 1)[0]), true);
  pageIndex.value = target;
}
