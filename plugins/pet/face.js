import { thumb } from "./art.js";
import { canCare, care, onChange, pet } from "./care.js";
import { bedtime, bigDay, feastOf, FOODS, giftOf, giftReady, hasRoom, ITEMS, levelOf, mood, progress, ripe, SHELVES, stageOf, thirsty } from "./game.js";
import { stage } from "./stage.js";

const { Icon, html, hooks, live: state, locale, now, t } = window.DashHub;
const { useEffect, useLayoutEffect, useRef, useState } = hooks;

const KINDS = { rain: "rain", snow: "snow", bolt: "storm", cloud: "cloud", fog: "fog" };
const WINDY = { "km/h": 38, mph: 24 };
const DAY = 86400;
const NEW_MOON = 947182440;
const MONTH = 29.530588853 * DAY;

/** The sky outside: from the weather when it is known, else from the clock. */
export function outside(weather, at) {
	const date = new Date(at * 1000),
		midnight = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime() / 1000,
		rise = weather?.sky?.rise ?? midnight + 7 * 3600,
		long = (weather?.sky?.set ?? midnight + 20 * 3600) - rise,
		since = (((at - rise) % DAY) + DAY) % DAY;
	const phase = since > long + 1800 && since < DAY - 1800 ? "night" : since < 2700 || since > long - 2700 ? "dusk" : "day";
	const south = (weather?.place?.lat ?? 1) < 0,
		season = ["winter", "spring", "summer", "autumn"][(Math.floor(((date.getMonth() + 1) % 12) / 3) + (south ? 2 : 0)) % 4];
	return { sky: { kind: KINDS[weather?.icon] ?? "clear", phase }, season, windy: (weather?.wind ?? 0) > (WINDY[weather?.units?.wind] ?? 38), temp: weather?.temp };
}

const today = (at) => new Date(at * 1000).toLocaleDateString("en-CA");
/** The next days, without those gone by since the PC last answered. */
const daysAhead = (weather, at) => (weather?.days ?? []).filter((d) => d.date > today(at)).slice(0, 5);

export function Thumb({ id, size = 12, of }) {
	const ref = useRef(null);
	useLayoutEffect(() => thumb(ref.current, id, { size, stage: of }), [id, size, of]);
	return html`<canvas ref=${ref} class="pt-px" aria-hidden="true"></canvas>`;
}

function usePet() {
	const [, draw] = useState(0);
	useEffect(() => {
		const tell = () => draw((n) => n + 1),
			id = setInterval(tell, 20_000),
			off = onChange(tell);
		return () => {
			clearInterval(id);
			off();
		};
	}, []);
	return pet();
}

const NEEDS = [
	["food", "bowl"],
	["joy", "heart-fill"],
	["rest", "bolt"],
];

const Coins = ({ n }) => html`<span class="pt-coins"><i aria-hidden="true"></i>${n.toLocaleString(locale())}</span>`;

function Needs({ s }) {
	return html`<div class="pt-needs">
		${NEEDS.map(
			([key, icon]) => html`<div key=${key} class=${`pt-need ${key}${s[key] < 25 ? " low" : ""}`} role="meter" aria-label=${t(`pet.${key}`)} aria-valuenow=${Math.round(s[key])} aria-valuemin="0" aria-valuemax="100">
				<${Icon} name=${icon} size=${18} />
				<span>${t(`pet.${key}`)}</span>
				<i><b style=${{ transform: `scaleX(${s[key] / 100})` }}></b></i>
			</div>`
		)}
	</div>`;
}

function Act({ icon, tone, label, onClick, hint, off, wanted }) {
	return html`<button type="button" class=${`pt-act ${tone}${wanted ? " wanted" : ""}`} onClick=${onClick} aria-disabled=${off || undefined} aria-label=${label} title=${label}>
		<${Icon} name=${icon} size=${24} />
		<span>${label}</span>
		${hint != null && html`<small>${hint}</small>`}
	</button>`;
}

const Head = ({ title, back, children }) => html`<header class="pt-head">
	<button type="button" class="pt-round" aria-label=${t("pet.back")} title=${t("pet.back")} onClick=${back}><${Icon} name="chevron-left" size=${22} /></button>
	<h2>${title}</h2>
	${children}
</header>`;

function Shop({ s, ask, back }) {
	const [shelf, setShelf] = useState("outfit"),
		level = levelOf(s.xp);
	return html`<${Head} title=${t("pet.shop")} back=${back}><${Coins} n=${s.coins} /><//>
		<div class="pt-tabs" role="group" aria-label=${t("pet.shop")}>
			${SHELVES.map(
				(x) => html`<button key=${x.id} type="button" aria-pressed=${x.id === shelf} onClick=${() => setShelf(x.id)}><${Icon} name=${x.icon} size=${18} /><span>${t(`pet.tab_${x.id}`)}</span></button>`
			)}
		</div>
		<div class="pt-scroll" key=${shelf} tabIndex="0" role="region" aria-label=${t(`pet.tab_${shelf}`)}>
			${SHELVES.find((x) => x.id === shelf).slots.map((slot) => {
				const room = hasRoom(s, slot);
				return html`<section key=${slot}>
					<h3>${t(`pet.${slot}`)}${!room && html`<small>${t("pet.larger_house")}</small>`}</h3>
					<div class="pt-items">
						${ITEMS.filter((x) => x.slot === slot).map((x, i) => {
							const own = s.own.includes(x.id),
								worn = s.on[slot] === x.look,
								locked = !own && level < x.level,
								label = slot === "shelf" ? t(`pet.${x.look}`) : `${t(`pet.${slot}`)} ${i + 1}`,
								price = locked ? t("pet.level", { n: x.level }) : t("pet.n_coins", { n: x.price });
							return html`<button
								key=${x.id}
								type="button"
								class=${`pt-item${worn ? " on" : ""}${locked ? " locked" : !own && s.coins < x.price ? " dear" : ""}`}
								aria-pressed=${own ? worn : undefined}
								aria-label=${own ? label : `${label}, ${price}`}
								title=${slot === "shelf" ? label : undefined}
								onClick=${() => ask(own ? "put" : "buy", x.id)}>
								<${Thumb} id=${x.id} size=${20} of=${Math.max(1, stageOf(s.xp))} />
								${worn
									? html`<span class="pt-worn"><${Icon} name="check" size=${16} />${t("pet.in_use")}</span>`
									: own
										? html`<span>${t("pet.owned")}</span>`
										: locked
											? html`<span><${Icon} name="lock" size=${14} />${price}</span>`
											: html`<${Coins} n=${x.price} />`}
							</button>`;
						})}
					</div>
				</section>`;
			})}
		</div>`;
}

const HELP = [
	["coins", "coin"],
	["level", "star"],
	["needs", "heart"],
	["tree", "plant"],
	["world", "cloud-sun"],
];

const Help = ({ back, name }) => html`<${Head} title=${t("pet.help")} back=${back} />
	<div class="pt-scroll pt-help" tabIndex="0" role="region" aria-label=${t("pet.help")}>
		${HELP.map(
			([key, icon]) => html`<section key=${key}>
				<${Icon} name=${icon} size=${22} />
				<div>
					<h3>${t(`pet.help_${key}`)}</h3>
					${t(`pet.help_${key}_text`, { name })
						.split("\n")
						.map((line) => html`<p>${line}</p>`)}
				</div>
			</section>`
		)}
	</div>`;

function Forecast({ weather, at, back }) {
	const days = daysAhead(weather, at);
	return html`<${Head} title=${weather?.city ?? t("pet.forecast")} back=${back} />
		<div class="pt-scroll pt-weather" tabIndex="0" role="region" aria-label=${t("pet.forecast")}>
			${weather?.temp == null
				? html`<p>${t("pet.no_weather")}</p>`
				: html`<div class="pt-now"><${Icon} name=${weather.icon} size=${44} /><b>${weather.temp}°</b><span>${weather.condition}</span></div>
						<ol>
							${days.map(
								(d) => html`<li key=${d.date}>
									<span>${new Date(`${d.date}T12:00`).toLocaleDateString(locale(), { weekday: "long" })}</span>
									<${Icon} name=${d.icon} size=${22} />
									<b>${d.high}°</b><small>${d.low}°</small>
								</li>`
							)}
						</ol>`}
		</div>`;
}

/**
 * The pet at home. `mode`: "idle" for a screen nobody touches, "lost" while the PC is away, "full" once opened, "tile" for the widget.
 * `edge` answers where the pages are while they come back in: the pet runs in front of them.
 */
export function Face({ mode = "full", awake = true, weather = state.value.weather, edge, top = 0, start = "", opened, onOpen }) {
	const s = usePet(),
		at = now(),
		box = useRef(null),
		scene = useRef(null),
		canvas = useRef(null),
		show = useRef(null);
	const [layout, setLayout] = useState(""),
		[short, setShort] = useState(false),
		[view, setView] = useState(start),
		[said, setSaid] = useState(""),
		[playing, setPlaying] = useState(false),
		[score, setScore] = useState(null);
	const world = outside(weather, at),
		date = new Date(at * 1000),
		name = s.name || "Tappy",
		time = date.toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" }).replace(/[^\d:]/g, ""),
		house = { house: 1, manor: 2 }[s.on.house] ?? 0,
		feel = mood(s),
		level = levelOf(s.xp),
		cares = canCare() && mode !== "idle" && awake,
		panel = canCare() && mode !== "idle" && layout && layout !== "bare",
		wet = ["rain", "storm"].includes(world.sky.kind),
		dry = thirsty(s, at),
		apples = ripe(s, at),
		watch = s.on.shelf === "thermometer" || s.on.shelf === "forecast";

	useLayoutEffect(() => {
		const it = (show.current = stage(canvas.current));
		let seen = true;
		const page = document.documentElement,
			under = () => ("lost" in page.dataset && !box.current.closest(".lost")) || (page.dataset.covered && !box.current.closest(".saver, .lost"));
		const go = () => (seen && !document.hidden && !under() ? it.start() : it.pause());
		const eye = new IntersectionObserver(([e]) => {
			seen = e.isIntersecting;
			go();
		});
		eye.observe(box.current);
		document.addEventListener("visibilitychange", go);
		const covers = new MutationObserver(go);
		covers.observe(page, { attributeFilter: ["data-covered", "data-lost"] });
		return () => {
			it.pause();
			eye.disconnect();
			covers.disconnect();
			document.removeEventListener("visibilitychange", go);
		};
	}, []);

	useLayoutEffect(() => {
		const fit = () => {
			const w = box.current.clientWidth,
				h = box.current.clientHeight - top;
			const small = mode === "idle" || (mode === "tile" && (w < 230 || h < 220));
			setLayout(small ? "bare" : w > h * (mode === "tile" ? 1.45 : 1.1) && w > 440 ? "side" : "stack");
			setShort(h < (mode === "tile" ? 300 : 400));
			const { clientWidth: sw, clientHeight: sh } = scene.current;
			if (!sw || !sh) return;
			show.current.size(sw, sh, Math.min(3, devicePixelRatio || 1), house ? 2 : 1, mode === "tile" && sw < 150);
			tell();
		};
		const watch = new ResizeObserver(fit);
		watch.observe(box.current);
		watch.observe(scene.current);
		fit();
		return () => watch.disconnect();
	}, [top, house, mode]);

	const tell = () =>
		show.current.set({
			...world,
			s,
			level: house,
			mood: feel,
			stage: stageOf(s.xp),
			ripe: apples,
			feast: feastOf(s.born, at),
			music: Boolean(state.value.media?.has && state.value.media.playing),
			sleepy: bedtime(at) && !cares,
			resting: !awake,
			clock: mode === "idle" || mode === "lost" ? time : null,
			real: {
				time: `${date.getHours()}:${date.getMinutes()}`,
				date: date.getDate(),
				moon: Math.round((((at - NEW_MOON) / MONTH) % 1) * 20) / 20,
				temp: world.temp ?? null,
				days: daysAhead(weather, at).map((d) => d.icon),
			},
		});
	useLayoutEffect(tell);

	useEffect(() => {
		if (!edge) return show.current.pull(null);
		stop();
		const r = canvas.current.getBoundingClientRect();
		show.current.pull(() => (edge() * innerWidth - r.left) / r.width);
	}, [edge]);
	useEffect(() => setView(start), [opened]);
	useEffect(() => {
		if (!awake) setView("");
	}, [awake]);
	useEffect(() => {
		if (wet && dry && canCare()) care("rain");
	}, [wet, dry]);
	useEffect(() => {
		if (!said) return;
		const id = setTimeout(() => setSaid(""), 2600);
		return () => clearTimeout(id);
	}, [said]);

	const open = (next) => (mode === "tile" && next !== "feed" && next !== "score" ? onOpen?.(next) : setView(next));
	const ask = (what, arg) => {
		const done = care(what, arg);
		if (done.no) return setSaid(t(`pet.no_${done.no}`, { name }));
		show.current.show(done.level ? "level" : what);
		if (done.level) setSaid(t("pet.level_up", { n: done.level }));
		else if (done.gain && what !== "play") setSaid(t("pet.earned", { n: done.gain }));
	};
	const play = () => {
		if (s.rest < 8) return setSaid(t("pet.no_tired", { name }));
		setView("");
		setPlaying(true);
		scene.current.focus({ preventScroll: true });
		show.current.play((points) => {
			setPlaying(false);
			setScore({ points, best: points > s.best });
			setView("score");
			ask("play", points);
		});
	};
	const stop = () => {
		show.current.stop();
		setPlaying(false);
		setView("");
	};
	const place = (e) => {
		const r = canvas.current.getBoundingClientRect();
		return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
	};
	const press = (e) => {
		if (!cares) return;
		if (playing) return show.current.steer(place(e)[0]);
		if (layout === "bare") return;
		const what = show.current.at(...place(e));
		if (what === "pet") {
			care("pat");
			show.current.show("pat");
		} else if (what === "bowl") setView("feed");
		else if (what === "tree") ask(apples ? "pick" : "water");
		else if (what === "shelf" && watch) open("weather");
	};
	const keys = (e) => {
		const by = { ArrowLeft: -0.12, ArrowRight: 0.12 }[e.key];
		if (playing && by) show.current.nudge(by);
	};
	const picture = `${name}, ${t("pet.level", { n: level })}, ${t(`pet.mood_${feel}`)}`,
		gift = giftReady(s, at),
		back = () => setView("");

	return html`<div ref=${box} class=${`pt pt-${mode}${awake && !edge ? "" : " still"}`} data-layout=${layout} data-short=${short && layout === "side" ? "" : undefined} data-view=${view || (playing ? "play" : "home")} data-noswipe=${mode === "idle" || layout === "bare" ? undefined : ""} style=${{ "--pt-top": `${top}px` }}>
		<div class="pt-scene" ref=${scene} role="img" aria-label=${picture} tabIndex=${playing ? 0 : -1} onKeyDown=${keys} onPointerDown=${press} onPointerMove=${(e) => playing && show.current.steer(place(e)[0])}>
			<canvas ref=${canvas} class="pt-px"></canvas>
			<p class=${`pt-say${said ? " show" : ""}`} role="status">${said}</p>
		</div>
		${mode === "tile" && layout === "bare" && html`<button type="button" class="pt-open" aria-label=${picture} onClick=${() => onOpen?.("")}></button>`}
		${panel &&
		html`<aside class="pt-panel" inert=${!cares || !!edge}>
			${playing
				? html`<div class="pt-end"><p>${t("pet.how_to_play")}</p><button type="button" class="pt-btn" onClick=${stop}>${t("pet.stop")}</button></div>`
				: view === "shop"
					? html`<${Shop} s=${s} ask=${ask} back=${back} />`
					: view === "help"
						? html`<${Help} back=${back} name=${name} />`
						: view === "weather"
							? html`<${Forecast} weather=${weather} at=${at} back=${back} />`
							: view === "feed"
								? html`<${Head} title=${t("pet.feed")} back=${back}><${Coins} n=${s.coins} /><//>
										<div class="pt-foods">
											${FOODS.map(
												(f) => html`<button key=${f.id} type="button" class=${`pt-item${f.price > s.coins ? " dear" : ""}`} onClick=${() => ask("eat", f.id)}>
													<${Thumb} id=${{ cake: "slice" }[f.id] ?? f.id} size=${10} />
													<b>${t(`pet.${f.id}`)}</b>
													${f.price ? html`<${Coins} n=${f.price} />` : html`<span>${t("pet.free")}</span>`}
												</button>`
											)}
										</div>`
								: view === "score"
									? html`<div class="pt-end">
											<b>${t("pet.score", { n: score.points })}</b>
											<p>${score.best ? t("pet.new_record") : t("pet.record", { n: s.best })}</p>
											<div><button type="button" class="pt-btn main" onClick=${play}>${t("pet.again")}</button><button type="button" class="pt-btn" onClick=${back}>${t("pet.close")}</button></div>
										</div>`
									: html`<header class="pt-id">
												<div>
													<h2>${name}</h2>
													<span>${t("pet.level", { n: level })}</span>
													<i class="pt-xp"><b style=${{ transform: `scaleX(${progress(s.xp)})` }}></b></i>
												</div>
												<${Coins} n=${s.coins} />
												<button type="button" class="pt-round" aria-label=${t("pet.help")} title=${t("pet.help")} onClick=${() => open("help")}><${Icon} name="info" size=${22} /></button>
											</header>
											<${Needs} s=${s} />
											<div class="pt-acts">
												<${Act} icon="bowl" tone="food" label=${t("pet.feed")} wanted=${s.food < 35} onClick=${() => setView("feed")} />
												<${Act} icon="gamepad" tone="joy" label=${t("pet.play")} wanted=${s.joy < 35} onClick=${play} off=${s.rest < 8} />
												${apples
													? html`<${Act} icon="plant" tone="tree" label=${t("pet.pick")} wanted onClick=${() => ask("pick")} />`
													: html`<${Act} icon="drop" tone="water" label=${t("pet.water")} wanted=${dry} onClick=${() => ask("water")} off=${!dry} />`}
												<${Act} icon="moon" tone="rest" label=${t("pet.nap")} wanted=${s.rest < 25} onClick=${() => ask("nap")} off=${s.rest > 85} />
												<${Act} icon="store" tone="shop" label=${t("pet.shop")} onClick=${() => open("shop")} />
												<${Act} icon="gift" tone="gift" label=${t("pet.gift")} wanted=${gift} onClick=${() => ask("gift")} off=${!gift} hint=${gift && bigDay(s.born, at) ? "×2" : undefined} />
											</div>`}
		</aside>`}
	</div>`;
}
