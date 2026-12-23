import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { closeChannel, reaction, readDeck, START } from "../stage";
import { RIG_SET, RIG_SIZES, SHORT_SET, SHORT_SIZES } from "../rig";
import { Desktop } from "./Desktop";
import { Icon, type IconName } from "./Icon";

const CHAPTERS: { id: string; name: string; icon: IconName; text: React.ReactNode; tryIt?: string }[] = [
	{
		id: "music",
		name: "Music",
		icon: "music",
		text: "Cover art, controls and synced lyrics, from Spotify or whatever plays on your PC.",
		tryIt: "Skip a song on the phone.",
	},
	{
		id: "discord",
		name: "Discord",
		icon: "discord",
		text: "See who's talking, mute yourself and set each friend's volume.",
		tryIt: "Tap Mic and watch your name on the PC.",
	},
	{
		id: "mixer",
		name: "Mixer",
		icon: "sliders",
		text: "One fader each for your game, chat and music. It works with SteelSeries Sonar and the Windows volume.",
		tryIt: "Drag a fader on either screen. The other one follows.",
	},
	{
		id: "agents",
		name: "AI agents",
		icon: "robot",
		text: (
			<>
				When Claude Code or Codex asks for permission, answer with one tap. <Link to="/extensions/agents">See the AI agents extension</Link>
			</>
		),
		tryIt: "Claude is waiting. Tap Allow.",
	},
	{
		id: "stream",
		name: "Stream",
		icon: "broadcast",
		text: "Switch OBS scenes, go live and watch for dropped frames. Twitch chat fits on the next page.",
		tryIt: "Pick another scene.",
	},
	{
		id: "pc",
		name: "Your PC",
		icon: "computer",
		text: "Start a game, open apps, run commands and lock the PC, with CPU, GPU and memory in view.",
		tryIt: "Tap Play to start a game, or lock the PC.",
	},
	{
		id: "home",
		name: "Smart home",
		icon: "lightbulb",
		text: "Lights, heating, locks and scenes from Home Assistant.",
		tryIt: "Dim the desk light and look at the wall.",
	},
	{
		id: "colour",
		name: "Your colour",
		icon: "sparkle",
		text: "Pick an accent and the whole deck follows, in dark or light.",
	},
];

/* Each pair keeps the site's text at AA contrast: the accent under light text, the bright one on the dark ground. */
const ACCENTS = [
	["Oxblood", "#6b1a22", "#e57175"],
	["Amber", "#6a4402", "#e69d24"],
	["Green", "#005d31", "#5ec786"],
	["Teal", "#09585d", "#38c3cd"],
	["Blue", "#1a4898", "#7faefd"],
	["Violet", "#533891", "#b29bff"],
];

const BESIDE = "(min-width: 1000px) and (min-height: 520px)";
const STARTING = "One moment, the demo is starting.";
const SIGNS = ["pointermove", "pointerdown", "scroll", "keydown", "focusin"];

/* The Hub plays its start animation first: the picture stays until it is over. */
const BOOT_MS = 1800;

export function Stage({ children }: { children: React.ReactNode }) {
	const [at, setAt] = useState(0);
	const [pc, setPc] = useState(START);
	const [said, setSaid] = useState("");
	const [boot, setBoot] = useState(false);
	const [live, setLive] = useState(false);
	const [seen, setSeen] = useState(true);
	const [reached, setReached] = useState(false);
	const [accent, setAccent] = useState(0);
	const [light, setLight] = useState(false);
	const scene = useRef<HTMLDivElement>(null);
	const list = useRef<HTMLOListElement>(null);
	const frame = useRef<HTMLIFrameElement>(null);
	const pcNow = useRef(START);
	const atNow = useRef(0);
	const holdUntil = useRef(0);
	const byVisitor = useRef(0);
	const later = useRef<ReturnType<typeof setTimeout>>(undefined);
	const saying = useRef<ReturnType<typeof setTimeout>>(undefined);

	const ready = useRef(false);
	const early = useRef<object[]>([]);
	const tapped = useRef<[number, number]>(undefined);

	const tell = useCallback((message: object) => frame.current?.contentWindow?.postMessage(message, location.origin), []);
	const touched = useCallback(() => {
		byVisitor.current = Date.now();
		holdUntil.current = Date.now() + 5000;
	}, []);
	const send = useCallback(
		(message: object) => {
			touched();
			if (ready.current) return tell(message);
			early.current.push(message);
			setSaid(STARTING);
		},
		[tell, touched]
	);

	const open = useCallback(
		(id: string) => {
			tell({ page: id === "colour" ? "music" : id });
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
	const go = useCallback(
		(i: number) => {
			clearTimeout(later.current);
			if (i === atNow.current) return;
			show(i);
			open(CHAPTERS[i].id);
		},
		[open, show]
	);
	/* Scrolling never takes the deck away from someone who is using it: the change waits until they stop. */
	const follow = useCallback(
		(i: number) => {
			clearTimeout(later.current);
			const wait = holdUntil.current - Date.now();
			if (wait > 0) later.current = setTimeout(() => follow(i), wait);
			else go(i);
		},
		[go]
	);
	const reveal = useCallback((i: number) => {
		const strip = list.current!;
		const card = strip.children[i] as HTMLElement;
		if (strip.scrollWidth > strip.clientWidth) strip.scrollTo({ left: card.offsetLeft - (strip.clientWidth - card.offsetWidth) / 2 });
	}, []);
	const pick = (i: number) => {
		go(i);
		holdUntil.current = Date.now() + 1200;
		reveal(i);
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
		const phone = new IntersectionObserver(([entry]) => setReached(entry.isIntersecting || entry.boundingClientRect.top < 0), { rootMargin: "0px 0px -55% 0px" });
		phone.observe(scene.current!.querySelector(".phone")!);
		close.observe(scene.current!);
		inView.observe(scene.current!);
		return () => {
			close.disconnect();
			clearTimeout(timer);
			removeEventListener("load", loaded);
			for (const sign of SIGNS) removeEventListener(sign, wake);
			inView.disconnect();
			phone.disconnect();
			clearTimeout(later.current);
			clearTimeout(saying.current);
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
					/* A moving fader is one sentence, once it stops. */
					saying.current = setTimeout(() => setSaid(sentence), sentence.endsWith("%.") ? 350 : 0);
				}
			}
			if (page && !started) {
				started = setTimeout(() => {
					setLive(true);
					ready.current = true;
					open(CHAPTERS[atNow.current].id);
					setSaid((now) => (now === STARTING ? "" : now));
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
				const i = CHAPTERS.findIndex((c) => c.id === page);
				if (i < 0 || i === atNow.current) return;
				show(i);
				open(page);
				reveal(i);
			}
		};
		addEventListener("message", hear);
		return () => {
			removeEventListener("message", hear);
			clearTimeout(started);
		};
	}, [boot, open, reveal, show, tell, touched]);

	useEffect(() => {
		const beside = matchMedia(BESIDE);
		let io: IntersectionObserver;
		const watch = () => {
			io?.disconnect();
			io = new IntersectionObserver(
				(entries) => entries.forEach((e) => e.isIntersecting && follow([...list.current!.children].indexOf(e.target))),
				beside.matches ? { rootMargin: "-50% 0px -49% 0px" } : { root: list.current, rootMargin: "0px -49% 0px -50%" }
			);
			[...list.current!.children].forEach((li) => io.observe(li));
		};
		watch();
		beside.addEventListener("change", watch);
		return () => {
			io.disconnect();
			beside.removeEventListener("change", watch);
		};
	}, [follow]);

	useEffect(() => {
		tell({ accent: ACCENTS[accent][1] });
		if (!accent) return;
		const root = document.documentElement.style;
		root.setProperty("--accent", ACCENTS[accent][1]);
		root.setProperty("--accent-hi", ACCENTS[accent][2]);
		return () => {
			root.removeProperty("--accent");
			root.removeProperty("--accent-hi");
		};
	}, [accent, live, tell]);
	useEffect(() => void tell({ mode: light ? "light" : "dark" }), [light, live, tell]);

	const chapter = CHAPTERS[at];
	return (
		<section className="stage" aria-labelledby="hero-title">
			{children}
			<div className="play">
				<div className="scene" id="try" ref={scene} style={{ "--lamp": pc.lamp } as React.CSSProperties}>
					<div className="lamp" />
					<div className="rig">
						<picture className="wood">
							<source media="(max-width: 599px)" srcSet="/home/rig-desk-tall-640.webp" width="640" height="608" />
							<img src="/home/rig-desk-1600.webp" width="1600" height="760" fetchPriority="low" alt="" />
						</picture>
						<div className="monitor">
							<picture>
								<source media="(max-width: 599px)" srcSet="/home/rig-pc-top-700.webp" width="700" height="399" />
								<img src="/home/rig-pc-1000.webp" srcSet={RIG_SET} sizes={RIG_SIZES} width="1932" height="1871" fetchPriority="high" alt="" />
							</picture>
							<Desktop pc={pc} chapter={chapter.id} send={send} live={live && seen} />
							<div className="glow" />
						</div>
						<div className="phone">
							<picture>
								<source media="(max-width: 599px)" srcSet={SHORT_SET} sizes={SHORT_SIZES} width="760" height="1105" />
								<img
									src="/home/rig-phone-720.webp"
									srcSet="/home/rig-phone-400.webp 400w, /home/rig-phone-720.webp 720w"
									sizes="(min-width: 1000px) 29vw, 382px"
									width="828"
									height="1363"
									alt=""
								/>
							</picture>
							<div
								className={`phone-screen${live ? " live" : said === STARTING ? " waking" : ""}`}
								onClick={(e) => {
									if (ready.current) return;
									const box = e.currentTarget.getBoundingClientRect();
									tapped.current = [(e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height];
									setBoot(true);
									setSaid(STARTING);
								}}>
								<picture>
									<source media="(max-width: 599px)" srcSet="/home/deck-phone-short.webp" width="680" height="1080" />
									<img
										src="/home/deck-phone.webp"
										srcSet="/home/deck-phone-360.webp 360w, /home/deck-phone.webp 720w"
										sizes="(min-width: 1000px) 20vw, 253px"
										width="720"
										height="1352"
										alt="An Android phone showing DashHub: album art, playback keys and lyrics."
									/>
								</picture>
								{boot && (
									<iframe
										ref={frame}
										className={live ? "on" : undefined}
										src="/demo/hub.html?stage"
										title="DashHub on a phone, running on made-up data. You can tap it."
										allow="fullscreen 'none'"
										tabIndex={live ? 0 : -1}
										style={{ visibility: seen ? undefined : "hidden" }}
									/>
								)}
							</div>
							<i className="camera" />
						</div>
					</div>
					<p className="say" role="status">
						{/* What the PC did is on the PC: only a screen reader needs it in words. */}
						{said && said !== STARTING ? <span className="unseen">{said}</span> : said || (at ? "" : "Tap the phone. The PC reacts.")}
					</p>
				</div>
				<div className="chapters" id="pages">
					<h2>One screen for everything you alt-tab to.</h2>
					<ol ref={list} className={reached ? "reached" : undefined}>
						{CHAPTERS.map((c, i) => (
							<li key={c.id} className={i === at ? "on" : undefined}>
								<h3>
									<button type="button" aria-pressed={i === at} onClick={() => pick(i)}>
										<Icon name={c.icon} size={24} />
										{c.name}
									</button>
								</h3>
								<p>{c.text}</p>
								{c.id === "agents" && pc.agent && pc.agent !== "ask" ? (
									<button type="button" className="try-it again" onClick={() => send({ approval: true })}>
										Ask again
									</button>
								) : (
									c.tryIt && <p className="try-it">{c.tryIt}</p>
								)}
								{c.id === "colour" && (
									<div className="swatches" role="group" aria-label="Accent colour">
										{ACCENTS.map(([name, color], n) => (
											<button
												type="button"
												key={name}
												aria-pressed={n === accent}
												aria-label={name}
												title={name}
												style={{ "--c": color } as React.CSSProperties}
												onClick={() => setAccent(n)}
											/>
										))}
										<button type="button" className="mode" aria-pressed={light} onClick={() => setLight(!light)}>
											Light deck
										</button>
									</div>
								)}
							</li>
						))}
					</ol>
				</div>
			</div>
		</section>
	);
}
