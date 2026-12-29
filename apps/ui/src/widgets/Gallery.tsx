import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { photoUrl } from "../core/appearance";
import { t } from "../core/i18n";
import { registerWidget, type WidgetProps } from "../core/registry";
import { api, editing, editingServer } from "../core/store";
import { Empty } from "./core";

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const ORIGINS = ["30% 35%", "70% 60%", "45% 70%", "60% 30%"];

const ready = (url?: string) => {
	if (!url) return Promise.resolve();
	const img = new Image();
	img.src = url;
	return img.decode().catch(() => {});
};

// Timers only run while the tile is on screen: another page, a hidden tab or a screen gone to sleep costs nothing.
export function useShown(el: { current: HTMLElement | null }) {
	const [shown, setShown] = useState(true);
	useEffect(() => {
		const node = el.current;
		if (!node) return;
		let seen = true;
		const sync = () => setShown(seen && !document.hidden);
		const io = new IntersectionObserver(([e]) => {
			seen = e.isIntersecting;
			sync();
		});
		io.observe(node);
		document.addEventListener("visibilitychange", sync);
		return () => {
			io.disconnect();
			document.removeEventListener("visibilitychange", sync);
		};
	}, []);
	return shown;
}

// The addresses of photos that fill a part of a box. The box only grows here, so a screen turned back and forth keeps the photos it has.
function useSized(el: { current: HTMLElement | null }, across = 1, down = across) {
	const [[w, h], grow] = useState([0, 0]);
	useLayoutEffect(() => {
		const watch = new ResizeObserver(([{ contentRect: r }]) => grow((b) => (r.width > b[0] || r.height > b[1] ? [Math.max(b[0], r.width), Math.max(b[1], r.height)] : b)));
		watch.observe(el.current!);
		return () => watch.disconnect();
	}, []);
	return useCallback((name?: string) => (w && h ? photoUrl(name, w * across * devicePixelRatio, h * down * devicePixelRatio) : undefined), [w, h, across, down]);
}

function Photo({ src, alt = "" }: { src?: string; alt?: string }) {
	return <img class="gl-img" src={src} alt={alt} decoding="async" draggable={false} onError={(e) => (e.currentTarget.style.visibility = "hidden")} />;
}

export function Slideshow({ list, every, effect }: { list: string[]; every: number; effect: string }) {
	const root = useRef<HTMLDivElement>(null);
	const shown = useShown(root);
	const sized = useSized(root, effect === "zoom" ? 1.1 : 1);
	const [now, setAt] = useState(0);
	const [gone, setGone] = useState<number | null>(null);
	const at = now < list.length ? now : 0;
	useEffect(() => {
		if (!shown || list.length < 2) return;
		let alive = true;
		const id = window.setTimeout(async () => {
			const next = (at + 1) % list.length;
			await ready(sized(list[next]));
			if (!alive) return;
			setGone(at);
			setAt(next);
		}, every * 1000);
		return () => {
			alive = false;
			clearTimeout(id);
		};
	}, [at, shown, list, every, sized]);
	useEffect(() => {
		if (gone === null) return;
		const id = window.setTimeout(() => setGone(null), 1400);
		return () => clearTimeout(id);
	}, [gone]);
	const frame = (i: number, out: boolean) => (
		<div key={`${i}-${list[i]}`} class={`gl-frame${out ? " out" : ""}`} style={{ "--o": ORIGINS[i % ORIGINS.length] }}>
			<Photo src={sized(list[i])} />
		</div>
	);
	return (
		<div ref={root} class={`gl-show fx-${effect}`} style={{ "--every": `${every + 1.4}s` }}>
			{gone !== null && gone !== at && gone < list.length && frame(gone, true)}
			{frame(at, false)}
		</div>
	);
}

function Wall({ list, every, cols, rows }: { list: string[]; every: number; cols: number; rows: number }) {
	const root = useRef<HTMLDivElement>(null);
	const shown = useShown(root);
	const [top, setTop] = useState(0);
	const [moving, setMoving] = useState(false);
	const flows = list.length > cols * rows;
	const c = Math.min(cols, list.length),
		r = flows ? rows : Math.ceil(list.length / c);
	const sized = useSized(root, 1 / c, 1 / r);
	useEffect(() => {
		if (!shown || !flows || moving) return;
		let alive = true;
		const id = window.setTimeout(async () => {
			await Promise.all(Array.from({ length: c }, (_, k) => ready(sized(list[((top + r) * c + k) % list.length]))));
			if (!alive) return;
			if (calm()) setTop(top + 1);
			else setMoving(true);
		}, every * 1000);
		return () => {
			alive = false;
			clearTimeout(id);
		};
	}, [top, shown, flows, moving, every, list, c, r, sized]);
	const step = () => {
		setTop(top + 1);
		setMoving(false);
	};
	// A move cut short (the page turned away, the list changed) never ends its transition: it must not freeze the wall.
	useEffect(() => {
		if (!moving) return;
		const id = window.setTimeout(step, 1500);
		return () => clearTimeout(id);
	}, [moving, top]);
	return (
		<div ref={root} class="gl-wall-box">
			<div class={`gl-wall${moving ? " moving" : ""}`} style={{ "--c": c, "--r": r }} onTransitionEnd={() => moving && step()} onTransitionCancel={() => moving && step()}>
				{Array.from({ length: (flows ? r + 1 : r) * c }, (_, k) => {
					const cell = (flows ? top * c : 0) + k;
					return cell < (flows ? Infinity : list.length) ? (
						<div key={cell} class="gl-cell">
							<Photo src={sized(list[cell % list.length])} />
						</div>
					) : null;
				})}
			</div>
		</div>
	);
}

function Carousel({ list }: { list: string[] }) {
	const track = useRef<HTMLDivElement>(null);
	const sized = useSized(track);
	const [at, setAt] = useState(0);
	const drag = useRef<{ x: number; y: number; t: number; dx: number; on: boolean; width: number } | null>(null);
	const carry = useRef<number | null>(null);
	const last = list.length - 1;
	const place = (dx: number, glide: boolean) => {
		const el = track.current;
		if (!el) return;
		el.style.transition = glide && !calm() ? "" : "none";
		el.style.transform = dx ? `translateX(${dx}px)` : "";
	};
	const go = (to: number, from = 0) => {
		const next = Math.min(last, Math.max(0, to));
		if (next === at) return place(0, true);
		carry.current = from + (next - at) * (track.current?.clientWidth ?? 0);
		setAt(next);
	};
	useLayoutEffect(() => {
		if (carry.current === null) return;
		place(carry.current, false);
		carry.current = null;
		void track.current?.offsetWidth;
		place(0, true);
	}, [at]);
	useEffect(() => {
		if (at > last) setAt(Math.max(0, last));
	}, [last]);
	const near = [at - 1, at, at + 1].filter((i) => i >= 0 && i <= last);
	return (
		<div
			class="gl-carousel"
			data-noswipe={last > 0 ? "x" : undefined}
			tabIndex={editing.value ? -1 : 0}
			role="group"
			aria-roledescription="carousel"
			aria-label={t("hub.gallery_photo_n", { n: at + 1, total: list.length })}
			onKeyDown={(e) => {
				const dir = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
				if (dir) {
					e.preventDefault();
					go(at + dir);
				}
			}}
			onPointerDown={(e) => {
				if (editing.value || last < 1) return;
				e.currentTarget.setPointerCapture(e.pointerId);
				drag.current = { x: e.clientX, y: e.clientY, t: e.timeStamp, dx: 0, on: false, width: e.currentTarget.clientWidth };
			}}
			onPointerMove={(e) => {
				const d = drag.current;
				if (!d) return;
				const dx = e.clientX - d.x;
				if (!d.on && Math.abs(dx) > 8 && Math.abs(dx) > Math.abs(e.clientY - d.y)) d.on = true;
				if (!d.on) return;
				d.dx = (at === 0 && dx > 0) || (at === last && dx < 0) ? dx / 4 : dx;
				place(d.dx, false);
			}}
			onPointerUp={(e) => {
				const d = drag.current;
				drag.current = null;
				if (!d) return;
				if (!d.on) {
					const x = (e.clientX - e.currentTarget.getBoundingClientRect().left) / d.width;
					if (x < 0.25) go(at - 1);
					else if (x > 0.75) go(at + 1);
					return;
				}
				const flick = Math.abs(d.dx) > 30 && e.timeStamp - d.t < 300;
				go(Math.abs(d.dx) > d.width * 0.2 || flick ? at + (d.dx < 0 ? 1 : -1) : at, d.dx);
			}}
			onPointerCancel={() => {
				drag.current = null;
				place(0, true);
			}}>
			<div class="gl-track" ref={track}>
				{near.map((i) => (
					<div key={`${i}-${list[i]}`} class="gl-slide" style={{ transform: `translateX(${(i - at) * 100}%)` }}>
						<Photo src={sized(list[i])} />
					</div>
				))}
			</div>
			{list.length > 1 &&
				(list.length <= 10 ? (
					<span class="gl-dots" aria-hidden="true">
						{list.map((name, i) => (
							<i key={`${i}-${name}`} class={i === at ? "on" : ""} />
						))}
					</span>
				) : (
					<span class="gl-count" aria-hidden="true">
						{at + 1} / {list.length}
					</span>
				))}
		</div>
	);
}

const REFRESH = 10 * 60 * 1000;

// A folder's photos are listed by the PC, again every few minutes while the tile shows, so new photos turn up on their own.
function useFolder(w: WidgetProps["w"], shown: boolean) {
	const on = w.source === "folder" && Boolean(w.folder);
	const [found, setFound] = useState<string[] | null>(null);
	const [tick, setTick] = useState(0);
	useEffect(() => setFound(null), [on, w.folder]);
	useEffect(() => {
		if (!on) return;
		const stop = new AbortController();
		api<{ photos?: unknown }>("GET", `/api/gallery/${encodeURIComponent(w.id)}${editingServer ? "?deck=server" : ""}`, undefined, stop.signal)
			.then((r) => setFound(Array.isArray(r.photos) ? r.photos : []))
			.catch(() => !stop.signal.aborted && setFound((f) => f ?? []));
		return () => stop.abort();
	}, [on, w.id, w.folder, tick]);
	useEffect(() => {
		if (!on || !shown) return;
		const id = window.setInterval(() => setTick((n) => n + 1), editing.value ? 3000 : REFRESH);
		return () => clearInterval(id);
	}, [on, shown]);
	return found;
}

export function shuffled<T>(list: T[]) {
	const out = [...list];
	for (let i = out.length - 1; i > 0; i--) {
		const j = Math.floor(Math.random() * (i + 1));
		[out[i], out[j]] = [out[j], out[i]];
	}
	return out;
}

function Gallery({ w }: WidgetProps) {
	const root = useRef<HTMLDivElement>(null);
	const shown = useShown(root);
	const sized = useSized(root);
	const fromFolder = w.source === "folder";
	const found = useFolder(w, shown);
	const photos: string[] = (fromFolder ? found : Array.isArray(w.photos) ? w.photos : [])?.filter((p: unknown) => photoUrl(p)) ?? [];
	const key = photos.join("|");
	const list = useMemo(() => (w.shuffle ? shuffled(photos) : photos), [key, w.shuffle]);
	const design = w.design || "slideshow";
	const every = Math.max(3, Number(w.every) || 10);
	return (
		<div ref={root} class={`gallery fit-${w.fit === "contain" ? "contain" : "cover"}`}>
			{!list.length ? (
				fromFolder && w.folder ? (
					found && <Empty icon="folder" title={t("hub.gallery_folder_empty")} hint={t("hub.gallery_folder_empty_hint")} />
				) : (
					<Empty icon="image" title={t("hub.gallery_empty")} hint={t(editing.value ? "hub.gallery_empty_hint_editor" : "hub.gallery_empty_hint")} />
				)
			) : design === "single" ? (
				<Photo src={sized(list[0])} />
			) : design === "grid" ? (
				<Wall list={list} every={every} cols={Math.max(2, Math.round(w.w / 3))} rows={Math.max(2, Math.round(w.h / 3))} />
			) : design === "carousel" ? (
				<Carousel list={list} />
			) : (
				<Slideshow list={list} every={every} effect={["slide", "zoom"].includes(w.effect) ? w.effect : "fade"} />
			)}
		</div>
	);
}

registerWidget("gallery", Gallery);
