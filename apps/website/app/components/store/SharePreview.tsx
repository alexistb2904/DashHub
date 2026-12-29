import { useEffect, useId, useRef, useState } from "react";
import { BASE, type Preview, fontOf } from "../../../server/shares/shares";
import { Icon } from "../ui/Icon";
import { t } from "../../i18n";

const light = (hex: string) => {
	const n = parseInt(hex.slice(1), 16);
	return 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 160;
};

// The hub of DashHub drawn from a theme's palette, like the thumbnails in the app's theme picker.
export function ThemeThumb({ p, mode = p.dark || !p.light ? "dark" : "light", big }: { p: Preview; mode?: "dark" | "light"; big?: boolean }) {
	const c = p[mode] ?? BASE[mode];
	const r = p.radius ?? 14;
	const accent = p.accent ?? "#86393f";
	return (
		<span
			className={`theme-thumb${big ? " big" : ""}`}
			aria-hidden="true"
			style={
				{
					"--lg": c.ground,
					"--lt": c.tile,
					"--lx": c.text,
					"--la": accent,
					"--lon": light(accent) ? "#1a1314" : "#fff",
					"--lr": `${big ? Math.round(r * 0.6) : Math.max(r ? 1 : 0, Math.round(r / 3))}px`,
					"--lo": p.opacity ?? 1,
					fontFamily: fontOf(p.font),
				} as React.CSSProperties
			}>
			<i className="theme-rail">
				<b />
				<b />
				<b />
			</i>
			<i className="theme-tiles">
				<b className="on">{t("store.aa")}</b>
				<b>12°</b>
				<b>{big && <Icon name="house" size={26} />}</b>
				<b>{big && <Icon name="music" size={26} />}</b>
			</i>
		</span>
	);
}

const PAINT = /^(#[0-9a-f]{3,8}|(rgb|rgba|hsl|hsla|oklch|oklab)\([\d.,%\s/a-z-]{1,60}\))$/i;
const emoji = (s?: string) => (s && /[^\x00-\x7f]/.test(s) && [...s].length <= 4 ? s : null);

// A still drawing of the top widget from its code: its size, color, corners, opacity, icon and text. Nothing in it runs.
export function WidgetTile({ p }: { p: Preview }) {
	const w = Math.min(8, Math.max(1, p.w ?? 2)),
		h = Math.min(8, Math.max(1, p.h ?? 2));
	const bg = p.bg && PAINT.test(p.bg) ? p.bg : undefined;
	return (
		<span className="widget-stage" aria-hidden="true">
			<span
				className="widget-tile"
				style={
					{
						aspectRatio: `${w} / ${h}`,
						width: `min(72cqw, ${(72 * w) / h}cqh)`,
						...(bg ? { "--wb": bg } : {}),
						...(p.corners !== undefined ? { borderRadius: `${Math.min(40, Math.max(0, p.corners))}px` } : {}),
						...(p.opacity !== undefined && p.opacity > 0 ? { "--wo": Math.min(1, p.opacity) } : {}),
					} as React.CSSProperties
				}>
				{emoji(p.icon) ? <span className="widget-emoji">{p.icon}</span> : <Icon name={p.type === "html" ? "terminal" : "apps"} size={28} />}
				{p.label && <span className="widget-label">{p.label}</span>}
			</span>
		</span>
	);
}

const AT_ONCE = 3;
const waiting = new Set<() => void>();
const running = new Set<() => void>();
function pump() {
	for (const start of waiting) {
		if (running.size >= AT_ONCE) return;
		waiting.delete(start);
		running.add(start);
		start();
	}
}
const leave = (start: () => void) => (waiting.delete(start), running.delete(start), pump());

// The widget itself, drawn by the real Hub in /demo/widget.html over the still drawing, which stays until the frame has drawn it.
// Custom HTML runs there the way DashHub runs shared code: in a frame of its own with no origin, no network and no WebRTC.
// A card (`still`) runs its frame only while it is on screen, so a long catalog draws just what is in view.
// The bar follows the real steps of the frame, and its CSS keeps it creeping between two of them. It gives up after GIVE_UP and leaves the drawing.
// The author's picture, when there is one, stays under the frame for widgets the demo cannot draw (web pages, plugins).
const GIVE_UP = 30_000;
const STEPS = { idle: 0, wait: 0.2, frame: 0.6, code: 0.92, over: 1 };
export function LiveWidget({ p, widget, slug, still, image }: { p: Preview; widget?: unknown; slug?: string; still?: boolean; image?: string }) {
	const box = useRef<HTMLSpanElement>(null);
	const frame = useRef<HTMLIFrameElement>(null);
	const latest = useRef(widget);
	const ready = useRef(false);
	const fetched = useRef<unknown>(null);
	const name = useId();
	const [mounted, setMounted] = useState(false);
	const [drawn, setDrawn] = useState(false);
	const [step, setStep] = useState<keyof typeof STEPS>("idle");
	const [start] = useState(() => () => (setMounted(true), setStep("frame")));
	latest.current = widget;
	useEffect(() => {
		const onMessage = async (e: MessageEvent) => {
			const win = frame.current?.contentWindow;
			if (e.origin !== location.origin || !win || e.data?.dashhub !== "preview" || e.data.frame !== name) return;
			if (!e.data.ready) return (setStep("over"), setDrawn(e.data.drawn === true));
			ready.current = true;
			setStep("code");
			const data =
				latest.current ??
				(fetched.current ??= slug
					? (
							await fetch(`/api/v1/shares/${encodeURIComponent(slug)}`)
								.then((r) => (r.ok ? r.json() : null))
								.catch(() => null)
						)?.data?.widget
					: null);
			if (data) win.postMessage({ widget: data, code: true }, location.origin);
			else setStep("over");
		};
		addEventListener("message", onMessage);
		if (!still) start();
		const seen = new IntersectionObserver(
			(entries) => {
				const on = entries[entries.length - 1].isIntersecting;
				if (on) {
					if (running.has(start) || frame.current) return;
					setStep("wait");
					waiting.add(start);
					return pump();
				}
				ready.current = false;
				setDrawn(false);
				setMounted(false);
				setStep("idle");
				leave(start);
			},
			{ rootMargin: "100px" }
		);
		if (still && box.current) seen.observe(box.current);
		return () => (removeEventListener("message", onMessage), seen.disconnect(), leave(start));
	}, []);
	const loading = step === "frame" || step === "code";
	useEffect(() => {
		if (step === "over") leave(start);
		if (!loading) return;
		const timer = setTimeout(() => setStep("over"), GIVE_UP);
		return () => clearTimeout(timer);
	}, [step]);
	useEffect(() => {
		if (ready.current && widget) frame.current?.contentWindow?.postMessage({ widget, code: true }, location.origin);
	}, [widget]);
	return (
		<span ref={box} className={`widget-live${drawn ? " on" : ""}`}>
			{image ? <img src={image} width="640" height="360" alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" /> : <WidgetTile p={p} />}
			{mounted && (
				<iframe
					ref={frame}
					src={`/demo/widget.html#${encodeURIComponent(name)}`}
					title={still ? "" : t("store.live_preview_of_the_widget")}
					loading="lazy"
					sandbox={"allow-scripts allow-same-origin"}
					{...(still ? { tabIndex: -1, "aria-hidden": true } : {})}
				/>
			)}
			{step !== "idle" && (
				<span className={`widget-loading${step === "over" ? " over" : ""}`} aria-hidden={still || step === "over" || undefined}>
					{!still && <span>{t("store.loading_the_preview")}</span>}
					<i style={{ "--p": STEPS[step] } as React.CSSProperties} />
				</span>
			)}
		</span>
	);
}
