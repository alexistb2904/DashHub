const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Icon, Key, Empty, openSheet, closeSheet, t, locale, editing, useCoverGrid, now } = window.DashHub;

const games = () => state.value.games;
const BRANDS = ["steam", "epic", "gog", "xbox", "heroic", "lutris", "riot", "battlenet", "ea", "ubisoft", "amazon", "itch", "rockstar"];
const brand = (source, other) => (BRANDS.includes(source) ? source : other);
const cover = (id, v) => `/p/games/cover?id=${encodeURIComponent(id)}${v ? `&v=${v}` : ""}`;
const day = (ts) => new Date(ts * 1000).toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });
const FEATURES = { solo: "user", multi: "group", coop: "user-add", crossplay: "devices", achievements: "trophy", cloud: "cloud", controller: "gamepad", vr: "eye" };
const lang = () => locale().split("-")[0];
const clockNow = () => now() || Date.now() / 1000;
const DAY = 86400;

function useTick(on, ms = 1000) {
  const [, setTick] = hooks.useState(0);
  hooks.useEffect(() => {
    if (!on) return;
    const id = setInterval(() => setTick((n) => n + 1), ms);
    return () => clearInterval(id);
  }, [on, ms]);
}

function relative(seconds) {
  const rtf = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
  const sign = Math.sign(seconds) || 1,
    abs = Math.abs(seconds);
  if (abs < 3600) return rtf.format(sign * Math.max(1, Math.round(abs / 60)), "minute");
  if (abs < DAY) return rtf.format(sign * Math.round(abs / 3600), "hour");
  return rtf.format(sign * Math.round(abs / DAY), "day");
}

const ago = (ts) => (clockNow() - ts < 7 * DAY ? relative(ts - clockNow()) : day(ts));

const clock = (seconds) => {
  const s = Math.max(0, Math.floor(seconds)),
    h = Math.floor(s / 3600),
    m = Math.floor(s / 60) % 60,
    pad = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
};

function Cover({ game, cls, src, fallback }) {
  return html`
    <span class=${`steam-cover ${game.fit === "logo" ? "logo" : ""} ${cls ?? ""}`} aria-hidden="true">
      ${game.fit === "logo" && html`<span class="steam-cover-mark">${(game.name || "?").slice(0, 1).toUpperCase()}</span>`}
      <span class="steam-cover-name" data-fit="0.6">${game.name}</span>
      <img src=${src ?? cover(game.id, game.art)} alt="" loading="lazy" decoding="async"
        onError=${(e) => {
          const img = e.currentTarget;
          if (fallback && !img.dataset.fallback) {
            img.dataset.fallback = "1";
            img.src = fallback;
          } else img.remove();
        }}
        onLoad=${(e) => {
          const img = e.currentTarget;
          img.parentElement?.classList.add("art");
          if (game.fit === "logo") img.parentElement?.classList.toggle("logo", img.naturalHeight < img.naturalWidth * 1.2);
        }} />
    </span>`;
}

// A program shows its own icon. The letter stays when Windows, macOS or Linux has none for it.
function AppIcon({ game }) {
  const [tries, setTries] = hooks.useState(0);
  // A web link has no icon on the PC: its picture from the store, when there is one, then its letter.
  const src = [game.fit === "logo" && `${cover(game.id, game.art)}&icon=1`, cover(game.id, game.art)].filter(Boolean)[tries];
  return html`
    <span class="steam-app" aria-hidden="true">
      <span class="steam-app-mark">${(game.name || "?").slice(0, 1).toUpperCase()}</span>
      ${
        game.icon
          ? html`<${Icon} name=${game.icon} size=${64} />`
          : src && html`<img src=${src} alt="" loading="lazy" decoding="async" draggable="false" onError=${() => setTries((n) => n + 1)} />`
      }
    </span>`;
}

const launch = (w, game) => !editing.value && run(w, "games.launch", { game: game.id });

function useDetails(url) {
  const [page, setPage] = hooks.useState({});
  hooks.useEffect(() => {
    setPage({});
    if (!url) return;
    const abort = new AbortController();
    fetch(url, { signal: abort.signal })
      .then((r) => (r.ok ? r.json() : {}))
      .then(
        (p) => setPage(p ?? {}),
        () => {}
      );
    return () => abort.abort();
  }, [url]);
  return page;
}

// The cover drawn at 8×12 and stretched gives a soft blur: a CSS blur on a layer this large breaks in WebKitGTK.
function Backdrop({ src, cls = "steam-backdrop" }) {
  const canvas = hooks.useRef(null);
  hooks.useEffect(() => {
    const img = new Image();
    img.onload = () => canvas.current?.getContext("2d").drawImage(img, 0, 0, 8, 12);
    img.src = src;
  }, [src]);
  return html`<canvas class=${cls} width="8" height="12" ref=${canvas} aria-hidden="true" />`;
}

const playtime = (m) => (m < 60 ? t("games.n_minutes", { n: m }) : t("games.n_hours", { n: (m / 60).toLocaleString(locale(), { maximumFractionDigits: m < 600 ? 1 : 0 }) }));

function Stat({ icon, label, value, children }) {
  return html`
    <li class="steam-stat">
      <${Icon} name=${icon} size=${22} />
      <span><small>${label}</small><b>${value}</b>${children}</span>
    </li>`;
}

function Achievements({ a }) {
  return html`
    <section class="steam-ach">
      <h3>${t("games.achievements")} <span>${a.done}/${a.total}</span></h3>
      <ul>
        ${a.list.map(
          (x, i) => html`
          <li key=${i} class=${x.done ? "" : "locked"}>
            ${x.image ? html`<img src=${x.image} alt="" loading="lazy" referrerpolicy="no-referrer" onError=${(e) => e.currentTarget.remove()} />` : html`<${Icon} name="trophy" size=${26} />`}
            <span><b data-fit="0.8">${x.name}</b><small>${x.text}</small></span>
          </li>`
        )}
      </ul>
    </section>`;
}

// The sheet a library game and a free game share: what changes is the main button, the stats and the other buttons.
function SheetLayout({ backdrop, art, title, main, stats, actions, page }) {
  const ach = page.achievements;
  const meta = [page.released && t("games.released_on", { date: page.released }), page.developer && t("games.by_developer", { name: page.developer })].filter(Boolean);
  const rating = page.rating?.value > 0 ? page.rating : null;
  const features = (page.features ?? []).filter((f) => Object.hasOwn(FEATURES, f));
  const more = actions.filter(Boolean);
  return html`
    <div class="sheet-body steam-game">
      ${backdrop}
      <div class="steam-side">
        ${art}
        ${main}
        <ul class="steam-stats">${stats}</ul>
      </div>
      <div class="steam-game-text">
        <h2 class="sheet-title">${title}</h2>
        ${more.length > 0 && html`<div class="steam-actions">${more}</div>`}
        <div class="steam-about">
          ${
            (page.stars > 0 || page.note) &&
            html`
            <section class="steam-mine" aria-label=${t("games.your_note")}>
              ${
                page.stars > 0 &&
                html`
                <span class="steam-stars" role="img" aria-label=${t("games.your_rating", { n: page.stars })}>
                  ${[1, 2, 3, 4, 5].map((n) => html`<i key=${n} class=${n <= page.stars ? "on" : ""}><${Icon} name=${n <= page.stars ? "star-fill" : "star"} size=${18} /></i>`)}
                </span>`
              }
              ${page.note && html`<p>${page.note}</p>`}
            </section>`
          }
          ${
            (page.score || rating || page.age || page.genres?.length > 0) &&
            html`
            <ul class="steam-tags">
              ${page.score && html`<li class="steam-score">Metacritic ${page.score}</li>`}
              ${
                rating &&
                html`
                <li class="steam-rating">
                  <${Icon} name="star" size=${16} /><b>${rating.value.toLocaleString(locale(), { maximumFractionDigits: 1 })}</b>/${rating.scale}
                  ${rating.count > 0 && html`<span> · ${t("games.n_ratings", { n: rating.count.toLocaleString(locale(), { notation: "compact", maximumFractionDigits: 1 }) })}</span>`}
                </li>`
              }
              ${page.age && html`<li class="steam-age">${page.age}</li>`}
              ${(page.genres ?? []).map((g) => html`<li key=${g}>${g}</li>`)}
            </ul>`
          }
          ${meta.length > 0 && html`<p class="steam-meta">${meta.join(" · ")}</p>`}
          ${
            features.length > 0 &&
            html`
            <ul class="steam-features" aria-label=${t("games.features")}>
              ${features.map((f) => html`<li key=${f}><${Icon} name=${FEATURES[f]} size=${18} />${t(`games.feature_${f}`)}</li>`)}
            </ul>`
          }
          ${page.text && html`<p>${page.text}</p>`}
          ${page.text && page.source === "wikipedia" && html`<p class="steam-credit">${t("games.from_wikipedia")}</p>`}
          ${
            page.shots?.length > 0 &&
            html`
            <div class="steam-shots" role="group" aria-label=${t("games.screenshots")}>
              ${page.shots.map(
                (src) => html`
                <img key=${src} src=${src} alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onError=${(e) => e.currentTarget.remove()} />`
              )}
            </div>`
          }
          ${ach?.list.length > 0 && html`<${Achievements} a=${ach} />`}
        </div>
      </div>
    </div>`;
}

function GameSheet({ w, id, close }) {
  const s = games() ?? {};
  const page = useDetails(`/p/games/details?${new URLSearchParams({ id, lang: lang() })}`);
  const game = (state.value.games_library ?? []).find((g) => g.id === id);
  if (!game) return html`<div class="sheet-body"><h2 class="sheet-title">${t("games.no_longer_installed")}</h2></div>`;
  const running = s.running_id === game.id;
  const ach = page.achievements;
  const act = (name) => !editing.value && run(w, name, { game: game.id });
  return html`
    <${SheetLayout} page=${page} title=${game.name}
      backdrop=${html`<${Backdrop} key=${`b${game.id}`} src=${cover(game.id, game.art)} />`}
      art=${html`<${Cover} key=${game.id} game=${game} cls="steam-game-cover" />`}
      main=${
        running
          ? html`<${Key} class="steam-play steam-stop" label=${t("games.hold_to_stop")} onPress=${() => {}} onHold=${() => act("games.stop")}>
            <${Icon} name="stop" size=${26} />${t("games.hold_to_stop")}<//>`
          : html`<button class="steam-play" onClick=${() => {
              launch(w, game);
              (close ?? closeSheet)();
            }}>
            <${Icon} name="play" size=${26} />${t(game.source === "custom" ? "games.start" : "games.play")}
          </button>`
      }
      stats=${html`
        <${Stat} icon="history" label=${t("games.last_played")}
          value=${running ? t("games.playing_now") : game.last ? day(game.last) : t("games.never_played")} />
        ${game.minutes > 0 && html`<${Stat} icon="clock" label=${t("games.play_time")} value=${playtime(game.minutes)} />`}
        ${
          ach &&
          html`
          <${Stat} icon="trophy" label=${t("games.achievements")} value=${`${ach.done}/${ach.total}`}>
            <i class="steam-progress"><i style=${{ width: `${(ach.done / ach.total) * 100}%` }} /></i>
          <//>`
        }
        ${game.source && html`<${Stat} icon=${brand(game.source, "layers")} label=${t("games.source")} value=${t(`games.source_${game.source}`)} />`}
        ${game.size > 0 && html`<${Stat} icon="download" label=${t("games.size")} value=${t("games.n_gb", { n: game.size.toLocaleString(locale()) })} />`}
        ${game.state !== "ready" && html`<${Stat} icon="download" label=${t(`games.game_${game.state}`)} value=${game.progress != null ? `${Math.round(game.progress * 100)}%` : "…"} />`}`}
      actions=${[
        game.folder && html`<button class="steam-more" onClick=${() => act("games.folder")}><${Icon} name="folder" size=${22} />${t("games.open_folder")}</button>`,
        game.store && html`<button class="steam-more" onClick=${() => act("games.store")}><${Icon} name="store" size=${22} />${t("games.store_page")}</button>`,
      ]} />`;
}

const when = (ms) => new Date(ms).toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function FreeSheet({ w, item, close }) {
  const l = lang();
  const page = useDetails(`/p/games/free_details?${new URLSearchParams({ index: item.i, lang: l })}`);
  useTick(true, 60000);
  const at = clockNow() * 1000,
    edge = Date.parse(item.live ? item.end : item.start);
  const art = `/p/games/cover?free=${item.i}&lang=${l}`;
  return html`
    <${SheetLayout} page=${page} title=${item.title}
      backdrop=${html`<${Backdrop} key=${`f${item.i}`} src=${art} />`}
      art=${html`<${Cover} key=${`f${item.i}`} game=${{ id: "", name: item.title }} src=${`${art}&tall=1`} fallback=${art} cls="steam-game-cover" />`}
      main=${
        item.page &&
        html`
        <button class="steam-play" onClick=${() => {
          if (editing.value) return;
          run(w, "games.free_game", { index: item.i, lang: l });
          (close ?? closeSheet)();
        }}>
          <${Icon} name="store" size=${26} />${t("games.open_in_store")}
        </button>`
      }
      stats=${html`
        ${
          edge > 0 &&
          html`
          <${Stat} icon="gift" label=${t(item.live ? "games.free_until" : "games.free_from")} value=${when(edge)}>
            <span class="steam-stat-sub">${relative((edge - at) / 1000)}</span>
          <//>`
        }
        ${item.worth && html`<${Stat} icon="coin" label=${t("games.usual_price")} value=${item.worth} />`}
        <${Stat} icon="epic" label=${t("games.source")} value=${t("games.source_epic")} />`}
      actions=${[]} />`;
}

const KEEP = {
  new: (g) => !g.last && !g.minutes,
  recent: (g, at) => g.last && at - g.last < 14 * DAY,
  forgotten: (g, at) => g.last && at - g.last >= 90 * DAY,
};

// The same filter and order as arrange in launchers.py, which the Stream Deck keys use.
function arrange(list, show, order) {
  const at = clockNow();
  const keep = !show ? null : Object.hasOwn(KEEP, show) ? KEEP[show] : (g) => (g.features ?? []).includes(show);
  const out = keep ? list.filter((g) => keep(g, at)) : [...list];
  if (order === "name")
    return out.sort((a, b) => {
      const x = a.name.toLowerCase(),
        y = b.name.toLowerCase();
      return x < y ? -1 : x > y ? 1 : 0;
    });
  if (order === "playtime") return out.sort((a, b) => (b.minutes || 0) - (a.minutes || 0));
  if (order === "size") return out.sort((a, b) => (b.size || 0) - (a.size || 0));
  return out;
}

// The same choice as games_of in plugin.py: the libraries a widget names, all of them when it names none.
function pick(w) {
  const all = state.value.games_library ?? [];
  const programsOnly = w.type === "games.programs";
  if (!programsOnly && !w.mine) {
    const picked = new Set((w.games ?? []).map((g) => String(g.value ?? g)));
    return arrange(
      all.filter((g) => (!picked.size || picked.has(String(g.id))) && (!w.launcher || g.source === w.launcher)),
      w.show,
      w.order
    );
  }
  const chosen = new Set((w.libraries ?? []).map(String));
  const shown = new Set(),
    order = [];
  for (const lib of state.value.games_libraries ?? []) {
    if (chosen.size && !chosen.has(lib.id)) continue;
    const own = new Set(lib.programs),
      hidden = new Set(lib.hidden);
    order.push(...lib.programs);
    for (const g of all) if (!hidden.has(g.id) && (own.has(g.id) || (!programsOnly && lib.sources.includes(g.source)))) shown.add(g.id);
  }
  const mine = all.filter((g) => shown.has(g.id));
  return programsOnly ? mine.sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id)) : arrange(mine, w.show, w.order);
}

// The host reuses the open sheet component, so each opening gets its own key and starts fresh.
let opened = 0;
const Fresh = ({ view: View, n, ...props }) => html`<${View} key=${n} ...${props} />`;
const fresh = (view, props) => openSheet(Fresh, { ...props, view, n: ++opened });

const draw = (pool, last) => {
  const from = pool.length > 1 ? pool.filter((g) => g.id !== last) : pool;
  return from[Math.floor(Math.random() * from.length)];
};

// A random pick only proposes a game: it starts once the person says yes, and only once.
function PickSheet({ w, pool, close }) {
  const [game, setGame] = hooks.useState(() => draw(pool));
  const [going, setGoing] = hooks.useState(false);
  const fired = hooks.useRef(false);
  const shut = close ?? closeSheet;
  if (!game) {
    return html`
      <div class="sheet-body steam-pick">
        <div class="steam-pick-empty">
          <${Icon} name="gamepad" size=${34} />
          <b>${t("games.no_game_to_pick")}</b>
        </div>
      </div>`;
  }
  const yes = () => {
    if (fired.current || editing.value) return;
    fired.current = true;
    setGoing(true);
    run(w, "games.launch", { game: game.id });
    shut();
  };
  const custom = game.source === "custom";
  return html`
    <div class="sheet-body steam-pick">
      <${Backdrop} key=${`p${game.id}`} src=${cover(game.id, game.art)} />
      <div class="steam-pick-card" key=${game.id}>
        <${Cover} game=${game} cls="steam-pick-cover" />
      </div>
      <div class="steam-pick-text" aria-live="polite">
        <h2 class="sheet-title">${t(custom ? "games.start_this" : "games.play_this", { name: game.name })}</h2>
        <p>
          ${game.source && html`<span><${Icon} name=${brand(game.source, "layers")} size=${16} />${t(`games.source_${game.source}`)}</span>`}
          <span><${Icon} name="history" size=${16} />${game.last ? day(game.last) : t("games.never_played")}</span>
          ${game.minutes > 0 && html`<span><${Icon} name="clock" size=${16} />${playtime(game.minutes)}</span>`}
        </p>
      </div>
      <div class="steam-pick-actions">
        <button class="steam-play" onClick=${yes} disabled=${going}><${Icon} name="play" size=${26} />${t("games.yes_play")}</button>
        ${
          pool.length > 1 &&
          html`
          <button class="steam-more" onClick=${() => setGame(draw(pool, game.id))} disabled=${going}><${Icon} name="refresh" size=${22} />${t("games.discover_again")}</button>`
        }
        <button class="steam-more" onClick=${shut} disabled=${going}><${Icon} name="x" size=${22} />${t("games.no_thanks")}</button>
      </div>
    </div>`;
}

const ready = (list, programs) => list.filter((g) => g.state === "ready" && (programs || g.source !== "custom"));
const propose = (w, pool) => !editing.value && fresh(PickSheet, { w, pool });

function Library({ w }) {
  const s = games();
  const [menu, setMenu] = hooks.useState(false);
  const programs = w.type === "games.programs";
  // The catalogue lists the apps of a page that is not on a screen yet.
  const shown = (w.apps ?? pick(w)).slice(0, Math.max(1, Number(w.count) || 12));
  const dock = programs && w.layout === "dock";
  // Posters the user gave to programs keep their tall cards.
  const icons = programs && (dock || shown.every((g) => g.fit === "logo"));
  const [grid, fit] = useCoverGrid(shown.length, {
    ...(icons ? { ratio: 1, min: 40, ideal: 64, cover: ".steam-app" } : { ratio: 1.5, min: 72, ideal: 120, cover: ".steam-cover" }),
    scroll: w.layout === "shelf" ? "horizontal" : "vertical",
  });
  if (!s) return html`<${Empty} icon="gamepad" title=${t("games.is_off")} hint=${t("games.turn_it_on_in_extensions")} />`;
  if (programs && !shown.length) return html`<${Empty} icon="app" title=${t("games.no_programs_yet")} hint=${t("games.add_programs_in_settings")} />`;
  if (w.mine && !shown.length) return html`<${Empty} icon="gamepad" title=${t("games.nothing_in_these_libraries")} hint=${t("games.add_games_in_settings")} />`;
  if (!shown.length)
    return html`<${Empty} icon=${brand(w.launcher, "gamepad")} title=${w.launcher ? t("games.none_from", { name: t(`games.source_${w.launcher}`) }) : t("games.no_games_installed")} />`;
  const tap = (g) => {
    if (editing.value || w.tap === "none") return;
    if (w.tap === "launch") launch(w, g);
    else openSheet(GameSheet, { w, id: g.id });
  };
  const pool = ready(shown, programs);
  const shuffle = () => {
    if (editing.value) return;
    if (programs) propose(w, pool);
    else setMenu(!menu);
  };
  const cls = `${dock ? "steam-dock" : `steam-grid${icons ? " icons" : ""}`}${w.names ? " names" : ""}`;
  // A dock with more apps than it can show scrolls under the finger instead of changing the page.
  const scrolls = (el) => el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1;
  const handlers = dock
    ? {
        onPointerDown: (e) => e.currentTarget.toggleAttribute("data-noswipe", scrolls(e.currentTarget)),
        onWheel: (e) => {
          if (!e.deltaX) e.currentTarget.scrollLeft += e.deltaY;
        },
      }
    : {};
  return html`
    <div class=${cls} ref=${dock ? null : grid} style=${dock ? { "--n": shown.length } : fit} ...${handlers} role="group" aria-label=${t(programs ? "games.program_library" : "games.library")}>
      ${shown.map(
        (g) => html`
        <button key=${g.id} class=${`steam-card${s.running_id === g.id ? " on" : ""}`} aria-label=${g.name} title=${icons ? g.name : undefined}
          aria-disabled=${w.tap === "none"} onClick=${() => tap(g)}>
          <${icons ? AppIcon : Cover} game=${g} />
          ${
            g.state !== "ready" &&
            html`
            <span class="steam-badge" title=${t(`games.game_${g.state}`)}><${Icon} name="download" size=${14} /></span>
            ${g.progress != null && html`<span class="steam-bar"><i style=${{ width: `${g.progress * 100}%` }} /></span>`}`
          }
          ${w.names && html`<span class="steam-card-name" data-fit="0.8">${g.name}</span>`}
        </button>`
      )}
    </div>
    ${
      w.shuffle &&
      (!programs || pool.length > 1) &&
      html`
      <button class="steam-shuffle" aria-label=${t("games.pick_for_me")} title=${t("games.pick_for_me")} aria-expanded=${programs ? undefined : menu}
        onClick=${shuffle}>
        <${Icon} name="shuffle" size=${22} />
      </button>`
    }
    ${
      menu &&
      html`
      <button class="steam-shuffle-veil" tabindex="-1" aria-hidden="true" onClick=${() => setMenu(false)} />
      <div class="steam-shuffle-menu" role="menu" onKeyDown=${(e) => e.key === "Escape" && setMenu(false)}>
        ${
          pool.length > 1 &&
          html`
          <button role="menuitem" onClick=${() => {
            setMenu(false);
            propose(w, pool);
          }}><${Icon} name="gamepad" size=${22} />${t("games.from_library")}</button>`
        }
        <button role="menuitem" onClick=${() => {
          setMenu(false);
          fresh(DiscoverSheet, { w });
        }}><${Icon} name="steam" size=${22} />${t("games.on_steam")}</button>
      </div>`
    }`;
}

function Avatar({ f }) {
  return html`
    <span class=${`steam-avatar ${f.state}`} aria-hidden="true">
      <span>${(f.name || "?").slice(0, 1).toUpperCase()}</span>
      ${f.avatar && html`<img src=${`/p/steam/avatar?id=${f.id}`} alt="" loading="lazy" onError=${(e) => e.currentTarget.remove()} />`}
    </span>`;
}

function Friends({ w }) {
  const s = state.value.steam;
  if (!s) return html`<${Empty} icon="group" title=${t("steam.steam_is_off")} hint=${t("steam.turn_it_on_in_extensions")} />`;
  if (!s.api) return html`<${Empty} icon="group" title=${t("steam.friends_need_a_key")} hint=${t("steam.see_extensions")} />`;
  if (!s.connected) return html`<${Empty} icon="group" title=${t("steam.friends_unavailable")} hint=${t("steam.see_extensions")} />`;
  const all = state.value.steam_friends ?? [];
  const shown = w.offline ? all : all.filter((f) => f.state !== "offline");
  if (!shown.length) return html`<${Empty} icon="group" title=${t("steam.no_friends_online")} />`;
  return html`
    <div class="steam-friends">
      <h3 class="steam-friends-title">${t("steam.n_online", { n: s.friends_online })}</h3>
      <ul>
        ${shown.map(
          (f) => html`
          <li key=${f.id} class=${`steam-friend ${f.state}`}>
            <${Avatar} f=${f} />
            <span class="steam-friend-text">
              <b>${f.name}</b>
              <small data-fit="0.8">${f.game ?? t(`steam.state_${f.state}`)}</small>
            </span>
          </li>`
        )}
      </ul>
    </div>`;
}

// ── Continue ────────────────────────────────────────────────

function Continue({ w }) {
  const s = games();
  if (!s) return html`<${Empty} icon="play" title=${t("games.is_off")} hint=${t("games.turn_it_on_in_extensions")} />`;
  const list = (state.value.games_library ?? []).filter((g) => !w.launcher || g.source === w.launcher);
  const game = list.find((g) => g.id === s.running_id) ?? list.find((g) => g.last > 0);
  if (!game) return html`<${Empty} icon="play" title=${t("games.nothing_played_yet")} hint=${t("games.continue_hint")} />`;
  return html`<${ContinueCard} key=${game.id} w=${w} game=${game} running=${s.running_id === game.id} since=${s.running_since} />`;
}

// The game's logo over its wide art, as launchers show it, and its name until a logo loads or when it has none.
function Title({ game }) {
  const [logo, setLogo] = hooks.useState("wait");
  return html`
    ${
      logo !== "none" &&
      html`
      <img class=${`steam-continue-logo${logo === "wait" ? " wait" : ""}`} src=${`${cover(game.id, game.art)}&logo=1`} alt=${game.name} decoding="async"
        onLoad=${() => setLogo("shown")} onError=${() => setLogo("none")} />`
    }
    ${logo !== "shown" && html`<b>${game.name}</b>`}`;
}

function ContinueCard({ w, game, running, since }) {
  const [art, setArt] = hooks.useState(true);
  useTick(running && since > 0);
  const open = () => !editing.value && openSheet(GameSheet, { w, id: game.id });
  return html`
    <div class=${`steam-continue${art ? "" : " no-art"}${running ? " on" : ""}`}>
      ${
        art
          ? html`<img class="steam-continue-art" src=${`${cover(game.id, game.art)}&wide=1`} alt="" decoding="async" onError=${() => setArt(false)} />`
          : html`<${Backdrop} src=${cover(game.id, game.art)} cls="steam-continue-blur" /><${Cover} game=${game} cls="steam-continue-cover" />`
      }
      <button class="steam-continue-open" aria-label=${game.name} onClick=${open} />
      <div class="steam-continue-text">
        <small>${running ? t("games.playing_now") : `${t("games.last_played")} · ${ago(game.last)}`}</small>
        <${Title} key=${`${game.id}${game.art ?? ""}`} game=${game} />
        <span class="steam-continue-meta">
          ${running && since > 0 && html`<span class="steam-continue-session">${t("games.this_session", { time: clock(clockNow() - since) })}</span>`}
          ${game.minutes > 0 && html`<span>${t("games.in_total", { time: playtime(game.minutes) })}</span>`}
        </span>
      </div>
      ${
        running
          ? html`<${Key} class="steam-continue-play stop" label=${t("games.hold_to_stop")} onPress=${open} onHold=${() => run(w, "games.stop", { game: game.id })}>
            <${Icon} name="stop" size=${26} /><span>${t("games.hold_to_stop")}</span><//>`
          : html`<button class="steam-continue-play" onClick=${() => !editing.value && launch(w, game)} aria-label=${t(game.source === "custom" ? "games.start" : "games.play")}>
            <${Icon} name="play" size=${26} /><span>${t(game.source === "custom" ? "games.start" : "games.play")}</span>
          </button>`
      }
    </div>`;
}

// ── Free games ──────────────────────────────────────────────

function useFree() {
  const [list, setList] = hooks.useState(null);
  hooks.useEffect(() => {
    let abort;
    const load = () => {
      abort?.abort();
      abort = new AbortController();
      fetch(`/p/games/free?lang=${lang()}`, { signal: abort.signal })
        .then((r) => (r.ok ? r.json() : []))
        .then(
          (l) => setList(Array.isArray(l) ? l : []),
          (e) => e.name !== "AbortError" && setList([])
        );
    };
    load();
    const id = setInterval(load, 30 * 60 * 1000);
    return () => {
      clearInterval(id);
      abort?.abort();
    };
  }, []);
  return list;
}

// Picks the columns and the art (Epic's wide or tall picture) whose cells come closest to the picture's own shape.
function useFreeGrid(n) {
  const ref = hooks.useRef(null);
  const [size, setSize] = hooks.useState(null);
  hooks.useEffect(() => {
    const seen = new ResizeObserver(([e]) => setSize([e.contentRect.width, e.contentRect.height]));
    seen.observe(ref.current);
    return () => seen.disconnect();
  }, []);
  if (!size || !n || !size[1]) return [ref, false, null];
  let best = null;
  for (const [tall, ratio] of [
    [false, 16 / 9],
    [true, 3 / 4],
  ]) {
    for (let cols = 1; cols <= n; cols++) {
      const rows = Math.ceil(n / cols);
      const score = Math.abs(Math.log(size[0] / cols / (size[1] / rows) / ratio)) + (rows * cols - n) * 0.35;
      if (!best || score < best.score) best = { score, tall, cols, rows };
    }
  }
  return [ref, best.tall, { gridTemplateColumns: `repeat(${best.cols}, 1fr)`, gridTemplateRows: `repeat(${best.rows}, minmax(84px, 1fr))` }];
}

function Free({ w }) {
  const list = useFree();
  useTick(true, 60000);
  const at = clockNow() * 1000;
  const items = (list ?? []).map((g, i) => ({ ...g, i, live: g.when === "now" || Date.parse(g.start) <= at })).filter((g) => !(Date.parse(g.end) <= at) && (w.next || g.live));
  const [box, tall, style] = useFreeGrid(items.length);
  return html`
    <div class="steam-free" ref=${box} style=${style}>
      ${list && !items.length && html`<${Empty} icon="gift" title=${t("games.no_free_games")} hint=${t("games.no_free_games_hint")} />`}
      ${items.map(
        (g) => html`
        <button key=${`${g.i}${tall}`} class=${`steam-free-card${g.live ? "" : " next"}`}
          onClick=${() => !editing.value && openSheet(FreeSheet, { w, item: g })}>
          <img src=${`/p/games/cover?free=${g.i}&lang=${lang()}${tall ? "&tall=1" : ""}`} alt="" loading="lazy" decoding="async" onError=${(e) => e.currentTarget.remove()} />
          <span class=${`steam-free-tag${g.live ? "" : " next"}`}>${t(g.live ? "games.free_now" : "games.free_next")}</span>
          <span class="steam-free-text">
            <b>${g.title}</b>
            <small>${
              g.live
                ? g.end && t("games.free_ends", { when: relative((Date.parse(g.end) - at) / 1000) })
                : g.start && t("games.free_starts", { when: relative((Date.parse(g.start) - at) / 1000) })
            }</small>
          </span>
        </button>`
      )}
    </div>`;
}

// ── Stats ───────────────────────────────────────────────────

function Disk({ d }) {
  const share = (gb) => `${Math.max(0, Math.min(100, (gb / d.total_gb) * 100))}%`;
  const other = Math.max(0, d.total_gb - d.free_gb - d.games_gb);
  const gb = (n) => Math.round(n).toLocaleString(locale());
  return html`
    <li class="steam-disk">
      <span class="steam-disk-head"><b>${d.drive.replace(/[\\/]+$/, "") || d.drive}</b><small>${t("games.disk_free", { n: gb(d.free_gb) })}</small></span>
      <span class="steam-disk-bar" role="img" aria-label=${`${t("games.disk_games", { n: gb(d.games_gb) })}, ${t("games.disk_free", { n: gb(d.free_gb) })}`}>
        <i class="games" style=${{ width: share(d.games_gb) }} /><i style=${{ width: share(other) }} />
      </span>
      <small class="steam-disk-games">${t("games.disk_games", { n: gb(d.games_gb) })}</small>
    </li>`;
}

function Stats({ w }) {
  if (!games()) return html`<${Empty} icon="pie-chart" title=${t("games.is_off")} hint=${t("games.turn_it_on_in_extensions")} />`;
  const list = (state.value.games_library ?? []).filter((g) => g.source !== "custom" && (!w.launcher || g.source === w.launcher));
  if (!list.length)
    return html`<${Empty} icon=${brand(w.launcher, "pie-chart")} title=${w.launcher ? t("games.none_from", { name: t(`games.source_${w.launcher}`) }) : t("games.no_games_installed")} />`;
  const minutes = list.reduce((sum, g) => sum + (g.minutes || 0), 0);
  const top = list
    .filter((g) => g.minutes > 0)
    .sort((a, b) => b.minutes - a.minutes)
    .slice(0, 5);
  const never = list.filter((g) => !g.last && !g.minutes).length;
  const disks = (state.value.games_disks ?? []).filter((d) => d.total_gb > 0);
  return html`
    <div class=${`steam-numbers${disks.length ? " disks" : ""}`}>
      <ul class="steam-kpis">
        <li><b>${list.length.toLocaleString(locale())}</b><small>${t("games.stat_games")}</small></li>
        <li><b>${playtime(minutes)}</b><small>${t("games.play_time")}</small></li>
        <li><b>${never.toLocaleString(locale())}</b><small>${t("games.never_played")}</small></li>
      </ul>
      ${
        top.length > 0 &&
        html`
        <section class="steam-top">
          <h3>${t("games.most_played")}</h3>
          <ol>
            ${top.map(
              (g) => html`
              <li key=${g.id}>
                <span>${g.name}</span><small>${playtime(g.minutes)}</small>
                <i style=${{ width: `${(g.minutes / top[0].minutes) * 100}%` }} />
              </li>`
            )}
          </ol>
        </section>`
      }
      ${
        disks.length > 0 &&
        html`
        <section class="steam-disks">
          <h3>${t("games.storage")}</h3>
          <ul>${disks.map((d) => html`<${Disk} key=${d.drive} d=${d} />`)}</ul>
        </section>`
      }
    </div>`;
}

// ── Discover ────────────────────────────────────────────────

const GENRES = [
  "action",
  "adventure",
  "rpg",
  "strategy",
  "simulation",
  "puzzle",
  "racing",
  "sports",
  "horror",
  "platformer",
  "shooter",
  "survival",
  "roguelike",
  "open_world",
  "story",
  "indie",
  "casual",
];
const MODES = ["solo", "coop", "multi"];
let lastChoice = { genre: "", mode: "", count: 3 };
let lastDraw = null;
const pause = (ms) => new Promise((done) => setTimeout(done, ms));

function Chips({ label, options, value, pick, name }) {
  return html`
    <fieldset class="disc-group">
      <legend>${label}</legend>
      <div class="disc-chips">
        ${options.map(
          (o) => html`
          <button key=${o} type="button" class=${`disc-chip${value === o ? " on" : ""}`} aria-pressed=${value === o} onClick=${() => pick(o)}>${name(o)}</button>`
        )}
      </div>
    </fieldset>`;
}

const rare = (g) => (g.score ?? 0) >= 85 || (g.rating?.value > 0 && g.rating.value / g.rating.scale >= 0.9);

function SteamMark({ spin }) {
  return html`
    <span class=${`disc-mark${spin ? " spin" : ""}`} aria-hidden="true">
      ${spin && html`<i class="disc-mark-ring" />`}
      <span class="disc-mark-face"><${Icon} name="steam" size=${48} /></span>
    </span>`;
}

function Pick({ game, i, onPick }) {
  const score = game.score
    ? `Metacritic ${game.score}`
    : game.rating?.value > 0
      ? `${game.rating.value.toLocaleString(locale(), { maximumFractionDigits: 1 })}/${game.rating.scale}`
      : "";
  const year = String(game.released ?? "").match(/\d{4}/)?.[0];
  const gold = rare(game);
  return html`
    <li class=${`disc-pick${gold ? " rare" : ""}`} style=${{ "--i": i }}>
      <button class="disc-pick-btn" onClick=${() => onPick(game)}>
        <span class="disc-pick-art" aria-hidden="true">
          <img src=${`${cover(game.id)}&wide=1`} alt="" decoding="async"
            onError=${(e) => {
              const img = e.currentTarget;
              if (!img.dataset.fallback) {
                img.dataset.fallback = "1";
                img.src = cover(game.id);
              } else img.style.display = "none";
            }} />
        </span>
        <span class="disc-pick-cover" aria-hidden="true">
          <img src=${cover(game.id)} alt="" decoding="async" onError=${(e) => {
            e.currentTarget.parentElement.style.display = "none";
          }} />
        </span>
        <span class="disc-pick-text">
          <b>${game.name}</b>
          <small>${[...(game.genres ?? []).slice(0, 3), year].filter(Boolean).join(" · ")}</small>
        </span>
        ${score && html`<span class="disc-pick-score">${gold && html`<${Icon} name="star" size=${15} />`}${score}</span>`}
      </button>
    </li>`;
}

function DiscoverSheet({ w, auto, keep }) {
  const [choice, setChoice] = hooks.useState(lastChoice);
  const [draw, setDraw] = hooks.useState(keep && lastDraw ? { games: lastDraw, phase: "shown" } : null);
  const alive = hooks.useRef(true);
  const timer = hooks.useRef(0);
  hooks.useEffect(
    () => () => {
      alive.current = false;
      clearTimeout(timer.current);
    },
    []
  );
  const set = (part) => setChoice((c) => (lastChoice = { ...c, ...part }));
  const go = async () => {
    if (editing.value) return;
    const c = lastChoice;
    clearTimeout(timer.current);
    setDraw({ games: null, phase: "wait" });
    const query = new URLSearchParams({ genre: c.genre, mode: c.mode, count: c.count, lang: lang() });
    const [found] = await Promise.all([
      fetch(`/p/games/discover?${query}`).then(
        (r) => (r.status === 429 ? "busy" : r.ok ? r.json() : []),
        () => []
      ),
      pause(1200),
    ]);
    if (!alive.current) return;
    if (found === "busy") return setDraw({ games: [], phase: "shown", busy: true });
    const list = Array.isArray(found) ? found.filter((g) => g && g.id) : [];
    lastDraw = list;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    setDraw({ games: list, phase: list.length && !still ? "land" : "shown" });
    timer.current = setTimeout(() => alive.current && setDraw((d) => (d?.games === list ? { games: list, phase: "shown" } : d)), 1300 + list.length * 90);
  };
  hooks.useEffect(() => {
    if (auto) go();
  }, []);
  const pickGame = (game) => fresh(SuggestedSheet, { w, game, drawn: true });
  if (!draw) {
    return html`
      <div class="sheet-body disc">
        <h2 class="sheet-title">${t("games.discover")}</h2>
        <div class="disc-scroll">
          <${Chips} label=${t("games.discover_genre")} options=${["", ...GENRES]} value=${choice.genre} pick=${(genre) => set({ genre })}
            name=${(g) => t(g ? `games.genre_${g}` : "games.discover_any")} />
          <${Chips} label=${t("games.discover_mode")} options=${["", ...MODES]} value=${choice.mode} pick=${(mode) => set({ mode })}
            name=${(m) => t(m ? `games.feature_${m}` : "games.discover_any")} />
          <${Chips} label=${t("games.discover_count")} options=${[1, 2, 3, 4, 5]} value=${choice.count} pick=${(count) => set({ count })} name=${String} />
        </div>
        <button class="steam-play disc-go" onClick=${go}><${Icon} name="steam" size=${26} />${t("games.discover_open")}</button>
      </div>`;
  }
  const list = draw.games ?? [];
  const waiting = draw.phase === "wait";
  return html`
    <div class="sheet-body disc disc-drawn">
      <h2 class="sheet-title">${t("games.discover")}</h2>
      <div class="disc-stage" aria-busy=${waiting}>
        ${
          draw.phase !== "shown" &&
          html`
          <div class=${`disc-wait${waiting ? "" : " out"}`}>
            <${SteamMark} spin />
            <p aria-live="polite">${waiting ? t("games.discover_shuffling") : ""}</p>
          </div>`
        }
        ${
          list.length > 0 &&
          html`
          <ul class=${`disc-picks ${draw.phase}`} style=${{ "--n": list.length }}>
            ${list.map((g, i) => html`<${Pick} key=${g.id} game=${g} i=${i} onPick=${pickGame} />`)}
          </ul>`
        }
        ${
          draw.games &&
          !list.length &&
          html`
          <div class="disc-empty" role="status">
            <${Icon} name=${draw.busy ? "timer" : "search"} size=${30} />
            <b>${t(draw.busy ? "games.discover_busy" : "games.discover_empty")}</b>
            ${!draw.busy && html`<span>${t("games.discover_empty_hint")}</span>`}
          </div>`
        }
      </div>
      <div class="disc-actions">
        <button class="steam-more" onClick=${() => setDraw(null)} disabled=${waiting}><${Icon} name="sliders" size=${22} />${t("games.discover_change")}</button>
        <button class="steam-more" onClick=${go} disabled=${waiting}><${Icon} name="refresh" size=${22} />${t("games.discover_again")}</button>
      </div>
    </div>`;
}

const money = (cents, currency) => {
  try {
    return new Intl.NumberFormat(locale(), { style: "currency", currency: currency || "USD" }).format(cents / 100);
  } catch {
    return (cents / 100).toLocaleString(locale(), { minimumFractionDigits: 2 });
  }
};

function Price({ g }) {
  if (g.price == null) return null;
  return html`
    <span class="store-price">
      ${g.discount > 0 && html`<span class="store-off">-${g.discount}%</span>`}
      ${g.was > 0 && html`<s>${money(g.was, g.currency)}</s>`}
      <b>${g.price === 0 ? t("games.price_free") : money(g.price, g.currency)}</b>
    </span>`;
}

function SuggestedSheet({ w, game, close, drawn }) {
  const fetched = useDetails(drawn ? null : `/p/games/details?${new URLSearchParams({ id: game.id, lang: lang() })}`);
  const page = drawn ? game : { ...fetched, ...game };
  return html`
    <${SheetLayout} page=${page} title=${game.name ?? ""}
      backdrop=${html`<${Backdrop} key=${`d${game.id}`} src=${cover(game.id)} />`}
      art=${html`<${Cover} key=${`d${game.id}`} game=${{ id: game.id, name: game.name ?? "" }} fallback=${`${cover(game.id)}&wide=1`} cls="steam-game-cover" />`}
      main=${html`
        <button class="steam-play" onClick=${() => {
          if (editing.value) return;
          run(w, "games.discover_open", { appid: game.id });
          (close ?? closeSheet)();
        }}>
          <${Icon} name="steam" size=${26} />${t("games.open_in_steam")}
        </button>`}
      stats=${html`
        ${game.price != null && html`<${Stat} icon="coin" label=${t("games.price")} value=${html`<${Price} g=${game} />`} />`}
        <${Stat} icon="steam" label=${t("games.source")} value=${t("games.source_steam")} />`}
      actions=${
        drawn
          ? [
              html`<button class="steam-more" onClick=${() => fresh(DiscoverSheet, { w, keep: true })}><${Icon} name="chevron-left" size=${22} />${t("games.discover_back")}</button>`,
              html`<button class="steam-more" onClick=${() => fresh(DiscoverSheet, { w, auto: true })}><${Icon} name="refresh" size=${22} />${t("games.discover_again")}</button>`,
            ]
          : []
      } />`;
}

function Discover({ w }) {
  return html`
    <button class="steam-discover" onClick=${() => !editing.value && fresh(DiscoverSheet, { w })}>
      <${SteamMark} />
      <span class="steam-discover-text">
        <b>${t("games.discover")}</b>
        <small>${t("games.discover_hint")}</small>
      </span>
    </button>`;
}

function Random({ w }) {
  const s = games();
  const all = state.value.games_library ?? [];
  const pool = arrange(ready(all.filter((g) => !w.launcher || g.source === w.launcher)), w.show);
  if (!s) return html`<${Empty} icon="gamepad" title=${t("games.is_off")} hint=${t("games.turn_it_on_in_extensions")} />`;
  const fan = [...pool].sort((a, b) => (b.last || 0) - (a.last || 0)).slice(0, 3);
  return html`
    <button class="steam-discover steam-random" onClick=${() => propose(w, pool)} aria-label=${t("games.pick_for_me")}>
      <span class="steam-discover-deck" aria-hidden="true">
        ${[2, 1, 0].map((i) => html`<i key=${i}>${fan[i] ? html`<${Cover} game=${fan[i]} />` : i === 0 && html`<${Icon} name="shuffle" size=${22} />`}</i>`)}
        ${fan.length > 0 && html`<span class="steam-random-dot"><${Icon} name="shuffle" size=${18} /></span>`}
      </span>
      <span class="steam-discover-text">
        <b>${t("games.short_random")}</b>
        <small>${pool.length ? t("games.random_hint") : t("games.no_game_to_pick")}</small>
      </span>
    </button>`;
}

// ── Steam store lists ───────────────────────────────────────

function useStoreList(list) {
  const [items, setItems] = hooks.useState(null);
  hooks.useEffect(() => {
    let abort;
    const load = () => {
      abort?.abort();
      abort = new AbortController();
      fetch(`/p/games/steam_list?${new URLSearchParams({ list, lang: lang() })}`, { signal: abort.signal })
        .then((r) => (r.ok ? r.json() : []))
        .then(
          (l) => setItems(Array.isArray(l) ? l.filter((g) => g && g.id) : []),
          (e) => e.name !== "AbortError" && setItems([])
        );
    };
    load();
    const id = setInterval(load, 30 * 60 * 1000);
    return () => {
      clearInterval(id);
      abort?.abort();
    };
  }, [list]);
  return items;
}

function useSize() {
  const ref = hooks.useRef(null);
  const [size, setSize] = hooks.useState(null);
  hooks.useEffect(() => {
    const seen = new ResizeObserver(([e]) => setSize([e.contentRect.width, e.contentRect.height]));
    seen.observe(ref.current);
    return () => seen.disconnect();
  }, []);
  return [ref, size];
}

function Store({ w }) {
  const key = w.list || "new";
  const raw = useStoreList(key);
  const [box, size] = useSize();
  const items = (raw ?? []).filter((g) => w.hide_owned === false || !g.owned);
  // a strip of wide art scrolls sideways, so it keeps the deck's page swipe off it
  const strip = !!size && size[0] >= 540 && size[1] >= 240;
  return html`
    <div class=${`store${strip ? " strip" : ""}`} ref=${box} style=${{ "--rows": strip && size[1] >= 360 ? 2 : 1 }}>
      <header class="store-head"><${SteamMark} /><b>${t(`games.steam_${key}`)}</b></header>
      ${
        raw && !items.length
          ? html`<${Empty} icon="steam" title=${t("games.steam_empty")} hint=${raw.length ? "" : t("games.steam_empty_hint")} />`
          : html`
          <ul class="store-list" data-noswipe=${strip ? "" : undefined}>
            ${items.map(
              (g, i) => html`
              <li key=${g.id} class="store-item" style=${{ "--i": Math.min(i, 8) }}>
                <button class="store-btn" onClick=${() => !editing.value && fresh(SuggestedSheet, { w, game: g })}>
                  <span class="store-art" aria-hidden="true">
                    <img src=${`${cover(g.id)}&wide=1`} alt="" loading="lazy" decoding="async"
                      onError=${(e) => {
                        const img = e.currentTarget;
                        if (!img.dataset.fallback) {
                          img.dataset.fallback = "1";
                          img.src = cover(g.id);
                        } else img.style.display = "none";
                      }} />
                  </span>
                  <span class="store-text">
                    <b>${g.name}</b>
                    <span class="store-meta">
                      ${g.owned && html`<span class="store-owned">${t("games.in_library")}</span>`}
                      <${Price} g=${g} />
                    </span>
                  </span>
                </button>
              </li>`
            )}
          </ul>`
      }
    </div>`;
}

registerWidget("games.library", Library);
registerWidget("games.programs", Library);
registerWidget("games.continue", Continue);
registerWidget("games.free", Free);
registerWidget("games.stats", Stats);
registerWidget("games.discover", Discover);
registerWidget("games.random", Random);
registerWidget("games.steam_store", Store);
registerWidget("steam.friends", Friends);
