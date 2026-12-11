import type { Action } from "../core/store";
import type { Cond } from "./Logic";

// What is being dragged: an action or condition already in the flow, or a palette item.
export type Carry =
  | { kind: "action"; item: Action }
  | { kind: "cond"; item: Cond }
  | { kind: "new"; id: string }
  | { kind: "trigger"; id: string };

// A drop zone: a list (items picks its rows, the drop gets the index) or a single button.
export type Zone = { accepts: (c: Carry) => boolean; drop: (c: Carry, at: number) => void; items?: string };

const zones = new WeakMap<Element, Zone>();
export const zone = (z: Zone) => (el: Element | null) => { if (el) zones.set(el, z); };

// Bumped on every drop, so lists key their rows afresh and no card keeps a moved neighbor's state.
export const drops = { n: 0 };

// The dragged item's old place. mutate() removes it once the drop has put a copy in the new one.
export const moving: { item: object | null } = { item: null };

export function without<T>(v: T, gone: object): T {
  if (!v || typeof v !== "object") return v;
  if (Array.isArray(v)) {
    const next = v.filter((x) => x !== gone).map((x) => without(x, gone));
    return (next.length !== v.length || next.some((x, i) => x !== v[i]) ? next : v) as T;
  }
  let out = v as Record<string, unknown>;
  for (const k in v) {
    const x = without((v as Record<string, unknown>)[k], gone);
    if (x === (v as Record<string, unknown>)[k]) continue;
    if (out === v) out = { ...out };
    out[k] = x;
  }
  return out as T;
}

const MARKS = ["drop-before", "drop-end", "drop-on"];

function scroller(el: Element | null): HTMLElement | null {
  for (; el instanceof HTMLElement; el = el.parentElement) {
    if (/(auto|scroll)/.test(getComputedStyle(el).overflowY) && el.scrollHeight > el.clientHeight) return el;
  }
  return null;
}

// Like the page tabs: past a few pixels a phantom of the row follows the pointer, the drop point lights up, Escape cancels.
export function grab(e: PointerEvent, carry: Carry, source: HTMLElement, look: HTMLElement = source) {
  if (e.button) return;
  const x0 = e.clientX, y0 = e.clientY;
  let ghost: HTMLElement | null = null;
  let target: { z: Zone; at: number } | null = null;
  let marked: Element | null = null;
  const unmark = () => { marked?.classList.remove(...MARKS); marked = null; };
  const find = (x: number, y: number) => {
    for (let el = document.elementFromPoint(x, y); el; el = el.parentElement) {
      const z = zones.get(el);
      if (!z || !z.accepts(carry) || (carry.kind !== "new" && carry.kind !== "trigger" && source.contains(el))) continue;
      if (!z.items) return { z, at: 0, mark: el, cls: "drop-on" };
      const rows = Array.from(el.querySelectorAll(z.items));
      const at = rows.findIndex((r) => { const b = r.getBoundingClientRect(); return y < b.top + Math.min(b.height, 44) / 2; });
      return at < 0 ? { z, at: rows.length, mark: el, cls: "drop-end" } : { z, at, mark: rows[at], cls: "drop-before" };
    }
    return null;
  };
  const onMove = (ev: PointerEvent) => {
    if (!ghost) {
      if (Math.hypot(ev.clientX - x0, ev.clientY - y0) < 6) return;
      const box = look.getBoundingClientRect();
      ghost = look.cloneNode(true) as HTMLElement;
      ghost.classList.add("drag-phantom");
      Object.assign(ghost.style, { left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px` });
      document.body.append(ghost);
      source.classList.add("dragging");
      document.documentElement.classList.add("drag-on");
    }
    ghost.style.transform = `translate(${ev.clientX - x0}px, ${ev.clientY - y0}px)`;
    const pane = scroller(document.elementFromPoint(ev.clientX, ev.clientY));
    if (pane) {
      const edge = pane.getBoundingClientRect();
      if (ev.clientY < edge.top + 40) pane.scrollTop -= 14;
      else if (ev.clientY > edge.bottom - 40) pane.scrollTop += 14;
    }
    unmark();
    const hit = find(ev.clientX, ev.clientY);
    target = hit && { z: hit.z, at: hit.at };
    if (hit) { hit.mark.classList.add(hit.cls); marked = hit.mark; }
  };
  const onUp = (ev: Event) => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    window.removeEventListener("keydown", onKey, true);
    unmark();
    if (!ghost) return;
    ghost.remove();
    source.classList.remove("dragging");
    document.documentElement.classList.remove("drag-on");
    // The click that ends a drag must not also open or pick what is under the pointer.
    const swallow = (c: Event) => c.stopPropagation();
    window.addEventListener("click", swallow, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", swallow, true));
    if (ev.type !== "pointerup" || !target) return;
    drops.n++;
    if (carry.kind === "action" || carry.kind === "cond") moving.item = carry.item;
    try {
      target.z.drop(carry.kind === "action" || carry.kind === "cond" ? { ...carry, item: { ...carry.item } } as Carry : carry, target.at);
    } finally {
      moving.item = null;
    }
  };
  const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") { if (ghost) ev.stopPropagation(); onUp(ev); } };
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  window.addEventListener("pointercancel", onUp);
  window.addEventListener("keydown", onKey, true);
}
