import { useEffect, useMemo, useRef } from "preact/hooks";
import { useTheme } from "../core/appearance";
import { KeyboardLayer } from "../core/keyboard";
import { NumpadLayer } from "../core/numpad";
import { testAll } from "../core/logic";
import { api, askKeyboard, deck, desktopFront, desktopOptions, desktopPage, state, toast, viewport, type Widget } from "../core/store";
import { fitted } from "../core/layout/desktop";
import { SheetLayer, ToastLayer } from "./Deck";
import { isShown, Tile } from "./PageGrid";

type Rect = [number, number, number, number];
const LAYERS = ".desk-layers :is(.sheet.show, .kb, .toast.show), .desk dialog[open]";
// A tile that hides fades out first.
const SHRINK_MS = 350;

let told = "";
let shrink = 0;
const letsThrough = (w: Widget): boolean => {
	const rule = w.clickWhen;
	return !!w.through || (!!(rule?.path || rule?.conds?.length) && !testAll(state.value, [rule]));
};

function tell(rects: Rect[], through: Rect[]) {
	const ratio = devicePixelRatio;
	const post = (list: Rect[]) => {
		const body = JSON.stringify({ page: desktopPage, front: desktopFront, rects: list, through, ratio });
		if (body === told) return;
		told = body;
		// The next change says it again.
		void api("POST", "/api/desktop/shape", JSON.parse(body)).catch(() => void (told = ""));
	};
	clearTimeout(shrink);
	const now = new Set(rects.map(String));
	const going = shown.filter((r) => !now.has(String(r)));
	post([...rects, ...going]);
	if (going.length)
		shrink = window.setTimeout(() => {
			shown = rects;
			post(rects);
		}, SHRINK_MS);
	else shown = rects;
}
let shown: Rect[] = [];

export function DesktopPage() {
	const d = deck.value;
	const [w, h] = viewport.value;
	const saved = d?.desktop?.pages.find((p) => p.id === desktopPage);
	const moved = desktopOptions.value?.moved;
	const page = useMemo(() => {
		if (!saved) return;
		const widgets = saved.widgets.flatMap((x) => {
			const { shown, ...now } = moved?.[x.id] ?? {};
			// An action goes before the conditions of the widget.
			return shown === false ? [] : [{ ...x, ...now, ...(shown && { showWhen: undefined }), ...(now.through !== undefined && { clickWhen: undefined }) }];
		});
		return fitted({ ...saved, widgets }, w, h);
	}, [saved, moved, w, h]);
	const widgets = page?.widgets.filter((x) => !!x.front === desktopFront) ?? [];
	const layers = useRef<HTMLDivElement>(null);
	const options = desktopOptions.value;
	useTheme(d, undefined, options?.accent);

	const place = (x: Widget): Rect => [x.x, x.y, x.w, x.h];
	const tiles = widgets.filter(isShown).map(place);
	const passing = desktopFront ? widgets.filter(letsThrough) : [];
	const through = passing.map(place);
	// Only these parts of the window exist for the mouse: everywhere else is the real desktop.
	const measure = () => {
		const open = [...document.querySelectorAll<HTMLElement>(LAYERS)];
		tell([...tiles, ...open.map((el): Rect => [el.offsetLeft, el.offsetTop, el.offsetWidth, el.offsetHeight])], through);
	};
	const latest = useRef(measure);
	latest.current = measure;
	useEffect(() => {
		if (d) measure();
	}, [d && String(tiles), String(through), toast.value, devicePixelRatio]);
	useEffect(() => {
		let typing = false;
		const watch = new MutationObserver(() => {
			latest.current();
			const asks = !!layers.current?.querySelector(".kb");
			if (asks && !typing) askKeyboard();
			typing = asks;
		});
		watch.observe(layers.current!, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
		// A widget opens its own dialog, in the middle of the window.
		let dialogs = 0;
		const opened = new MutationObserver(() => {
			const now = document.querySelectorAll(".desk dialog[open]").length;
			if (now !== dialogs) latest.current();
			dialogs = now;
		});
		opened.observe(layers.current!.parentElement!, { childList: true, subtree: true, attributes: true, attributeFilter: ["open"] });
		const onFocus = (e: FocusEvent) => (e.target as Element).matches?.("input:not([type=range], [type=checkbox], [type=button]), textarea, [contenteditable]") && askKeyboard();
		addEventListener("focusin", onFocus);
		return () => {
			watch.disconnect();
			opened.disconnect();
			removeEventListener("focusin", onFocus);
		};
	}, []);

	return (
		<div class={`desk${options?.motion === false ? " still" : ""}`}>
			{widgets.map((x) => (
				<Tile
					key={x.id}
					w={x}
					machine={page!.machine}
					at={{ left: `${x.x}px`, top: `${x.y}px`, width: `${x.w}px`, height: `${x.h}px`, ...(passing.includes(x) && { pointerEvents: "none" }) }}
				/>
			))}
			<div class="desk-layers" ref={layers}>
				<SheetLayer />
				<KeyboardLayer />
				<NumpadLayer />
				<ToastLayer />
			</div>
		</div>
	);
}
