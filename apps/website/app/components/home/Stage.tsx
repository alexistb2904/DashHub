import { useCallback, useEffect, useRef, useState } from "react";
import { demoUrl, lang, t } from "../../i18n";
import { BEATS, frame as frameOf, picture, useReel } from "../../reel";
import { RIG_SET, RIG_SIZES } from "../../rig";
import { closeChannel, reaction, readDeck, START } from "../../stage";
import { Desktop } from "./Desktop";
import { AppIcon } from "../ui/AppIcon";
import { Icon } from "../ui/Icon";

/* One page of the phone each, under the logo people know it by. The home page comes first, then the order is the one of what people search for. */
const SCENES: { id: string; icon?: string }[] = [
	{ id: "start" },
	{ id: "music", icon: "spotify" },
	{ id: "apps", icon: "steam" },
	{ id: "home", icon: "home-assistant" },
	{ id: "agents", icon: "claude-code" },
	{ id: "discord", icon: "discord" },
];

const SIGNS = ["pointermove", "pointerdown", "scroll", "keydown", "focusin"];

/* The Hub plays its start animation first: the picture stays until it is over. */
const BOOT_MS = 1800;

/* Every picture stays on the page once it is there, so each change is a plain fade. */
function Reel({ reel: { beat, done } }: { reel: ReturnType<typeof useReel> }) {
	return (
		<div className="reel" aria-hidden="true">
			{BEATS.flatMap(({ id }) =>
				(id === "start" ? [true] : [false, true]).map((after) => (
					<img
						key={id + after}
						className={id === beat.id && (after === done || id === "start") ? "on" : undefined}
						src={picture(lang(), id, after)}
						width="460"
						height="864"
						fetchPriority="low"
						alt=""
					/>
				))
			)}
			{!done && <i key={beat.id} className={beat.drag ? "finger drag" : "finger"} style={{ left: `${beat.tap[0] * 100}%`, top: `${beat.tap[1] * 100}%` }} />}
		</div>
	);
}

export function Stage({ children }: { children: React.ReactNode }) {
	const [at, setAt] = useState(0);
	const [pc, setPc] = useState(START);
	const [said, setSaid] = useState("");
	const [boot, setBoot] = useState(false);
	const [live, setLive] = useState(false);
	const [waking, setWaking] = useState(false);
	const [used, setUsed] = useState(false);
	const [seen, setSeen] = useState(true);
	const reel = useReel(seen);
	const scene = useRef<HTMLDivElement>(null);
	const frame = useRef<HTMLIFrameElement>(null);
	const pcNow = useRef(START);
	const atNow = useRef(0);
	const byVisitor = useRef(0);
	const saying = useRef<ReturnType<typeof setTimeout>>(undefined);
	const ready = useRef(false);
	const early = useRef<object[]>([]);
	const tapped = useRef<[number, number]>(undefined);

	const tell = useCallback((message: object) => frame.current?.contentWindow?.postMessage(message, location.origin), []);
	const touched = useCallback(() => {
		byVisitor.current = Date.now();
		setUsed(true);
	}, []);
	const send = useCallback(
		(message: object) => {
			touched();
			if (ready.current) return tell(message);
			early.current.push(message);
			setWaking(true);
		},
		[tell, touched]
	);
	const open = useCallback(
		(id: string) => {
			tell({ page: id });
			if (id !== "agents") tell({ approval: false });
			else if (pcNow.current.agent !== "ask") tell({ approval: true });
		},
		[tell]
	);
	const show = useCallback((i: number) => {
		clearTimeout(saying.current);
		atNow.current = i;
		setAt(i);
		setSaid("");
		pcNow.current = { ...pcNow.current, ...closeChannel(pcNow.current) };
		setPc(pcNow.current);
	}, []);
	const pick = (i: number) => {
		if (i === atNow.current) return;
		setBoot(true);
		show(i);
		open(SCENES[i].id);
	};

	useEffect(() => {
		/* The demo waits for the first sign of life, or for a quiet moment, so it never competes with the page itself. */
		let near = false;
		let awake = false;
		let timer: ReturnType<typeof setTimeout>;
		const start = () => near && awake && setBoot(true);
		const wake = () => {
			awake = true;
			start();
		};
		const idle = () => (window.requestIdleCallback ?? setTimeout)(wake);
		const loaded = () => (timer = setTimeout(idle, 3500));
		const { connection } = navigator as { connection?: { saveData?: boolean } };
		if (!connection?.saveData) {
			if (document.readyState === "complete") loaded();
			else addEventListener("load", loaded, { once: true });
		}
		for (const sign of SIGNS) addEventListener(sign, wake, { once: true, passive: true });
		const close = new IntersectionObserver(
			([entry]) => {
				near = entry.isIntersecting;
				start();
			},
			{ rootMargin: "200px" }
		);
		const inView = new IntersectionObserver(([entry]) => setSeen(entry.isIntersecting));
		close.observe(scene.current!);
		inView.observe(scene.current!);
		return () => {
			close.disconnect();
			inView.disconnect();
			clearTimeout(timer);
			clearTimeout(saying.current);
			removeEventListener("load", loaded);
			for (const sign of SIGNS) removeEventListener(sign, wake);
		};
	}, []);
	useEffect(() => {
		const deck = frame.current;
		if (!deck) return;
		const screen = deck.parentElement!;
		const fit = new ResizeObserver(() => screen.style.setProperty("--s", String(screen.clientWidth / deck.offsetWidth)));
		fit.observe(screen);
		return () => fit.disconnect();
	}, [boot]);
	useEffect(() => void tell({ paused: !seen }), [seen, live, tell]);

	useEffect(() => {
		if (!boot) return;
		let started: ReturnType<typeof setTimeout> | undefined;
		const hear = (e: MessageEvent) => {
			if (e.origin !== location.origin || !e.data?.stage) return;
			const { state, now, page, touch } = e.data;
			if (touch) touched();
			if (state) {
				const next = readDeck(pcNow.current, state, now);
				const mine = Date.now() - byVisitor.current < 1500;
				const sentence = mine || next.agent === "ask" ? reaction(pcNow.current, next) : null;
				pcNow.current = next;
				setPc(next);
				if (sentence) {
					clearTimeout(saying.current);
					/* A moving slider is one sentence, once it stops. */
					saying.current = setTimeout(() => setSaid(sentence), sentence.endsWith("%.") ? 350 : 0);
				}
			}
			if (page && !started) {
				started = setTimeout(() => {
					setLive(true);
					setWaking(false);
					ready.current = true;
					open(SCENES[atNow.current].id);
					if (early.current.length || tapped.current) touched();
					early.current.splice(0).forEach(tell);
					/* The tap that came before the demo was there lands where it was aimed. */
					const [x, y] = tapped.current ?? [];
					const deck = frame.current?.contentDocument;
					if (x !== undefined && deck)
						/* The tap can land on the icon, and an SVG has no click of its own. */
						deck.elementFromPoint(x * deck.documentElement.clientWidth, y! * deck.documentElement.clientHeight)
							?.closest<HTMLElement>("button, .tile")
							?.click();
					tapped.current = undefined;
				}, BOOT_MS);
			} else if (page && Date.now() - byVisitor.current < 3000) {
				const i = SCENES.findIndex((s) => s.id === page);
				if (i < 0 || i === atNow.current) return;
				show(i);
				open(page);
			}
		};
		addEventListener("message", hear);
		return () => {
			removeEventListener("message", hear);
			clearTimeout(started);
		};
	}, [boot, open, show, tell, touched]);

	const { id } = reel.on ? reel.beat : SCENES[at];
	const shown = reel.on ? frameOf(reel.beat, reel.done) : { chapter: id, pc };
	return (
		<section className="stage" aria-labelledby="hero-title">
			{children}
			<div className="tabs">
				<div className="tabs-row" role="group" aria-label={t("home.scenes")}>
					{SCENES.map((s, i) => (
						<button
							type="button"
							key={s.id}
							className={BEATS.some((b) => b.id === s.id) ? undefined : "wide-only"}
							aria-pressed={s.id === id}
							onClick={() => (reel.on ? reel.pick(BEATS.findIndex((b) => b.id === s.id)) : pick(i))}>
							{s.icon ? (
								<AppIcon icon={s.icon} />
							) : (
								<span className="home-icon start">
									<Icon name="house" size={26} />
								</span>
							)}
							<span>{t(`home.${s.id}`)}</span>
						</button>
					))}
				</div>
				<p className="reel-text">{t(`home.${reel.beat.id}_reel`)}</p>
				<p className="tabs-text">
					<span>{t(`home.${id}_text`)}</span>{" "}
					{id === "agents" && pc.agent && pc.agent !== "ask" ? (
						<button type="button" onClick={() => send({ approval: true })}>
							{t("home.agents_again")}
						</button>
					) : (
						<b>{t(`home.${id}_try`)}</b>
					)}
				</p>
			</div>
			<div className="scene" id="try" ref={scene} style={{ "--lamp": shown.pc.lamp } as React.CSSProperties}>
				<div className="set">
					<div className="lamp" />
					<picture className="wood">
						<source media="(max-width: 599px)" srcSet="/home/rig-desk-tall-760.webp" width="760" height="760" />
						<img src="/home/rig-desk-1600.webp" width="1600" height="760" fetchPriority="low" alt="" />
					</picture>
					<div className="rig">
						<div className="monitor">
							<picture>
								<img src="/home/rig-pc-1000.webp" srcSet={RIG_SET} sizes={RIG_SIZES} width="1932" height="1871" fetchPriority="high" alt="" />
							</picture>
							<Desktop {...shown} send={send} live={live && seen} still={reel.on} />
							<div className="glow" />
						</div>
						<div className="phone">
							<picture>
								<img
									src="/home/rig-phone-720.webp"
									srcSet="/home/rig-phone-400.webp 400w, /home/rig-phone-720.webp 720w"
									sizes="(min-width: 1000px) 34vw, (min-width: 600px) 382px, 57vw"
									width="828"
									height="1363"
									alt=""
								/>
							</picture>
							<div
								className={`phone-screen${live ? " live" : waking ? " waking" : ""}`}
								onClick={(e) => {
									if (reel.on) return reel.pick((reel.at + 1) % BEATS.length);
									if (ready.current) return;
									const box = e.currentTarget.getBoundingClientRect();
									tapped.current = [(e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height];
									setBoot(true);
									setWaking(true);
								}}>
								<picture>
									<source media="(max-width: 599px)" srcSet={picture(lang(), "start", true)} width="460" height="864" />
									<img
										src={`/home/deck-${lang()}.webp`}
										srcSet={`/home/deck-${lang()}-360.webp 360w, /home/deck-${lang()}.webp 720w`}
										sizes="(min-width: 1000px) 23vw, 253px"
										width="720"
										height="1352"
										alt={t("home.phone_alt")}
									/>
								</picture>
								{reel.on && <Reel reel={reel} />}
								{boot && !reel.on && (
									<iframe
										ref={frame}
										className={live ? "on" : undefined}
										src={demoUrl()}
										title={t("home.phone_title")}
										allow="fullscreen 'none'"
										tabIndex={live ? 0 : -1}
										style={{ visibility: seen ? undefined : "hidden" }}
									/>
								)}
							</div>
						</div>
					</div>
				</div>
				<p className={`say${used && !waking ? " done" : ""}`}>{t(waking ? "home.starting" : "home.try_it")}</p>
				{/* What the PC did is on the PC: only a screen reader needs it in words. */}
				<p className="unseen" role="status">
					{said}
				</p>
			</div>
		</section>
	);
}
