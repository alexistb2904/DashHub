export type Issue = { widget: string; size: string; kind: string; detail: string };

const MIN_FONT = 11;
const MIN_TARGET = 36;
const INTERACTIVE = "button, a[href], input, select, textarea, [role=button], [role=slider], [role=switch]";

const seen = (el: Element) => {
	const r = el.getBoundingClientRect();
	if (!r.width || !r.height) return false;
	const s = getComputedStyle(el);
	return s.visibility !== "hidden" && s.display !== "none" && Number(s.opacity) > 0.05;
};

const name = (el: Element) => {
	const cls = typeof el.className === "string" ? el.className.trim().split(/\s+/).slice(0, 2).join(".") : "";
	const text = (el.textContent ?? "").trim().slice(0, 32);
	return `${el.tagName.toLowerCase()}${cls ? "." + cls : ""}${text ? ` "${text}"` : ""}`;
};

const ownText = (el: Element) => Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent!.trim());

const scrolls = (el: Element, stop: Element) => {
	for (let at = el.parentElement; at && at !== stop; at = at.parentElement) if (/auto|scroll/.test(getComputedStyle(at).overflow)) return true;
	return false;
};

const cut = (s: CSSStyleDeclaration) => /hidden|clip/.test(s.overflowX + s.overflowY);

export function check(root: ParentNode = document): Issue[] {
	const out: Issue[] = [];
	for (const frame of Array.from(root.querySelectorAll<HTMLElement>(".dbg-frame"))) {
		const tiles = Array.from(frame.querySelectorAll<HTMLElement>(":scope .page > .grid > .tile"));
		const boxes = tiles.map((t) => t.getBoundingClientRect());
		tiles.forEach((tile, i) => {
			const widget = tile.dataset.type ?? "?",
				size = `${frame.dataset.variant ?? ""} ${(tile.dataset.id ?? "").split("~")[1] ?? ""}`.trim();
			const add = (kind: string, detail: string) => out.push({ widget, size, kind, detail });
			const r = boxes[i];
			for (let j = i + 1; j < tiles.length; j++) {
				const o = boxes[j];
				if (Math.min(r.right, o.right) - Math.max(r.left, o.left) > 2 && Math.min(r.bottom, o.bottom) - Math.max(r.top, o.top) > 2)
					add("overlap", `with ${tiles[j].dataset.type}`);
			}
			if (tile.scrollHeight > tile.clientHeight + 2 || tile.scrollWidth > tile.clientWidth + 2)
				add("tile-overflow", `${tile.scrollWidth}x${tile.scrollHeight} in ${tile.clientWidth}x${tile.clientHeight}`);
			let painted = false;
			for (const el of Array.from(tile.querySelectorAll<HTMLElement>("*"))) {
				if (el.closest(".tile") !== tile && !el.closest(".stack-box")) continue;
				if (!seen(el)) continue;
				if (/^(img|svg|canvas|video|iframe)$/i.test(el.tagName) || ownText(el)) painted = true;
				const s = getComputedStyle(el),
					b = el.getBoundingClientRect();
				const wide = el.scrollWidth > el.clientWidth + 1,
					over = wide || el.scrollHeight > el.clientHeight + Math.max(2, parseFloat(s.fontSize) / 4);
				if (el.hasAttribute("data-fit") && over)
					add("clipped-number", `${el.scrollWidth}x${el.scrollHeight} in ${el.clientWidth}x${el.clientHeight} at ${s.fontSize} ${name(el)}`);
				else if (s.textOverflow === "ellipsis" && wide) add("truncated", name(el));
				if (ownText(el)) {
					const px = parseFloat(s.fontSize);
					if (px < MIN_FONT) add("tiny-text", `${px.toFixed(1)}px ${name(el)}`);
					if (!scrolls(el, tile) && (b.right > r.right + 2 || b.left < r.left - 2 || b.bottom > r.bottom + 2 || b.top < r.top - 2)) add("text-outside-tile", name(el));
					if (!el.hasAttribute("data-fit") && s.textOverflow !== "ellipsis" && cut(s) && over) add(s.webkitLineClamp !== "none" ? "truncated" : "clipped-text", name(el));
				}
				if (el.matches(INTERACTIVE) && !el.closest("[inert]") && (b.width < MIN_TARGET || b.height < MIN_TARGET))
					add("small-target", `${Math.round(b.width)}x${Math.round(b.height)} ${name(el)}`);
			}
			if (!painted && !tile.closest("[data-expect-empty]")) add("blank", "nothing drawn");
		});
	}
	return out;
}

export function summary(issues: Issue[]) {
	const by: Record<string, Record<string, { sizes: string[]; n: number; example: string }>> = {};
	for (const i of issues) {
		const k = ((by[i.widget] ??= {})[i.kind] ??= { sizes: [], n: 0, example: i.detail });
		k.n++;
		if (!k.sizes.includes(i.size)) k.sizes.push(i.size);
	}
	return by;
}
