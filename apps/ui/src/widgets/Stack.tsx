import { signal } from "@preact/signals";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { registerWidget, type WidgetProps } from "../core/registry";
import { deck, editing, type Widget } from "../core/store";
import { Empty } from "./core";
import { useShown } from "./useShown";
import { isShown, Tile } from "../hub/PageGrid";

/** The child the editor is working on, shown in its stack on the stage. */
export const editedChild = signal<string | null>(null);

export const childrenOf = (w: Widget): Widget[] => (Array.isArray(w.children) ? w.children : []);

function Stack({ w }: WidgetProps) {
	const root = useRef<HTMLDivElement>(null);
	const slot = useRef<HTMLDivElement>(null);
	const visible = useShown(root);
	const mode = w.mode ?? "swipe";
	const kids = childrenOf(w).map((c) => ({ ...c, x: w.x, y: w.y, w: w.w, h: w.h, ...(editing.value && { showWhen: undefined }) }));
	const shown = editing.value ? kids : kids.filter(isShown);
	const [current, setCurrent] = useState<{ id: string; from: number } | null>(null);
	const edited = kids.find((c) => c.id === editedChild.value)?.id;
	const wanted = editing.value ? (edited ?? (mode === "first" ? childrenOf(w).find(isShown)?.id : null)) : mode === "first" ? null : current?.id;
	const at = Math.max(
		0,
		shown.findIndex((c) => c.id === wanted)
	);
	const child = shown[at];
	const turns = mode !== "first" && shown.length > 1 && !editing.value;
	const go = (by: number) => turns && setCurrent({ id: shown[(at + by + shown.length) % shown.length].id, from: by });
	useEffect(() => {
		if (mode !== "rotate" || !turns || !visible) return;
		const id = window.setTimeout(() => go(1), Math.max(2, Number(w.every) || 8) * 1000);
		return () => clearTimeout(id);
	}, [mode, turns, visible, child?.id, shown.length, w.every]);
	const drag = useRef<{ x: number; y: number; on: boolean } | null>(null);
	const slide = (dx: number) => {
		if (!slot.current) return;
		slot.current.style.transition = dx ? "none" : "";
		slot.current.style.transform = dx ? `translateX(${dx}px)` : "";
	};
	const page = deck.value?.pages.find((p) => p.widgets.some((x) => x.id === w.id));
	if (!child) return editing.value ? <Empty icon="layers" title={t("hub.stack_empty")} hint={t("hub.stack_empty_hint")} /> : null;
	return (
		<div
			ref={root}
			class="stack-box"
			data-noswipe={turns ? "x" : undefined}
			tabIndex={turns ? 0 : -1}
			role={turns ? "group" : undefined}
			aria-roledescription={turns ? t("hub.stack") : undefined}
			aria-label={turns ? t("hub.stack_widget_n", { n: at + 1, total: shown.length }) : undefined}
			onKeyDown={(e) => {
				const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
				if (by && e.target === e.currentTarget) {
					e.preventDefault();
					go(by);
				}
			}}
			onPointerDown={(e) => {
				if (turns) drag.current = { x: e.clientX, y: e.clientY, on: false };
			}}
			onPointerMove={(e) => {
				const d = drag.current;
				if (!d) return;
				const dx = e.clientX - d.x;
				if (!d.on && Math.abs(dx) > 12 && Math.abs(dx) > Math.abs(e.clientY - d.y)) {
					d.on = true;
					// Once the stack owns the drag, the widget under the finger no longer counts it as a tap.
					e.currentTarget.setPointerCapture(e.pointerId);
				}
				if (d.on) slide(dx);
			}}
			onPointerUp={(e) => {
				const d = drag.current;
				drag.current = null;
				if (!d?.on) return;
				const dx = e.clientX - d.x;
				slide(0);
				if (Math.abs(dx) > Math.min(e.currentTarget.clientWidth * 0.2, 80)) go(dx < 0 ? 1 : -1);
			}}
			onPointerCancel={() => {
				drag.current = null;
				slide(0);
			}}>
			<div ref={slot} key={child.id} class="stack-slot" style={{ "--from": current?.id === child.id ? current.from : 0 }}>
				<Tile w={child} machine={page?.machine} />
			</div>
			{mode !== "first" && shown.length > 1 && (
				<span class="gl-dots stack-dots" aria-hidden="true">
					{shown.map((c, i) => (
						<i key={c.id} class={i === at ? "on" : ""} />
					))}
				</span>
			)}
		</div>
	);
}

registerWidget("stack", Stack);
