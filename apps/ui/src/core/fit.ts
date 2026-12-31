const SELECTOR = "[data-fit]";
const OFF = "[data-nofit]";
const SMALLEST = 0.45;
const ROUNDS = 3;

type Memo = { box: string; text: string; shown: boolean; stale: boolean };
const memo = new WeakMap<HTMLElement, Memo>();
const dirty = new Set<HTMLElement>();
let frame = 0;

// A glyph's ascent and descent pass a tight line-height, so a height overflow counts only past a quarter of the font size, as a wrapped extra line does.
const over = (el: HTMLElement, px: number) => el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + px / 4;

// Nothing is measured one element at a time: every write happens in one pass and every read in the next, so a batch costs a few layouts whatever its size.
function flush() {
	frame = 0;
	if (document.hidden) return;
	const batch: HTMLElement[] = [];
	for (const el of dirty) {
		const m = memo.get(el);
		if (!el.isConnected) forget(el);
		else if (m?.shown) batch.push(el);
	}
	dirty.clear();
	measure(batch);
}

/** Fits the texts of a page that is laid out but not on screen yet, so that nothing moves when it comes. */
export const fitAhead = (page: HTMLElement) => measure(fitted(page).filter((el) => memo.get(el)!.stale));

const fitted = (page: HTMLElement) => Array.from(page.querySelectorAll<HTMLElement>(SELECTOR)).filter((el) => memo.has(el));

/** The texts of a hidden page are not followed one by one: the browser would look for each of them at every frame. */
export function followFits(page: HTMLElement, on: boolean) {
	for (const el of fitted(page)) {
		if (on) sights.observe(el);
		else {
			sights.unobserve(el);
			memo.get(el)!.shown = false;
		}
	}
}

function measure(batch: HTMLElement[]) {
	if (!batch.length) return;
	for (const el of batch) el.style.fontSize = "";
	let jobs: { el: HTMLElement; floor: number; size: number }[] = [];
	for (const el of batch) {
		const m = memo.get(el)!;
		m.stale = false;
		m.text = el.textContent ?? "";
		if (!(el.clientWidth || el.clientHeight) || (el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1)) continue;
		const base = parseFloat(getComputedStyle(el).fontSize);
		if (!base || !over(el, base)) continue;
		const wide = el.scrollWidth > el.clientWidth + 1 ? el.clientWidth / el.scrollWidth : 1;
		const tall = el.scrollHeight > el.clientHeight + base / 4 ? Math.sqrt(el.clientHeight / el.scrollHeight) : 1;
		const floor = base * (Number(el.dataset.fit) || SMALLEST);
		jobs.push({ el, floor, size: Math.max(floor, base * Math.min(wide, tall) * 0.98) });
	}
	for (let round = 0; jobs.length && round <= ROUNDS; round++) {
		for (const j of jobs) j.el.style.fontSize = `${Math.floor(j.size * 10) / 10}px`;
		if (round === ROUNDS) break;
		jobs = jobs.filter((j) => {
			if (!over(j.el, j.size)) return false;
			if (j.size <= j.floor) return false;
			j.size = Math.max(j.floor, j.size * 0.9);
			return true;
		});
	}
}

function request(el: HTMLElement) {
	const m = memo.get(el);
	if (!m) return;
	m.stale = true;
	if (!m.shown) return;
	dirty.add(el);
	frame ||= requestAnimationFrame(flush);
}

const resizes = new ResizeObserver((entries) => {
	for (const e of entries) {
		const m = memo.get(e.target as HTMLElement);
		const box = `${Math.round(e.contentRect.width)}x${Math.round(e.contentRect.height)}`;
		if (m && m.box !== box) {
			m.box = box;
			request(e.target as HTMLElement);
		}
	}
});

// Only what is on screen is fitted: the other pages are fitted ahead, and catch up when they come.
const sights = new IntersectionObserver(
	(entries) => {
		for (const e of entries) {
			const m = memo.get(e.target as HTMLElement);
			if (!m) continue;
			m.shown = e.isIntersecting;
			if (m.shown && m.stale) request(e.target as HTMLElement);
		}
	},
	{ rootMargin: "0px 50% 0px 50%" }
);

const texts = new MutationObserver((records) => {
	for (const r of records) {
		const el = (r.target instanceof HTMLElement ? r.target : r.target.parentElement)?.closest<HTMLElement>(SELECTOR);
		if (el && memo.has(el) && memo.get(el)!.text !== el.textContent) request(el);
	}
});

function forget(el: HTMLElement) {
	memo.delete(el);
	resizes.unobserve(el);
	sights.unobserve(el);
}

// A tile with its Text fit option off carries data-nofit: its elements are never observed, so they cost nothing.
function adopt(el: HTMLElement) {
	if (!memo.has(el)) {
		if (el.closest(OFF)) return;
		memo.set(el, { box: "", text: "", shown: false, stale: true });
		resizes.observe(el);
		if (!el.closest(".page.away")) sights.observe(el);
		texts.observe(el, { childList: true, characterData: true, subtree: true });
	}
	request(el);
}

function release(el: HTMLElement) {
	if (!memo.has(el)) return;
	forget(el);
	el.style.fontSize = "";
}

function scan(node: Node) {
	if (node.nodeType !== 1) return;
	const el = node as HTMLElement;
	if (el.matches(SELECTOR)) adopt(el);
	for (const inner of el.querySelectorAll<HTMLElement>(SELECTOR)) adopt(inner);
}

new MutationObserver((records) => {
	for (const r of records) {
		if (r.type === "childList") r.addedNodes.forEach(scan);
		else if (!(r.target instanceof HTMLElement)) continue;
		else if (r.attributeName === "data-nofit") {
			if (r.target.hasAttribute("data-nofit")) {
				if (r.target.matches(SELECTOR)) release(r.target);
				r.target.querySelectorAll<HTMLElement>(SELECTOR).forEach(release);
			} else scan(r.target);
		} else if (r.target.matches(SELECTOR)) adopt(r.target);
	}
}).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-fit", "data-nofit"] });

const everything = () => document.querySelectorAll<HTMLElement>(SELECTOR).forEach(request);
scan(document.documentElement);
void document.fonts?.ready.then(everything);
document.addEventListener("visibilitychange", () => !document.hidden && everything());
