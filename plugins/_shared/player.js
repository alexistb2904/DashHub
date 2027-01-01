const { html, hooks, live: state = window.DashHub.state, deck, editing, now, registerWidget, Icon, run, guess, openSheet, t, Empty, widgetFor } = window.DashHub;

const clock = (s) => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.floor(Math.max(0, s) % 60)).padStart(2, "0")}`;

const extras = [];
let override = null;

function positionNow(m) {
  const base = override && override.key === `${m.title}|${m.at}` ? override : { pos: m.pos ?? 0, at: m.at ?? now() };
  const pos = m.playing ? base.pos + (now() - base.at) : base.pos;
  return Math.max(0, m.dur ? Math.min(m.dur, pos) : pos);
}

const pin = (m, pos) => (override = { key: `${m.title}|${m.at}`, pos, at: now() });

// How early the lyrics show on this screen. A screen that shows the pages of another machine has that machine in front of its name.
function leadOf(m) {
  const { all, screens = {} } = state.value.media_lead ?? {};
  const name = deck.value?.layout_key ?? "";
  return screens[name] ?? screens[name.split("/").pop()] ?? all ?? m.offset ?? 0.5;
}

// The player corrects its position by a few hundredths of a second: going back that little would put out a word and light it again.
function forward(seen, m, lead) {
  const pos = positionNow(m) + lead;
  const back = seen.current?.title === m.title && m.playing ? seen.current.pos - pos : 0;
  if (back > 0 && back < 0.35) return seen.current.pos;
  seen.current = { title: m.title, pos };
  return pos;
}

function toggle(w, m, source) {
  if (editing.value) return;
  const done = run(w, source.actions.toggle, source.params?.(w, "toggle"));
  pin(m, positionNow(m));
  const path = source.path?.(w);
  if (path) guess([...path, "playing"], !m.playing, done);
}

function usePosition(m, every = 1000) {
  const [, tick] = hooks.useState(0);
  hooks.useEffect(() => {
    if (!m.playing) return;
    let id = 0;
    const arm = () => {
      id = setTimeout(
        () => {
          if (every >= 1000 || !document.querySelector(".sheet.gone")) tick((n) => n + 1);
          arm();
        },
        every >= 1000 ? (1 - (positionNow(m) % 1)) * 1000 + 15 : every
      );
    };
    arm();
    return () => clearTimeout(id);
  }, [m.playing, m.at, m.title, every]);
  const jump = (target) => {
    pin(m, target);
    tick((n) => n + 1);
  };
  return [positionNow(m), jump];
}

const moreButtons = (m, w, source) => (source.buttons ? (source.buttons(m, w) ?? []) : extras.flatMap((buttons) => buttons(m, w) ?? []));

function Buttons({ w, m, source }) {
  const go = (action, params) => !editing.value && run(w, action, params);
  const button = (name, action, label, cls = "", disabled = false) =>
    html` <button
			class="mp-btn ${cls}"
			aria-label=${label}
			disabled=${disabled}
			onClick=${() => (action === "toggle" ? toggle(w, m, source) : go(source.actions[action], source.params?.(w, action)))}>
			<${Icon} name=${name} size=${cls ? 28 : 24} />
		</button>`;
  const more = moreButtons(m, w, source);
  return html` <div class="mp-ctrl">
		${button("prev", "prev", t("shared.player_previous_track"), "", m.can?.prev === false)}
		${button(m.playing ? "pause" : "play", "toggle", t(m.playing ? "shared.player_pause" : "shared.player_play"), "mp-main")}
		${button("next", "next", t("shared.player_next_track"), "", m.can?.next === false)}
		${
      more.length > 0 &&
      html` <span class="mp-more">
			${more.map(
        (b) =>
          html` <button
						class=${`mp-btn mp-extra${b.active ? " on" : ""}`}
						aria-label=${b.label}
						aria-pressed=${b.onClick ? undefined : !!b.active}
						data-badge=${b.badge}
						disabled=${!!b.disabled}
						onClick=${() => {
              if (b.onClick) return !editing.value && b.onClick();
              const done = go(b.action, b.params);
              if (done && b.path) guess(b.path, !b.active, done);
            }}>
						<${Icon} name=${b.icon} size=${20} />
					</button>`
      )}
		</span>`
    }
	</div>`;
}

function Seek({ w, m, source, pos, jump }) {
  const [scrub, setScrub] = hooks.useState(null);
  const shown = scrub ?? pos;
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * (m.dur || 0);
  };
  const release = (e) => {
    if (scrub === null) return;
    const target = at(e);
    jump(target);
    setScrub(null);
    run(w, source.actions.seek, { ...source.params?.(w, "seek"), pos: target });
  };
  return html` <div
		class="mp-seek"
		data-noswipe
		role="slider"
		aria-label=${t("shared.player_position")}
		aria-valuemin="0"
		aria-valuemax=${Math.round(m.dur || 0)}
		aria-valuenow=${Math.round(shown)}
		onPointerDown=${(e) => {
      if (editing.value) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      setScrub(at(e));
    }}
		onPointerMove=${(e) => scrub !== null && setScrub(at(e))}
		onPointerUp=${release}
		onPointerCancel=${() => setScrub(null)}>
		<span class="mp-time">${clock(shown)}</span>
		<span class="mp-track"><span class="mp-fill" style=${{ width: `${m.dur ? Math.min(100, (shown / m.dur) * 100) : 0}%` }} /></span>
		<span class="mp-time">${clock(m.dur || 0)}</span>
	</div>`;
}

function Art({ src, onClick, label, over }) {
  const img = html`<img
		referrerpolicy="no-referrer"
		class="mp-art"
		alt=""
		src=${src}
		onError=${(e) => (e.currentTarget.style.visibility = "hidden")}
		onLoad=${(e) => (e.currentTarget.style.visibility = "")} />`;
  return onClick ? html`<button class="mp-artbtn" aria-label=${label} onClick=${onClick}>${img}${over}</button>` : img;
}

function Info({ m, w, source }) {
  const meta = source?.details?.(m, w) ?? [];
  return html` <div class="mp-info">
		<span class="mp-title" data-fit="0.8">${m.title || t("shared.player_untitled")}</span>
		<span class="mp-artist" data-fit="0.8">${m.artist}</span>
		${meta.length > 0 && html`<span class="mp-meta">${meta.map((x, i) => html`${i > 0 && " · "}<span>${x}</span>`)}</span>`}
	</div>`;
}

const LOOKING = { lines: [], loading: true };
const lookups = new Map();

function lookUp(key, url) {
  const known = lookups.get(key);
  if (known) return known;
  const look = { data: null };
  look.done = fetch(url)
    .then((r) => r.json())
    .catch(() => ({ lines: [], synced: false }))
    .then((data) => {
      look.data = data;
      if (!data.lines?.length && lookups.get(key) === look) lookups.delete(key);
      return data;
    });
  lookups.set(key, look);
  if (lookups.size > 8) lookups.delete(lookups.keys().next().value);
  return look;
}

function useLyrics(m, url, dynamic) {
  // The catalogue shows a made-up track, which no service has lyrics for: its example brings them.
  // The length is left out: it changes before the title does, and two players round the same song differently.
  const key = m.has && url && !m.lyrics ? JSON.stringify([m.title, (m.artist || "").split(",")[0], dynamic, state.value.media_sites]) : "";
  const [shown, show] = hooks.useState({});
  hooks.useEffect(() => {
    if (!key) return;
    let alive = true;
    lookUp(key, url).done.then((data) => alive && show({ key, data }));
    return () => (alive = false);
  }, [key]);
  if (m.lyrics) return m.lyrics;
  // Read at once, so a tile that comes back does not say again that it is looking.
  return (shown.key === key ? shown.data : lookups.get(key)?.data) ?? LOOKING;
}

function Credit({ c }) {
  if (!c) return null;
  const link = (url, text) => html`<a href=${url} target="_blank" rel="noopener noreferrer">${text}</a>`;
  return html` <div class="ly-credit">
		${link(c.url, t("shared.lyrics_from", { name: c.name }))}${c.by && html` · ${link(c.by_url, t("shared.lyrics_submitted_by", { name: c.by }))}`}
	</div>`;
}

function Lines({ m, source, style, colors, hideCredit, hole, children }) {
  const Dynamic = window.DashHub.dynamicLyrics;
  const dynamic = style === "dynamic" && Boolean(Dynamic);
  const lead = leadOf(m);
  const url = source.lyrics?.(m);
  const data = useLyrics(m, dynamic && url ? url + (url.includes("?") ? "&" : "?") + "style=dynamic" : url, dynamic);
  const credit = hideCredit ? null : data.credit;
  if (dynamic && data.synced && data.lines.length) {
    const track = (m.title || "") + "|" + (m.artist || "");
    const local = state.value.media;
    const withAudio =
      source.localAudio && local?.playing && local.title === m.title && (local.artist || "") === (m.artist || "") && Math.abs(positionNow(local) - positionNow(m)) < 2.5;
    return html`<${Dynamic}
			data=${data}
			position=${() => positionNow(m) + lead}
			playing=${m.playing}
			withAudio=${withAudio}
			track=${track}
			whole=${Boolean(m.whole)}
			colors=${colors}
			hole=${hole}
			credit=${html`<${Credit} c=${credit} />`} />`;
  }
  if (children) return children;
  return html`<${ClassicLines} m=${m} data=${data} style=${style} early=${lead} credit=${credit} />`;
}

// Once the screen saver has faded in, the deck behind it is fully transparent.
const underSaver = (el) => {
  const pages = document.documentElement.dataset.covered && el?.closest(".pages");
  return Boolean(pages) && getComputedStyle(pages).opacity === "0";
};

function ClassicLines({ m, data: given, style, early, credit }) {
  // The note of the introduction, or no line would be lit before the first one.
  const data = hooks.useMemo(() => (given.synced && given.lines[0]?.[0] > 2 ? { ...given, lines: [[0, ""], ...given.lines] } : given), [given]);
  const box = hooks.useRef(null);
  const inner = hooks.useRef(null);
  const [, tick] = hooks.useState(0);
  let current = -1;
  const lead = early + (data.words ? 0 : 0.3);
  const seen = hooks.useRef(null);
  const pos = forward(seen, m, lead);
  if (data.synced) for (let i = 0; i < data.lines.length; i++) if (data.lines[i][0] <= pos) current = i;
  const next = data.synced ? data.lines[current + 1]?.[0] : undefined;
  hooks.useEffect(() => {
    if (!m.playing || next === undefined) return;
    let frame = 0,
      timer = 0;
    // A closed sheet keeps its place in the song without asking for frames, each one makes the browser draw the whole page.
    const again = () => (box.current?.closest(".sheet.gone, .page.away") || underSaver(box.current) ? check() : (frame = requestAnimationFrame(check)));
    // Capped at 100 ms, because a seek made on another tile moves the position without telling this one.
    const check = () => {
      const at = positionNow(m) + lead;
      if (at >= next) tick((n) => n + 1);
      else timer = setTimeout(again, Math.min(100, (next - at) * 1000));
    };
    check();
    return () => (cancelAnimationFrame(frame), clearTimeout(timer));
  }, [next, lead, m.at, m.playing, m.title]);
  hooks.useEffect(() => {
    const line = inner.current?.children[Math.max(0, current)];
    if (!data.synced || !line || !box.current) return;
    inner.current.style.transform = `translateY(${box.current.clientHeight / 2 - line.offsetTop - line.offsetHeight / 2}px)`;
  }, [current, data.key, data.synced, style]);
  // With "whole line" on, a line that comes without word timing is shown lit at once instead of with guessed timings.
  const whole = Boolean(m.whole) && current >= 0 && !data.lines[current]?.[2]?.length;
  const sung = hooks.useMemo(() => (data.synced && current >= 0 && !whole ? karaoke(data.lines, current) : null), [data.key, data.synced, current, whole]);
  if (data.loading) return html`<${Empty} icon="music" title=${t("shared.lyrics_looking")} />`;
  if (!data.lines.length) return html`<${Empty} icon="music" title=${t("shared.lyrics_none")} hint=${t("shared.lyrics_none_hint")} />`;
  return html` <div class=${`ly s-${style || "fill"}${data.synced ? " synced" : ""}`} ref=${box}>
			<div class="ly-inner" ref=${inner}>
				${data.lines.map((line, i) =>
          i === current && sung
            ? html`<${Words} key=${i} m=${m} line=${sung} early=${early} />`
            : html`<p key=${i} class=${`${i === current ? "now" : i < current ? "past" : ""}${line[3] ? " alt" : ""}`}>${line[1] ? backing(line[1]) : "♪"}</p>`
        )}
			</div>
		</div>
		<${Credit} c=${credit} />`;
}

// Background vocals are usually written in parentheses: "(Oh, baby)".
const backing = (text) => text.split(/(\([^)]*\)?)/).map((part, i) => (i % 2 ? html`<span class="bg">${part}</span>` : part));

function backingWords(words) {
  let depth = 0;
  return words.map((word) => {
    const text = word[2];
    const background = word[3] || depth > 0 || text.includes("(");
    depth = Math.max(0, depth + (text.split("(").length - 1) - (text.split(")").length - 1));
    return background ? [word[0], word[1], text, 1] : word;
  });
}

function karaoke(lines, i) {
  const [start, text, words] = lines[i];
  if (words?.length) return [start, text, backingWords(words), ...lines[i].slice(3)];
  const parts = String(text || "")
    .split(/\s+/)
    .filter(Boolean);
  if (!parts.length) return null;
  const letters = parts.reduce((n, w) => n + w.length, 0);
  const gap = (lines[i + 1]?.[0] ?? start + 6) - start;
  const span = Math.max(0.6, Math.min(gap * 0.85, 0.5 + letters * 0.075));
  let at = start;
  const timed = parts.map((w) => {
    const d = (span * w.length) / letters;
    const word = [at, at + d, `${w} `];
    at += d;
    return word;
  });
  return [start, text, backingWords(timed), ...lines[i].slice(3)];
}

function Words({ m, line, early }) {
  const ref = hooks.useRef(null);
  const seen = hooks.useRef(null);
  hooks.useEffect(() => {
    let frame = 0,
      timer = 0,
      painted = -Infinity;
    const lit = [];
    const spread = new Map();
    const words = ref.current?.querySelectorAll(".w") ?? [];
    const track = ref.current?.closest(".track");
    const sheet = ref.current?.closest(".sheet");
    const page = ref.current?.closest(".page");
    const again = () => (frame = requestAnimationFrame(paint));
    const paint = (stamp = 0) => {
      const runs = m.playing && !sheet?.classList.contains("gone");
      // A page out of sight keeps the time without asking for frames.
      if (runs && page?.classList.contains("away")) return void (timer = setTimeout(paint, 100));
      // About 60 a second also on a faster screen: each one draws the words again, and a word fills up too slowly to show more.
      if (stamp - painted < (track?.classList.contains("moving") ? 100 : document.documentElement.dataset.graphics === "performance" ? 30 : 14)) return runs && again();
      const pos = forward(seen, m, early);
      if (runs) {
        const sung = line[2].some(([start, end]) => start <= pos && pos < end);
        if (underSaver(page)) timer = setTimeout(() => paint(performance.now()), 100);
        else if (sung && (!sheet || sheet.classList.contains("show"))) again();
        else timer = setTimeout(again, Math.min(100, ...line[2].map(([start]) => (start > pos ? (start - pos) * 1000 : 100))));
      }
      painted = stamp;
      const groups = new Map();
      line[2].forEach(([start, end], i) => {
        const p = Math.round((pos >= end ? 1 : pos <= start ? 0 : (pos - start) / Math.max(0.05, end - start)) * 200) / 200;
        if (!words[i]) return;
        const group = words[i].parentNode;
        groups.set(group, (groups.get(group) ?? 0) + p * Math.max(0, Math.min(end - start, 3) - 0.4) * 0.06);
        if (lit[i] === p) return;
        lit[i] = p;
        const el = words[i];
        el.style.setProperty("--ly-fill", p);
        el.style.setProperty("--ly-glow", end - start >= 1 ? Math.sin(p * Math.PI).toFixed(3) : 0);
        el.classList.toggle("on", p > 0);
        el.classList.toggle("cur", p > 0 && p < 1);
      });
      groups.forEach((value, group) => {
        const em = `${value.toFixed(3)}em`;
        if (spread.get(group) !== em) group.style.setProperty("--ly-spread", em);
        spread.set(group, em);
      });
    };
    paint();
    const wake = () => (cancelAnimationFrame(frame), clearTimeout(timer), paint());
    sheet?.addEventListener("wake", wake);
    return () => (cancelAnimationFrame(frame), clearTimeout(timer), sheet?.removeEventListener("wake", wake));
  }, [line, m.at, m.playing, m.title, early]);
  const groups = [];
  line[2].forEach(([, , text], i) => (i === 0 || /\s$/.test(line[2][i - 1][2]) ? groups.push([i]) : groups.at(-1).push(i)));
  const word = ([, , text, background]) => html`<span class=${`w${background ? " bg" : ""}`}>${text.trimEnd()}</span>`;
  return html` <p class=${`now words${line[3] ? " alt" : ""}`} ref=${ref} style=${placement(line[0])}>
		${groups.map((g) => html`<span class="wg">${g.map((i) => word(line[2][i]))}</span>${" "}`)}
	</p>`;
}

function placement(start) {
  const random = (k) => {
    const x = Math.sin((start + 1) * (12.9898 + k * 78.233)) * 43758.5453;
    return x - Math.floor(x);
  };
  return {
    "--ly-align": ["left", "center", "right"][Math.floor(random(1) * 3)],
    "--ly-lift": `${(random(3) - 0.5).toFixed(2)}em`,
  };
}

function Nothing({ source, big, w }) {
  const own = source.empty?.(w);
  if (own) return own;
  return html`<${Empty} icon="music" title=${t("shared.player_nothing_playing")} hint=${source.hint?.(big)} />${source.badge && html`<${source.badge} w=${w} />`}`;
}

function Panels({ w, m, source, panel }) {
  const [open, setOpen] = hooks.useState(panel || "lyrics");
  const panels = [{ id: "lyrics", icon: "type", label: t("shared.player_lyrics") }, ...source.panels];
  const current = panels.find((p) => p.id === open) ?? panels[0];
  return html` <div class="ps-main">
		<div class="ps-tabs" role="tablist">
			${panels.map(
        (p) => html` <button
					key=${p.id}
					role="tab"
					class=${`ps-tab${p === current ? " on" : ""}`}
					aria-selected=${p === current}
					onClick=${() => setOpen(p.id)}>
					<${Icon} name=${p.icon} size=${20} /><span>${p.label}</span>
				</button>`
      )}
		</div>
		<div class="ps-panel">${current.id === "lyrics" ? html`<${Lines} m=${m} source=${source} style=${w.style} colors=${w.lyricsColors} hideCredit=${w.hideCredit} />` : html`<${current.render} w=${w} m=${m} />`}</div>
	</div>`;
}

function PlayerSheet({ w, source, panel }) {
  const m = source.read(w) ?? {};
  const [pos, jump] = usePosition(m, 250);
  if (!m.has) return html`<${Nothing} source=${source} big w=${w} />`;
  const immersive = w.immersive !== false;
  const level = source.volume?.(m, w);
  const volume = level?.level == null ? null : { control: level.control };
  return html` <div class=${`ps${volume ? " with-volume" : ""}${immersive ? " immersive" : ""}${source.id ? ` src-${source.id}` : ""}`}>
		${immersive && html`<img class="ps-bg" referrerpolicy="no-referrer" src=${source.art(m, w)} alt="" />`}
		<div class="ps-side">
			<${Art} src=${source.art(m, w)} />
			<${Info} m=${m} w=${w} source=${source} />
			<${Buttons} w=${w} m=${m} source=${source} />
			<${Seek} w=${w} m=${m} source=${source} pos=${pos} jump=${jump} />
		</div>
		${source.badge && html`<${source.badge} w=${w} m=${m} />`}
		${panel && source.panels?.length ? html`<${Panels} w=${w} m=${m} source=${source} panel=${panel} />` : html`<${Lines} m=${m} source=${source} style=${w.style} colors=${w.lyricsColors} hideCredit=${w.hideCredit} />`}
		${
      volume &&
      html`<div class="ps-volume">
			<${widgetFor("slider")} popup w=${{ ...w, ...volume, label: t("shared.home_volume"), icon: "volume", direction: "v", design: "fill", swipePages: false, showValue: false, w: 1, h: 4 }} />
		</div>`
    }
	</div>`;
}

function Player({ w, source }) {
  const m = source.read(w) ?? {};
  const [pos, jump] = usePosition(m);
  if (!m.has) return html`<${Nothing} source=${source} w=${w} />`;
  const design = source.design?.(w) ?? (w.design || "ambient");
  const tap = w.expand === false ? () => toggle(w, m, source) : () => openSheet(PlayerSheet, { w, source });
  const progress = w.seek !== false && design !== "minimal" && design !== "art" && m.can?.seek !== false;
  const seek = progress && design !== "ring";
  const at = progress && m.dur ? Math.min(1, pos / m.dur).toFixed(4) : 0;
  return html` <div class=${`mp d-${design}${seek ? "" : " no-seek"}${m.playing ? " playing" : ""}${moreButtons(m, w, source).length ? " has-more" : ""}${source.id ? ` src-${source.id}` : ""}`} style=${design === "ring" || design === "cassette" ? { "--at": at } : undefined}>
		${design === "ambient" && html`<img class="mp-bg" alt="" referrerpolicy="no-referrer" src=${source.art(m, w)} onError=${(e) => (e.currentTarget.style.visibility = "hidden")} />`}
		${
      design !== "bar" &&
      html`<${Art} src=${source.art(m, w)} onClick=${tap} label=${t(w.expand === false ? "shared.player_play_or_pause" : "shared.player_open_full_screen")}
			over=${design === "cassette" && html`<span class="mp-tape"><i /><i /></span>`} />`
    }
		${design !== "art" && html`<${Info} m=${m} w=${w} source=${source} />`} ${design !== "minimal" && design !== "art" && html`<${Buttons} w=${w} m=${m} source=${source} />`}
		${seek && html`<${Seek} w=${w} m=${m} source=${source} pos=${pos} jump=${jump} />`}
		${source.badge && html`<${source.badge} w=${w} m=${m} />`}
	</div>`;
}

function Lyrics({ w, source }) {
  const m = source.read(w) ?? {};
  if (!m.has) return html`<${Empty} icon="music" title=${t("shared.lyrics_soon")} hint=${t("shared.lyrics_soon_hint")} />`;
  return html`<${Lines} m=${m} source=${source} style=${w?.style} colors=${w?.lyricsColors} hideCredit=${w?.hideCredit} />`;
}

window.DashHub.player = {
  Lines,
  extend: (buttons) => extras.push(buttons),
  sheet: (w, source, panel) => openSheet(PlayerSheet, { w, source, panel }),
  register: (type, source) => registerWidget(type, ({ w }) => html`<${Player} w=${w} source=${source} />`),
  registerLyrics: (type, source) => registerWidget(type, ({ w }) => html`<${Lyrics} w=${w} source=${source} />`),
};
