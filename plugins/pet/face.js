import { thumb } from "./art.js";
import { canCare, care, onChange, pet, showing } from "./care.js";
import {
  bigDay,
  drowsy,
  feastOf,
  floorsOf,
  FOODS,
  giftOf,
  giftReady,
  GOAL_COINS,
  goalsOf,
  GROWN,
  GUESTS,
  guestOf,
  hasRoom,
  isSecret,
  ITEMS,
  levelOf,
  mood,
  progress,
  ripe,
  SHELVES,
  stageOf,
  thirsty,
} from "./game.js";
import { stage } from "./stage.js";

const { Icon, html, hooks, live: state, locale, now, t } = window.DashHub;
const { useEffect, useLayoutEffect, useMemo, useRef, useState } = hooks;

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
  useEffect(() => onChange(() => draw((n) => n + 1)), []);
  // Reading it draws this again every 20 seconds, for the needs and the time.
  void state.value;
  return pet();
}

const Coins = ({ n }) => html`<span class="pt-coins"><i aria-hidden="true"></i>${n.toLocaleString(locale())}</span>`;
const percent = (n) => new Intl.NumberFormat(locale(), { style: "percent" }).format(Math.round(n) / 100);

/** A need and what fills it, in one button. */
const Care = ({
  tone,
  icon,
  label,
  need,
  value,
  wanted,
  off,
  onClick,
}) => html`<button type="button" class=${`pt-care ${tone}${wanted ? " wanted" : ""}`} aria-label=${label} aria-disabled=${off || undefined} title=${`${need}: ${percent(value)}`} onClick=${onClick}>
	<${Icon} name=${icon} size=${22} />
	<span>${label}</span>
	<i><b style=${{ transform: `scaleX(${value / 100})` }}></b></i>
</button>`;

const Go = ({ icon, label, note, tone = "", onClick }) => html`<button type="button" class=${`pt-go ${tone}`} aria-label=${label} title=${label} onClick=${onClick}>
	<${Icon} name=${icon} size=${22} />
	<span>${label}</span>
	${note && html`<small>${note}</small>`}
</button>`;

const Head = ({ title, back, children }) => html`<header class="pt-head">
	<button type="button" class="pt-round" aria-label=${t("pet.back")} title=${t("pet.back")} onClick=${back}><${Icon} name="chevron-left" size=${22} /></button>
	<h2>${title}</h2>
	${children}
</header>`;

const REAL = ["thermometer", "forecast", "turntable"];

/** One kind of item of the shop. It is only drawn again when something it shows changes, not each time the PC sends its state. */
function Slot({ slot, s, ask }) {
  const level = levelOf(s.xp),
    room = hasRoom(s, slot),
    stage = Math.max(1, stageOf(s.xp)),
    latest = useRef(ask);
  latest.current = ask;
  return useMemo(
    () => html`<section>
			<h3>${t(`pet.${slot}`)}${!room && html`<small>${t(slot === "branch" ? "pet.larger_tree" : "pet.larger_house")}</small>`}</h3>
			<div class="pt-items">
				${ITEMS.filter((x) => x.slot === slot).map((x, i) => {
          const own = s.own.includes(x.id),
            worn = s.on[slot] === x.look,
            locked = !own && level < x.level,
            secret = isSecret(s, x),
            label = secret ? t("pet.secret") : REAL.includes(x.look) ? t(`pet.${x.look}`) : `${t(`pet.${slot}`)} ${i + 1}`,
            price = locked ? t("pet.level", { n: x.level }) : t("pet.n_coins", { n: x.price });
          return html`<button
						key=${x.id}
						type="button"
						class=${`pt-item${worn ? " on" : ""}${secret ? " secret" : locked ? " locked" : !own && s.coins < x.price ? " dear" : ""}`}
						aria-pressed=${own ? worn : undefined}
						aria-label=${own ? label : `${label}, ${price}`}
						title=${secret || REAL.includes(x.look) ? label : undefined}
						onClick=${() => latest.current(own ? "put" : "buy", x.id)}>
						<${Thumb} id=${secret ? "mystery" : x.id} size=${20} of=${stage} />
						${
              worn
                ? html`<span class="pt-worn"><${Icon} name="check" size=${16} />${t("pet.in_use")}</span>`
                : own
                  ? html`<span>${t("pet.owned")}</span>`
                  : locked
                    ? html`<span><${Icon} name="lock" size=${14} />${price}</span>`
                    : html`<${Coins} n=${x.price} />`
            }
					</button>`;
        })}
			</div>
		</section>`,
    [slot, level, room, stage, s.coins, s.on[slot], String(s.own), locale()]
  );
}

function Shop({ s, ask, back }) {
  const [shelf, setShelf] = useState("outfit"),
    [built, setBuilt] = useState({});
  // One slot at a time, after each picture: first the open shelf, then the others, which wait hidden so that a tab opens at once.
  useEffect(() => {
    const next = [SHELVES.find((x) => x.id === shelf), ...SHELVES].find((x) => (built[x.id] ?? 0) < x.slots.length);
    if (!next) return;
    const id = setTimeout(() => setBuilt({ ...built, [next.id]: (built[next.id] ?? 0) + 1 }));
    return () => clearTimeout(id);
  }, [shelf, built]);
  return html`<${Head} title=${t("pet.shop")} back=${back}><${Coins} n=${s.coins} /><//>
		<div class="pt-tabs" role="group" aria-label=${t("pet.shop")}>
			${SHELVES.map(
        (x) =>
          html`<button key=${x.id} type="button" aria-pressed=${x.id === shelf} onClick=${() => setShelf(x.id)}><${Icon} name=${x.icon} size=${18} /><span>${t(`pet.tab_${x.id}`)}</span></button>`
      )}
		</div>
		${SHELVES.map(
      (x) => html`<div key=${x.id} class="pt-scroll" hidden=${x.id !== shelf} tabIndex="0" role="region" aria-label=${t(`pet.tab_${x.id}`)}>
				${x.slots.slice(0, built[x.id] ?? 0).map((slot) => html`<${Slot} key=${slot} slot=${slot} s=${s} ask=${ask} />`)}
			</div>`
    )}`;
}

const Album = ({ s, back }) => html`<${Head} title=${t("pet.album")} back=${back}><span class="pt-count">${s.met?.length ?? 0} / ${GUESTS.length}</span><//>
	<div class="pt-scroll" tabIndex="0" role="region" aria-label=${t("pet.album")}>
		<p class="pt-note">${t("pet.album_text", { name: s.name || "Dashy" })}</p>
		<ul class="pt-items">
			${GUESTS.map((x) => {
        const met = s.met?.includes(x.id);
        return html`<li key=${x.id} class=${`pt-item${met ? "" : " secret"}`}>
					<${Thumb} id=${met ? x.id : "mystery"} size=${16} />
					<span>${met ? t(`pet.guest_${x.id}`) : html`<span class="pt-sr">${t("pet.not_met")}</span>${x.icons.map((icon) => html`<${Icon} key=${icon} name=${icon} size=${18} />`)}`}</span>
				</li>`;
      })}
		</ul>
	</div>`;

const Goals = ({ s, at, back }) => html`<${Head} title=${t("pet.goals")} back=${back}><${Coins} n=${s.coins} /><//>
	<div class="pt-scroll" tabIndex="0" role="region" aria-label=${t("pet.goals")}>
		<p class="pt-note">${t("pet.goals_text")}</p>
		<ul class="pt-goals">
			${goalsOf(s, at).map(
        (x) => html`<li key=${x.id} class=${x.done === x.n ? "done" : ""}>
					<${Icon} name=${x.done === x.n ? "check" : x.icon} size=${22} />
					<b>${t(`pet.goal_${x.id}`, { n: x.n })}</b>
					${x.done === x.n ? html`<span>${t("pet.done")}</span>` : html`<${Coins} n=${GOAL_COINS} />`}
					<i role="progressbar" aria-label=${t(`pet.goal_${x.id}`, { n: x.n })} aria-valuemin="0" aria-valuemax=${x.n} aria-valuenow=${x.done}><b style=${{ transform: `scaleX(${x.done / x.n})` }}></b></i>
				</li>`
      )}
		</ul>
	</div>`;

const HELP = [
  ["coins", "coin"],
  ["level", "star"],
  ["needs", "heart"],
  ["tree", "plant"],
  ["guests", "eye"],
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
			${
        weather?.temp == null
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
						</ol>`
      }
		</div>`;
}

const SHEETS = ["shop", "album", "goals", "help", "weather"];

/**
 * The pet at home. Its controls are in the ground of the scene, and a longer page opens beside it. `mode`: "idle" for a screen nobody touches, "lost" while the PC is away, "full" once opened, "tile" for the widget.
 * `edge` answers where the pages are while they come back in: the pet runs in front of them.
 * `time` and `cards` are what the screensaver shows too: the time goes in the sky, the cards in the ground, where each keeps its place while it is empty.
 */
export function Face({ mode = "full", awake = true, weather = state.value.weather, edge, top = 0, start = "", opened, onOpen, close, time: clock = mode === "lost", cards = [] }) {
  const s = usePet(),
    at = now(),
    box = useRef(null),
    scene = useRef(null),
    canvas = useRef(null),
    show = useRef(null),
    panel = useRef(null),
    latest = useRef(null);
  const [layout, setLayout] = useState(""),
    [dock, setDock] = useState(""),
    [view, setView] = useState(start),
    [said, setSaid] = useState(""),
    [playing, setPlaying] = useState(false),
    [score, setScore] = useState(null),
    [runs, setRuns] = useState(false);
  const world = outside(weather, at),
    date = new Date(at * 1000),
    name = s.name || "Dashy",
    time = date.toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" }).replace(/[^\d:]/g, ""),
    house = floorsOf(s),
    guest = guestOf(s, { ...world.sky, season: world.season }, at),
    feel = mood(s),
    level = levelOf(s.xp),
    cares = canCare() && mode !== "idle" && awake,
    rests = mode === "lost" && !awake && !edge,
    shown = canCare() && mode !== "idle" && layout && layout !== "bare" && !rests,
    sheet = SHEETS.includes(view),
    music = mode !== "lost" && awake && Boolean(state.value.media?.has && state.value.media.playing),
    wet = ["rain", "storm"].includes(world.sky.kind),
    dry = thirsty(s, at),
    apples = ripe(s, at),
    watch = s.on.shelf === "thermometer" || s.on.shelf === "forecast";

  useLayoutEffect(() => {
    const it = (show.current = stage(canvas.current));
    let seen = true;
    const page = document.documentElement,
      layer = box.current.closest(".track > .page, .sheet"),
      under = () =>
        layer?.matches("[inert], [aria-hidden=true]") ||
        ("lost" in page.dataset && !box.current.closest(".lost")) ||
        (page.dataset.covered && !box.current.closest(".saver, .lost"));
    let on = false;
    const go = () => {
      const was = on;
      on = seen && !document.hidden && !under();
      if (mode === "lost" && on !== was) showing(on);
      on ? it.start() : it.pause();
      setRuns(on);
    };
    const eye = new IntersectionObserver(([e]) => {
      seen = e.isIntersecting;
      go();
    });
    eye.observe(box.current);
    document.addEventListener("visibilitychange", go);
    const covers = new MutationObserver(go);
    covers.observe(page, { attributeFilter: ["data-covered", "data-lost"] });
    if (layer) covers.observe(layer, { attributeFilter: ["inert", "aria-hidden"] });
    return () => {
      it.pause();
      if (mode === "lost") showing(false);
      eye.disconnect();
      covers.disconnect();
      document.removeEventListener("visibilitychange", go);
    };
  }, []);

  useLayoutEffect(() => {
    const fit = () => {
      const w = box.current.clientWidth,
        h = box.current.clientHeight;
      const small = mode === "idle" || (mode === "tile" && (w < 230 || h < 200));
      setLayout(small ? "bare" : w > h * 1.1 && w > 440 ? "side" : "stack");
      const lies = mode === "tile" || h < 460;
      setDock(mode === "tile" && w < 560 ? (w < 380 ? "mini" : "icons") : w >= 960 && h >= 460 ? "row" : lies && w >= 560 ? (w < 760 ? "low tight" : "low") : "stack");
      const { clientWidth: sw, clientHeight: sh } = scene.current,
        low = panel.current && !sheet ? panel.current.offsetHeight : 0;
      if (!sw || !sh) return;
      box.current.style.setProperty("--pt-dock", `${low}px`);
      show.current.size(sw, sh, Math.min(3, devicePixelRatio || 1), mode === "tile" && sw < 150, { s, dock: low, top: rests ? 0 : top });
      latest.current();
    };
    const watch = new ResizeObserver(fit);
    for (const el of [box, scene, panel]) if (el.current) watch.observe(el.current);
    fit();
    return () => watch.disconnect();
  }, [top, house, mode, s.on.under, s.on.top, sheet, rests, Boolean(shown), cards.length]);

  const tell = () =>
    show.current.set({
      ...world,
      s,
      level: house,
      mood: feel,
      stage: stageOf(s.xp),
      ripe: apples,
      feast: feastOf(s.born, at),
      music,
      guest,
      sleepy: drowsy(s, at, mode === "lost" && !cares),
      resting: !awake,
      clock: clock ? time : null,
      real: {
        time: `${date.getHours()}:${date.getMinutes()}`,
        date: date.getDate(),
        moon: Math.round((((at - NEW_MOON) / MONTH) % 1) * 20) / 20,
        temp: world.temp ?? null,
        days: daysAhead(weather, at).map((d) => d.icon),
      },
    });
  latest.current = tell;
  useLayoutEffect(tell);

  useEffect(() => {
    if (!edge) return show.current.pull(null);
    stop();
    const r = canvas.current.getBoundingClientRect();
    show.current.pull(() => (edge() * innerWidth - r.left) / r.width);
  }, [edge]);
  useEffect(() => {
    stop();
    setView(start);
  }, [opened]);
  useEffect(() => {
    if (!awake) setView("");
  }, [awake]);
  useEffect(() => (music && runs ? window.DashHub.hearSound?.((values) => show.current.hear(values)) : undefined), [music, runs]);
  useEffect(() => {
    if (wet && dry && canCare()) care("rain");
  }, [wet, dry]);
  useEffect(() => {
    if (!said) return;
    const id = setTimeout(() => setSaid(""), 2600);
    return () => clearTimeout(id);
  }, [said]);

  const open = (next) => (mode === "tile" && SHEETS.includes(next) ? onOpen?.(next) : setView(next));
  const ask = (what, arg) => {
    const done = care(what, arg);
    if (done.no) return setSaid(t(`pet.no_${done.no}`, { name }));
    tellDone(done, what, arg);
  };
  const tellDone = (done, what, arg) => {
    show.current.show(done.level ? "level" : done.goal ? "goal" : what);
    if (done.level) setSaid(t(ITEMS.some((x) => x.level === done.level) ? "pet.level_new" : "pet.level_up", { n: done.level }));
    else if (done.goal) setSaid(t("pet.goal_done", { n: done.gain }));
    else if (what === "greet") setSaid(guest.new ? t("pet.met", { guest: t(`pet.guest_${arg}`), n: done.gain }) : t("pet.earned", { n: done.gain }));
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
    const spot = place(e),
      what = show.current.at(...spot);
    if (what === "pet") {
      const done = care("pat");
      if (done.goal || done.level) return tellDone(done);
      show.current.show("pat");
    } else if (what === "guest") ask("greet", guest.id);
    else if (what === "bowl") setView("feed");
    else if (what === "bed") ask("nap");
    else if (what === "tree") ask(apples ? "pick" : "water");
    else if (what === "shelf" && watch) open("weather");
    else show.current.touch(what, ...spot);
  };
  const keys = (e) => {
    const by = { ArrowLeft: -0.12, ArrowRight: 0.12 }[e.key];
    if (playing && by) show.current.nudge(by);
  };
  const picture = `${name}, ${t("pet.level", { n: level })}, ${t(`pet.mood_${feel}`)}`,
    gift = giftReady(s, at),
    back = () => (start && close ? close() : setView(""));

  const goals = goalsOf(s, at),
    title = t("pet.level", { n: level });
  const page = playing
    ? html`<div class="pt-end"><p>${t("pet.how_to_play")}</p><button type="button" class="pt-btn" onClick=${stop}>${t("pet.stop")}</button></div>`
    : view === "shop"
      ? html`<${Shop} s=${s} ask=${ask} back=${back} />`
      : view === "album"
        ? html`<${Album} s=${s} back=${back} />`
        : view === "goals"
          ? html`<${Goals} s=${s} at=${at} back=${back} />`
          : view === "help"
            ? html`<${Help} back=${back} name=${name} />`
            : view === "weather"
              ? html`<${Forecast} weather=${weather} at=${at} back=${back} />`
              : view === "feed"
                ? html`<div class="pt-foods">
										<button type="button" class="pt-round" aria-label=${t("pet.back")} title=${t("pet.back")} onClick=${back}><${Icon} name="chevron-left" size=${22} /></button>
										${FOODS.map(
                      (f) => html`<button key=${f.id} type="button" class=${`pt-food${f.price > s.coins ? " dear" : ""}`} onClick=${() => ask("eat", f.id)}>
												<${Thumb} id=${{ cake: "slice" }[f.id] ?? f.id} size=${10} />
												<b>${t(`pet.${f.id}`)}</b>
												${f.price ? html`<${Coins} n=${f.price} />` : html`<span>${t("pet.free")}</span>`}
											</button>`
                    )}
									</div>`
                : view === "score"
                  ? html`<div class="pt-end">
											<p><b>${t("pet.score", { n: score.points })}</b> ${score.best ? t("pet.new_record") : t("pet.record", { n: s.best })}</p>
											<button type="button" class="pt-btn main" onClick=${play}>${t("pet.again")}</button>
											<button type="button" class="pt-btn" onClick=${back}>${t("pet.close")}</button>
										</div>`
                  : html`<header class="pt-id">
												<div>
													<h2>${name}</h2>
													<span>${title}</span>
													<i class="pt-xp"><b style=${{ transform: `scaleX(${progress(s.xp)})` }}></b></i>
												</div>
												<${Coins} n=${s.coins} />
												<button type="button" class="pt-round" aria-label=${t("pet.help")} title=${t("pet.help")} onClick=${() => open("help")}><${Icon} name="info" size=${22} /></button>
											</header>
											<div class="pt-cares">
												<${Care} tone="food" icon="bowl" label=${t("pet.feed")} need=${t("pet.food")} value=${s.food} wanted=${s.food < 35} onClick=${() => setView("feed")} />
												<${Care} tone="joy" icon="gamepad" label=${t("pet.play")} need=${t("pet.joy")} value=${s.joy} wanted=${s.joy < 35} off=${s.rest < 8} onClick=${play} />
												<${Care} tone="rest" icon="moon" label=${t("pet.nap")} need=${t("pet.rest")} value=${s.rest} wanted=${s.rest < 25} off=${s.rest > 85} onClick=${() => ask("nap")} />
												<${Care} tone=${apples ? "tree" : "water"} icon=${apples ? "plant" : "drop"} label=${t(apples ? "pet.pick" : "pet.water")} need=${t("pet.help_tree")} value=${(s.tree / GROWN) * 100} wanted=${apples || dry} off=${!apples && !dry} onClick=${() => ask(apples ? "pick" : "water")} />
											</div>
											<nav class="pt-gos">
												${gift && html`<${Go} icon="gift" tone="gift" label=${t("pet.gift")} note=${bigDay(s.born, at) ? "×2" : undefined} onClick=${() => ask("gift")} />`}
												<${Go} icon="store" label=${t("pet.shop")} onClick=${() => open("shop")} />
												<${Go} icon="target" label=${t("pet.goals")} note=${`${goals.filter((x) => x.done === x.n).length}/${goals.length}`} onClick=${() => open("goals")} />
												<${Go} icon="album" label=${t("pet.album")} onClick=${() => open("album")} />
											</nav>`;

  return html`<div ref=${box} class=${`pt pt-${mode}${awake && !edge ? "" : " still"}`} data-layout=${layout} data-dock=${dock} data-sheet=${sheet && shown ? "" : undefined} data-rests=${rests ? "" : undefined} data-view=${view || (playing ? "play" : "home")} data-noswipe=${mode === "idle" || layout === "bare" ? undefined : ""} style=${{ "--pt-top": `${top}px` }}>
		<div class="pt-scene" ref=${scene} role="img" aria-label=${picture} tabIndex=${playing ? 0 : -1} onKeyDown=${keys} onPointerDown=${press} onPointerMove=${(e) => playing && show.current.steer(place(e)[0])}>
			<canvas ref=${canvas} class="pt-px"></canvas>
			<p class=${`pt-say${said ? " show" : ""}`} role="status">${said}</p>
		</div>
		${mode === "tile" && layout === "bare" && html`<button type="button" class="pt-open" aria-label=${picture} onClick=${() => onOpen?.("")}></button>`}
		${shown && html`<aside ref=${panel} class=${sheet ? "pt-sheet" : "pt-dock"} inert=${!cares || !!edge}>${page}</aside>`}
		${mode === "idle" && cards.length > 0 && html`<aside ref=${panel} class="pt-dock pt-cards">${cards.map((card, i) => html`<div key=${i}>${card}</div>`)}</aside>`}
	</div>`;
}
