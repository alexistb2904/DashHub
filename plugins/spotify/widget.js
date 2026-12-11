const { html, hooks, state, editing, registerWidget, Icon, Empty, openSheet, run, guess, t, player, TextField, locale } = window.DashHub;
const { useState, useEffect, useRef } = hooks;

const sp = () => state.value.spotify ?? {};
const HELD = ["quota", "rate", "offline"];
const reachable = () => sp().connected || HELD.includes(sp().problem);
const SONGS = ["track", "episode"];
const KIND_ICON = { track: "music", episode: "mic", album: "album", artist: "user", playlist: "list", show: "mic" };
const DEVICE_ICON = { computer: "computer", smartphone: "smartphone", tablet: "tablet", speaker: "speaker", tv: "tv",
  castvideo: "tv", castaudio: "speaker", automobile: "car", avr: "speaker", stb: "tv", audiodongle: "speaker", gameconsole: "gamepad" };
const clock = (s) => `${Math.floor((s ?? 0) / 60)}:${String(Math.floor((s ?? 0) % 60)).padStart(2, "0")}`;
const act = (w, name, params) => !editing.value && run(w, `spotify.${name}`, params);

// Data

const cache = new Map();

function fetchJSON(url, ttl) {
  const hit = cache.get(url);
  if (hit?.pending) return hit.pending;
  if (hit && Date.now() - hit.at < ttl) return Promise.resolve(hit.data);
  const pending = fetch(url).then(async (r) => {
    const body = await r.json().catch(() => ({}));
    if (r.status === 403) throw new Error(t("spotify.this_screen_cant_browse"));
    if (!r.ok) throw new Error(body.error || t("spotify.spotify_isnt_answering"));
    return body;
  });
  cache.set(url, { pending });
  pending.then((data) => cache.set(url, { at: Date.now(), data }), () => cache.delete(url));
  while (cache.size > 150) cache.delete(cache.keys().next().value);
  return pending;
}

const address = (route, params) =>
  `/p/spotify/${route}?${new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""))}`;

function useList(route, params, ttl = 60_000, enabled = true) {
  const rev = sp().rev ?? 0;
  const base = address(route, { ...params, rev });
  const [pages, setPages] = useState({ base: "", list: [] });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = (page, replace) => {
    setBusy(true);
    fetchJSON(page ? `${base}&page=${encodeURIComponent(page)}` : base, ttl).then(
      (data) => {
        setError(null);
        setPages((old) => ({ base, list: replace || old.base !== base ? [data] : [...old.list, data] }));
      },
      (e) => setError(e.message)
    ).finally(() => setBusy(false));
  };
  useEffect(() => {
    if (reachable() && enabled) load("", true);
  }, [base, reachable(), enabled]);
  const list = pages.list;
  const last = list.at(-1);
  return {
    pages: list,
    first: list[0],
    items: list.flatMap((p) => p.items ?? []),
    more: last?.next && !busy ? () => load(last.next) : null,
    loading: !list.length && !error,
    error: list.length ? null : error,
  };
}

function useOne(route, params, ttl) {
  const [data, setData] = useState(null);
  const url = address(route, params);
  useEffect(() => {
    let alive = true;
    if (reachable()) fetchJSON(url, ttl).then((d) => alive && setData(d), () => alive && setData(null));
    return () => (alive = false);
  }, [url, reachable()]);
  return data;
}

// The hub asks Spotify only while one of its widgets is on a screen: each widget in view says so.

const inView = new Set();
let told = 0;

function tell(now) {
  if (!inView.size || document.visibilityState !== "visible" || Date.now() - told < (now ? 2_000 : 20_000)) return;
  told = Date.now();
  fetch("/p/spotify/seen").catch(() => {});
}

setInterval(tell, 5_000);
document.addEventListener("visibilitychange", () => tell(true));

function useInView() {
  const [el, setEl] = useState(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!el) return;
    const watch = new IntersectionObserver(([e]) => setShown(e.isIntersecting));
    watch.observe(el);
    return () => watch.disconnect();
  }, [el]);
  return [setEl, shown && !!el?.isConnected, el];
}

function Seen() {
  const [ref, shown, el] = useInView();
  useEffect(() => {
    if (!shown) return;
    inView.add(el);
    tell(true);
    return () => inView.delete(el);
  }, [shown, el]);
  return html`<i class="sp-seen" ref=${ref} aria-hidden="true"></i>`;
}

function Badge({ float }) {
  const s = sp();
  if (s.connected || !HELD.includes(s.problem)) return null;
  const at = s.retry && new Date(s.retry * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
  const short = t({ quota: "spotify.badge_quota", rate: "spotify.badge_rate", offline: "spotify.badge_offline" }[s.problem]);
  const long = s.problem === "quota" && at ? t("spotify.badge_quota_until", { time: at }) : short;
  return html`<span class=${`sp-badge${float ? " float" : ""}`} role="status" title=${`${long}. ${t(`spotify.hint_${s.problem}`)}`}>
    <${Icon} name="timer" size=${14} /><span class="sp-long">${long}</span><span class="sp-short">${short}</span></span>`;
}

// Pieces

function Art({ item, size = 48, big }) {
  const round = item?.type === "artist";
  return html`<span class=${`sp-art${round ? " round" : ""}${big ? " big" : ""}`} style=${{ "--s": `${size}px` }}>
    <${Icon} name=${KIND_ICON[item?.type] ?? "music"} size=${Math.min(28, Math.round(size / 2))} />
    ${item?.art && html`<img src=${item.art} alt="" loading="lazy" decoding="async" onError=${(e) => e.currentTarget.remove()} />`}
  </span>`;
}

function Mark({ title, sub, onBack, onTitle }) {
  const head = html`<${Icon} name="spotify" size=${22} /><span class="sp-name">${title}</span>${sub != null && html`<span class="sp-count">${sub}</span>`}`;
  return html`<div class="sp-mark">
    ${onBack && html`<button class="sp-icon" aria-label=${t("spotify.back")} onClick=${onBack}><${Icon} name="chevron-left" size=${24} /></button>`}
    ${onTitle ? html`<button class="sp-title" onClick=${onTitle}>${head}<${Icon} name="chevron-right" size=${16} /></button>` : html`<span class="sp-title">${head}</span>`}
    <${Badge} />
  </div>`;
}

function Problem({ error, icon = "spotify" }) {
  return html`<${Empty} icon=${icon} title=${error} />`;
}

function Gate({ w, children }) {
  const s = state.value.spotify;
  if (!s) return html`<${Empty} icon="spotify" title=${t("spotify.spotify_is_off")} hint=${t("spotify.turn_it_on_in_extensions")} />`;
  if (reachable()) return html`<${Seen} />${children}`;
  const hint = { setup: "spotify.hint_setup", signed_out: "spotify.hint_signed_out", quota: "spotify.hint_quota", rate: "spotify.hint_rate",
    offline: "spotify.hint_offline", allowlist: "spotify.hint_allowlist", premium: "spotify.this_needs_premium" }[s.problem];
  const connect = s.problem === "setup" || s.problem === "signed_out";
  return html`<${Seen} /><div class="sp-gate">
    <${Icon} name="spotify" size=${28} />
    <b>${t(connect ? "spotify.not_connected" : "spotify.spotify_unavailable")}</b>
    ${hint && html`<span>${t(hint)}</span>`}
    ${connect && html`<button class="sp-pill on" onClick=${() => act(w, "connect")}><${Icon} name="computer" size=${18} />${t("spotify.connect_on_the_pc")}</button>`}
  </div>`;
}

// Rows and their actions

function Row({ w, item, within, editable, onOpen, index, playing }) {
  const [open, setOpen] = useState(false);
  const song = SONGS.includes(item.type);
  const tap = () => {
    if (editing.value) return;
    if (song) {
      if (!item.local) act(w, "play", { uri: item.uri, within });
    } else onOpen(item);
  };
  return html`<li class=${`sp-row${open ? " open" : ""}${playing ? " now" : ""}`}>
    <div class="sp-line">
      <button class="sp-hit" onClick=${tap} disabled=${item.local}>
        ${index != null ? html`<span class="sp-index">${index}</span>` : html`<${Art} item=${item} size=${44} />`}
        <span class="sp-text">
          <span class="sp-t">${item.name}</span>
          <span class="sp-s">${item.explicit && html`<span class="sp-e" aria-label=${t("spotify.explicit")}>E</span>`}${item.sub}</span>
        </span>
        ${item.dur > 0 && html`<span class="sp-dur">${clock(item.dur)}</span>`}
        ${!song && html`<${Icon} name="chevron-right" size=${18} />`}
      </button>
      ${!item.local && html`<button class="sp-icon" aria-label=${t("spotify.more_options")} aria-expanded=${open} onClick=${() => setOpen(!open)}>
        <${Icon} name="more" size=${22} />
      </button>`}
    </div>
    ${open && html`<${Options} w=${w} item=${item} within=${within} editable=${editable} onOpen=${onOpen} />`}
  </li>`;
}

function Options({ w, item, within, editable, onOpen }) {
  const song = SONGS.includes(item.type);
  const known = useOne("contains", { uris: item.uri, rev: sp().rev }, 30_000);
  const [saved, setSaved] = useState(null);
  const now = saved ?? known?.[item.uri];
  const keep = song ? "like" : item.type === "artist" ? "follow" : item.type === "playlist" ? "follow" : "save";
  const chip = (icon, label, onClick, on) => html`<button class=${`sp-pill${on ? " on" : ""}`} aria-pressed=${on === undefined ? undefined : !!on} onClick=${onClick}>
    <${Icon} name=${icon} size=${18} />${label}</button>`;
  return html`<div class="sp-options">
    ${chip("play", t("spotify.play"), () => act(w, "play", { uri: item.uri, within: song ? within : undefined }))}
    ${song && chip("queue", t("spotify.add_to_queue"), () => act(w, "queue", { uri: item.uri }))}
    ${now != null && chip(song ? (now ? "heart-fill" : "heart") : item.type === "artist" ? (now ? "user-unfollow" : "user-follow") : now ? "check" : "plus",
      t(song ? (now ? "spotify.liked" : "spotify.like") : item.type === "artist" ? (now ? "spotify.following" : "spotify.follow") : now ? "spotify.in_library" : "spotify.add_to_library"),
      () => { setSaved(!now); act(w, keep, { uri: item.uri, mode: now ? "remove" : "add" }); }, now)}
    ${song && item.type === "track" && chip("playlist-add", t("spotify.add_to_playlist"), () => onOpen({ type: "add", uri: item.uri, name: item.name }))}
    ${song && editable && within && chip("trash", t("spotify.remove_from_playlist"), () => act(w, "remove", { playlist: within, uri: item.uri }))}
    ${item.album && chip("album", t("spotify.album"), () => onOpen({ type: "album", uri: item.album }))}
    ${item.artist && chip("user", t("spotify.artist"), () => onOpen({ type: "artist", uri: item.artist }))}
  </div>`;
}

function Rows({ w, list, within, editable, onOpen, numbered, current }) {
  return html`<ul class="sp-rows">
    ${list.items.map((item, i) => html`<${Row} key=${item.uri + i} w=${w} item=${item} within=${within} editable=${editable}
      onOpen=${onOpen} index=${numbered ? i + 1 : null} playing=${current && item.uri === current} />`)}
    ${list.more && html`<li><button class="sp-pill sp-moreload" onClick=${list.more}>${t("spotify.show_more")}</button></li>`}
  </ul>`;
}

function Cards({ list, onPick, titles = true }) {
  return html`<div class="sp-cards">
    ${list.items.map((item, i) => html`<button key=${item.uri + i} class="sp-card" onClick=${() => !editing.value && onPick(item)}
      aria-label=${[item.name, item.sub].filter(Boolean).join(", ")}>
      <${Art} item=${item} size=${160} />
      ${titles && html`<span class="sp-t">${item.name}</span><span class="sp-s">${item.sub}</span>`}
    </button>`)}
    ${list.more && html`<button class="sp-card sp-cardmore" onClick=${list.more}><${Icon} name="plus" size=${28} /><span class="sp-s">${t("spotify.show_more")}</span></button>`}
  </div>`;
}

function Status({ list, icon, empty }) {
  if (list.error) return html`<${Problem} error=${list.error} />`;
  if (list.loading) return html`<div class="sp-skeleton" aria-busy="true">${[0, 1, 2, 3].map((i) => html`<span key=${i} />`)}</div>`;
  if (!list.items.length) return html`<${Empty} icon=${icon} title=${empty} />`;
  return null;
}

// Views inside the browser sheet

const VIEW_LABEL = { playlists: "spotify.playlists", tracks: "spotify.liked_songs", albums: "spotify.albums", artists: "spotify.artists",
  shows: "spotify.podcasts", episodes: "spotify.episodes", recent: "spotify.recently_played", top_tracks: "spotify.top_tracks",
  top_artists: "spotify.top_artists" };
const VIEW_ICON = { playlists: "list", tracks: "heart", albums: "album", artists: "user", shows: "mic", episodes: "mic", recent: "history",
  top_tracks: "trophy", top_artists: "trophy" };

function LibraryView({ w, view, range, onOpen }) {
  const list = useList("browse", { view, range });
  const current = sp().uri;
  const blocked = Status({ list, icon: VIEW_ICON[view], empty: t("spotify.nothing_here_yet") });
  if (blocked) return blocked;
  const songs = list.items.length && SONGS.includes(list.items[0].type);
  return songs || view === "artists" || view === "top_artists"
    ? html`<${Rows} w=${w} list=${list} within=${list.first?.context} onOpen=${onOpen} numbered=${view === "top_tracks"} current=${current} />`
    : html`<${Cards} list=${list} onPick=${onOpen} />`;
}

function ItemView({ w, uri, onOpen }) {
  const list = useList("item", { uri }, 120_000);
  const [saved, setSaved] = useState(null);
  const head = list.first?.head;
  const blocked = Status({ list, icon: "music", empty: t("spotify.nothing_here_yet") });
  if (blocked) return blocked;
  const kind = head.type;
  const keep = saved ?? list.first.saved;
  const facts = [head.sub, head.count != null && songs(head.count),
    head.followers != null && t("spotify.n_followers", { n: head.followers.toLocaleString(locale()) }), ...(head.genres ?? [])].filter(Boolean);
  const keepAction = kind === "artist" || kind === "playlist" ? "follow" : "save";
  const keepLabel = kind === "artist" ? (keep ? "spotify.following" : "spotify.follow") : keep ? "spotify.in_library" : "spotify.add_to_library";
  return html`<div class="sp-item">
    <div class="sp-hero">
      <${Art} item=${head} size=${148} big />
      <div class="sp-herotext">
        <h3>${head.name}</h3>
        ${facts.length > 0 && html`<p>${facts.join(" · ")}</p>`}
        ${head.description && html`<p class="sp-desc">${head.description}</p>`}
        <div class="sp-actions">
          <button class="sp-pill on" onClick=${() => act(w, "play", { uri })}><${Icon} name="play" size=${18} />${t("spotify.play")}</button>
          ${keep != null && html`<button class=${`sp-pill${keep ? " on" : ""}`} aria-pressed=${!!keep}
            onClick=${() => { setSaved(!keep); act(w, keepAction, { uri, mode: keep ? "remove" : "add" }); }}>
            <${Icon} name=${kind === "artist" ? (keep ? "user-unfollow" : "user-follow") : keep ? "check" : "plus"} size=${18} />${t(keepLabel)}</button>`}
        </div>
      </div>
    </div>
    ${kind === "artist"
      ? html`<h4 class="sp-sub">${t("spotify.albums_and_singles")}</h4><${Cards} list=${list} onPick=${onOpen} />`
      : html`<${Rows} w=${w} list=${list} within=${uri} editable=${head.editable} onOpen=${onOpen} numbered=${kind === "album"} current=${sp().uri} />`}
  </div>`;
}

const songs = (n) => (n === 1 ? t("spotify.one_song") : t("spotify.n_songs", { n }));

function AddView({ w, uri, done }) {
  const list = useList("browse", { view: "playlists" }, 300_000);
  const [picked, setPicked] = useState([]);
  const [name, setName] = useState("");
  const own = list.items.filter((p) => p.editable);
  const blocked = Status({ list, icon: "list", empty: t("spotify.no_playlist_of_yours") });
  const toggle = (p) => setPicked(picked.includes(p) ? picked.filter((x) => x !== p) : [...picked, p]);
  return html`<div class="sp-add">
    <div class="sp-newlist">
      <${TextField} value=${name} onInput=${setName} label=${t("spotify.new_playlist")} placeholder=${t("spotify.new_playlist")} />
      <button class="sp-pill" disabled=${!name.trim()} onClick=${() => { act(w, "new_playlist", { name, uri }); done(); }}>
        <${Icon} name="plus" size=${18} />${t("spotify.create")}</button>
    </div>
    ${blocked || html`<ul class="sp-rows">${own.map((p) => html`<li key=${p.uri} class=${`sp-row sp-pick${picked.includes(p.uri) ? " now" : ""}`}>
      <button class="sp-hit" role="checkbox" aria-checked=${picked.includes(p.uri)} onClick=${() => toggle(p.uri)}>
        <${Art} item=${p} size=${44} />
        <span class="sp-text"><span class="sp-t">${p.name}</span><span class="sp-s">${p.count != null ? songs(p.count) : ""}</span></span>
        <span class="sp-tick"><${Icon} name=${picked.includes(p.uri) ? "check" : "plus"} size=${20} /></span>
      </button></li>`)}
      ${list.more && html`<li><button class="sp-pill sp-moreload" onClick=${list.more}>${t("spotify.show_more")}</button></li>`}</ul>`}
    <div class="sp-footer">
      <button class="sp-pill on" disabled=${!picked.length} onClick=${() => { act(w, "add_to", { playlists: picked, uri }); done(); }}>
        <${Icon} name="playlist-add" size=${18} />${picked.length > 1 ? t("spotify.add_to_n_playlists", { n: picked.length }) : t("spotify.add")}</button>
    </div>
  </div>`;
}

const TYPE_LABEL = { track: "spotify.songs", artist: "spotify.artists", album: "spotify.albums", playlist: "spotify.playlists",
  show: "spotify.podcasts", episode: "spotify.episodes" };
const ONE_LABEL = { track: "spotify.song", artist: "spotify.artist", album: "spotify.album", playlist: "spotify.playlist" };

function Results({ w, q, types, onOpen }) {
  const list = useList("search", { q, types: types.join(",") }, 600_000, !!q);
  if (!q) return html`<${Empty} icon="search" title=${t("spotify.search_hint")} />`;
  if (list.error) return html`<${Problem} error=${list.error} />`;
  if (list.loading) return html`<div class="sp-skeleton" aria-busy="true"><span /><span /><span /></div>`;
  const best = list.first?.best;
  const groups = types.map((k) => [k, list.pages.flatMap((p) => p.groups?.[k] ?? [])]).filter(([, items]) => items.length);
  if (!groups.length) return html`<${Empty} icon="search" title=${t("spotify.no_result")} />`;
  return html`<div class="sp-results">
    ${best && html`<button class="sp-best" onClick=${() => !editing.value && (SONGS.includes(best.type) ? act(w, "play", { uri: best.uri }) : onOpen(best))}>
      <${Art} item=${best} size=${96} big />
      <span class="sp-text"><span class="sp-t">${best.name}</span><span class="sp-s">${[t(ONE_LABEL[best.type] ?? TYPE_LABEL[best.type] ?? "spotify.song"), best.sub].filter(Boolean).join(" · ")}</span></span>
    </button>`}
    ${groups.map(([k, items]) => html`<section key=${k}>
      <h4 class="sp-sub">${t(TYPE_LABEL[k])}</h4>
      ${SONGS.includes(k) || k === "artist" ? html`<${Rows} w=${w} list=${{ items }} onOpen=${onOpen} />` : html`<${Cards} list=${{ items }} onPick=${onOpen} />`}
    </section>`)}
    ${list.more && html`<button class="sp-pill sp-moreload" onClick=${list.more}>${t("spotify.show_more")}</button>`}
  </div>`;
}

function SearchView({ w, types, onOpen, start = "" }) {
  const [q, setQ] = useState(start);
  const [only, setOnly] = useState(null);
  const shown = only ? [only] : types;
  return html`<div class="sp-search">
    <div class="sp-field"><${Icon} name="search" size=${20} />
      <${TextField} value=${q} onInput=${setQ} label=${t("spotify.search")} placeholder=${t("spotify.search_placeholder")} /></div>
    ${types.length > 1 && html`<div class="sp-chips">${types.map((k) => html`<button key=${k} class=${`sp-pill${only === k ? " on" : ""}`}
      aria-pressed=${only === k} onClick=${() => setOnly(only === k ? null : k)}>${t(TYPE_LABEL[k])}</button>`)}</div>`}
    <${Results} w=${w} q=${q.trim()} types=${shown} onOpen=${onOpen} />
  </div>`;
}

function QueueView({ w, onOpen }) {
  const s = sp();
  const data = useOne("queue", { at: s.uri, rev: s.rev }, 15_000);
  if (!data) return html`<div class="sp-skeleton" aria-busy="true"><span /><span /><span /></div>`;
  const list = { items: data.items ?? [], more: null };
  return html`<div class="sp-queue">
    ${data.current && html`<h4 class="sp-sub">${t("spotify.now_playing")}</h4>
      <ul class="sp-rows"><${Row} w=${w} item=${data.current} onOpen=${onOpen} playing /></ul>`}
    <h4 class="sp-sub">${t("spotify.next_in_queue")}</h4>
    ${list.items.length ? html`<${Rows} w=${w} list=${list} onOpen=${onOpen} />` : html`<${Empty} icon="queue" title=${t("spotify.queue_is_empty")} hint=${t("spotify.queue_empty_hint")} />`}
  </div>`;
}

function Volume({ w, level }) {
  const [drag, setDrag] = useState(null);
  const shown = drag ?? level;
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return Math.round(Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * 100);
  };
  return html`<div class="sp-volume" data-noswipe role="slider" aria-label=${t("spotify.volume")} aria-valuemin="0" aria-valuemax="100"
    aria-valuenow=${shown} tabindex="0"
    onKeyDown=${(e) => (e.key === "ArrowRight" || e.key === "ArrowLeft") && act(w, "volume_to", { level: shown + (e.key === "ArrowRight" ? 5 : -5) })}
    onPointerDown=${(e) => { if (editing.value) return; e.currentTarget.setPointerCapture(e.pointerId); setDrag(at(e)); }}
    onPointerMove=${(e) => drag !== null && setDrag(at(e))}
    onPointerUp=${(e) => { if (drag === null) return; const level = at(e); setDrag(null); act(w, "volume_to", { level }); guess(["spotify", "volume"], level / 100); }}
    onPointerCancel=${() => setDrag(null)}>
    <${Icon} name=${shown ? "volume" : "volume-off"} size=${20} />
    <span class="sp-rail"><span style=${{ width: `${shown}%` }} /></span>
    <span class="sp-pct">${shown}</span>
  </div>`;
}

function DevicesView({ w, volume = true }) {
  const s = sp();
  const [tick, setTick] = useState(0);
  const [ref, shown] = useInView();
  const devices = useOne("connect", { rev: s.rev, device: s.device_id, n: tick }, 4_000);
  // The active device comes with the player state: the full list only changes when a device turns on or off.
  useEffect(() => {
    if (!shown) return;
    const id = setInterval(() => document.visibilityState === "visible" && setTick((n) => n + 1), 60_000);
    return () => clearInterval(id);
  }, [shown]);
  if (!devices) return html`<div class="sp-skeleton" aria-busy="true" ref=${ref}><span /><span /></div>`;
  if (!devices.length) return html`<i class="sp-seen" ref=${ref} aria-hidden="true"></i><${Empty} icon="devices" title=${t("spotify.no_device_found")} hint=${t("spotify.no_device_hint")} />`;
  return html`<ul class="sp-rows sp-devices" ref=${ref}>
    ${devices.map((d) => html`<li key=${d.id} class=${`sp-row sp-device${d.active ? " now" : ""}`}>
      <button class="sp-hit" disabled=${d.restricted} aria-pressed=${d.active} onClick=${() => !d.active && act(w, "device", { device: d.id })}>
        <span class="sp-devicon"><${Icon} name=${DEVICE_ICON[d.type] ?? "speaker"} size=${24} /></span>
        <span class="sp-text"><span class="sp-t">${d.name}</span>
          <span class="sp-s">${d.active ? t("spotify.playing_here") : d.restricted ? t("spotify.cant_be_controlled") : t("spotify.tap_to_play_here")}</span></span>
      </button>
      ${volume && d.active && d.volume_ok && html`<${Volume} w=${w} level=${d.volume} />`}
    </li>`)}
  </ul>`;
}

function Browser({ w, start }) {
  // The sheet layer keeps this component mounted between openings, so a new start resets the stack.
  const [nav, setNav] = useState({ start, stack: [start] });
  const stack = nav.start === start ? nav.stack : [start];
  const setStack = (next) => setNav({ start, stack: next });
  const top = stack.at(-1);
  const open = (item) => setStack([...stack, item]);
  const back = stack.length > 1 ? () => setStack(stack.slice(0, -1)) : null;
  const body = useRef(null);
  useEffect(() => body.current?.scrollTo(0, 0), [stack.length]);
  const title = top.type === "view" ? t(VIEW_LABEL[top.view] ?? "spotify.library") : top.type === "search" ? t("spotify.search")
    : top.type === "add" ? t("spotify.add_name_to", { name: top.name || t("spotify.this_song") }) : top.name || t(VIEW_LABEL[top.type + "s"] ?? "spotify.library");
  return html`<div class="sheet-body sp-sheet">
    <${Mark} title=${title} onBack=${back} />
    <div class="sp-scroll" ref=${body}>
      <${Gate} w=${w}>
        ${top.type === "view" ? html`<${LibraryView} key=${stack.length} w=${w} view=${top.view} range=${top.range} onOpen=${open} />`
        : top.type === "search" ? html`<${SearchView} w=${w} types=${top.types} onOpen=${open} />`
        : top.type === "add" ? html`<${AddView} w=${w} uri=${top.uri} done=${() => (back ? back() : window.DashHub.closeSheet())} />`
        : top.type === "queue" ? html`<${QueueView} w=${w} onOpen=${open} />`
        : html`<${ItemView} key=${top.uri} w=${w} uri=${top.uri} onOpen=${open} />`}
      <//>
    </div>
  </div>`;
}

const browse = (w, start) => openSheet(Browser, { w, start });

// Widgets

function Library({ w }) {
  const view = w.view || "playlists";
  const one = view === "playlist";
  return html`<${Gate} w=${w}>${one ? html`<${OnePlaylist} w=${w} />` : html`<${Shelf} w=${w} view=${view} />`}<//>`;
}

function Shelf({ w, view }) {
  const list = useList("browse", { view, range: w.range });
  const open = (item) => browse(w, item);
  const layout = w.layout || "grid";
  const title = t(VIEW_LABEL[view]);
  const blocked = Status({ list, icon: VIEW_ICON[view], empty: t("spotify.nothing_here_yet") });
  const songs = list.items.length && SONGS.includes(list.items[0].type);
  const shown = { ...list, more: null };
  return html`<div class=${`sp-tile l-${layout}`}>
    <${Mark} title=${title} sub=${list.first?.total ?? undefined} onTitle=${() => browse(w, { type: "view", view, range: w.range })} />
    ${blocked || (layout === "list" || songs || view.endsWith("artists")
      ? html`<${Rows} w=${w} list=${shown} within=${list.first?.context} onOpen=${open} numbered=${view === "top_tracks"} current=${sp().uri} />`
      : html`<${Cards} list=${shown} onPick=${open} titles=${w.titles !== false} />`)}
  </div>`;
}

function OnePlaylist({ w }) {
  const list = useList("item", { uri: w.playlist }, 120_000, !!w.playlist);
  if (!w.playlist) return html`<${Empty} icon="list" title=${t("spotify.pick_a_playlist")} hint=${t("spotify.pick_it_in_the_editor")} />`;
  const head = list.first?.head;
  const blocked = Status({ list, icon: "list", empty: t("spotify.playlist_is_empty") });
  return html`<div class="sp-tile l-list">
    <div class="sp-mark">
      <button class="sp-title" onClick=${() => browse(w, { type: "playlist", uri: w.playlist, name: head?.name })}>
        <${Icon} name="spotify" size=${22} /><span class="sp-name">${head?.name ?? t("spotify.playlist")}</span><${Icon} name="chevron-right" size=${16} />
      </button>
      <${Badge} />
      <button class="sp-icon on" aria-label=${t("spotify.play")} onClick=${() => act(w, "play", { uri: w.playlist })}><${Icon} name="play" size=${22} /></button>
    </div>
    ${blocked || html`<${Rows} w=${w} list=${{ ...list, more: null }} within=${w.playlist} editable=${head?.editable} onOpen=${(item) => browse(w, item)} current=${sp().uri} />`}
  </div>`;
}

function Search({ w }) {
  const types = w.types?.length ? w.types : ["track", "artist", "album", "playlist"];
  return html`<${Gate} w=${w}><div class="sp-tile sp-searchtile">
    <${Mark} title=${t("spotify.search")} />
    <${SearchView} w=${w} types=${types} onOpen=${(item) => browse(w, item)} />
  </div><//>`;
}

function Queue({ w }) {
  return html`<${Gate} w=${w}>${w.design === "next" ? html`<${NextCard} w=${w} />` : html`<div class="sp-tile l-list">
    <${Mark} title=${t("spotify.up_next")} onTitle=${() => browse(w, { type: "queue" })} />
    <${QueueView} w=${w} onOpen=${(item) => browse(w, item)} />
  </div>`}<//>`;
}

function NextCard({ w }) {
  const s = sp();
  const data = useOne("queue", { at: s.uri, rev: s.rev }, 15_000);
  const next = data?.items?.[0];
  return html`<button class="sp-next" onClick=${() => !editing.value && browse(w, { type: "queue" })}>
    <span class="sp-kicker"><${Icon} name="spotify" size=${22} />${t("spotify.next_up")}<${Badge} /></span>
    ${next ? html`<span class="sp-nextitem"><${Art} item=${next} size=${64} /><span class="sp-text"><span class="sp-t">${next.name}</span><span class="sp-s">${next.sub}</span></span></span>`
      : html`<span class="sp-s">${data ? t("spotify.queue_is_empty") : "…"}</span>`}
  </button>`;
}

function Devices({ w }) {
  return html`<${Gate} w=${w}><div class="sp-tile l-list">
    <${Mark} title=${t("spotify.devices")} />
    <${DevicesView} w=${w} volume=${w.volume !== false} />
  </div><//>`;
}

registerWidget("spotify.library", Library);
registerWidget("spotify.search", Search);
registerWidget("spotify.queue", Queue);
registerWidget("spotify.devices", Devices);

// The player: the shared media player fed by Spotify's state, with its own buttons, details and panels.

function NextLine() {
  const s = sp();
  const data = useOne("queue", { at: s.uri, rev: s.rev }, 15_000);
  const next = data?.items?.[0];
  return next ? t("spotify.then_name", { name: next.name }) : null;
}

// With nothing live on Spotify (signed out, out of quota, nothing playing), the player shows what this PC plays.
const fallback = () => {
  const s = sp();
  return !(s.connected && s.track) && !!state.value.media?.has;
};
const SPOTIFY = { toggle: "spotify.toggle", next: "spotify.next", prev: "spotify.prev", seek: "spotify.seek" };
const MEDIA = { toggle: "media.toggle", next: "media.next", prev: "media.prev", seek: "media.seek" };

const source = {
  id: "spotify",
  read: () => {
    if (fallback()) return state.value.media;
    const s = sp();
    return { has: !!s.track, title: s.track, artist: s.artist, playing: !!s.playing, pos: s.pos, dur: s.dur, at: s.at, app: "spotify", can: s.can };
  },
  path: () => [fallback() ? "media" : "spotify"],
  localAudio: true,
  art: (m) => (fallback() ? `/p/media/art?t=${encodeURIComponent(`${m.title}|${m.artist}`)}` : sp().art ?? ""),
  // Spotify's artwork has to stay whole: the vinyl and cover layouts crop it or put text over it.
  design: (w) => ({ vinyl: "classic", cover: "ambient" })[w.design] ?? w.design ?? "ambient",
  get actions() {
    return fallback() ? MEDIA : SPOTIFY;
  },
  lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist ?? "", dur: m.dur ?? 0 })}`,
  hint: () => t("spotify.play_something_on_spotify"),
  badge: ({ w }) => html`<${Seen} /><${Badge} float />`,
  buttons: (m, w) => {
    const s = sp();
    if (!s.connected || fallback()) return [];
    const all = {
      shuffle: { icon: "shuffle", label: t("spotify.shuffle"), active: s.shuffle, action: "spotify.shuffle", path: ["spotify", "shuffle"], disabled: s.can?.shuffle === false },
      repeat: { icon: s.repeat === "track" ? "repeat-one" : "repeat", label: t("spotify.repeat"), active: !!s.repeat && s.repeat !== "off", action: "spotify.repeat", disabled: s.can?.repeat === false },
      like: { icon: s.liked ? "heart-fill" : "heart", label: t(s.liked ? "spotify.liked" : "spotify.like"), active: s.liked, action: "spotify.like", path: ["spotify", "liked"] },
      add: { icon: "playlist-add", label: t("spotify.add_to_playlist"), onClick: () => browse(w, { type: "add", uri: s.uri, name: s.track }), disabled: s.kind !== "track" },
      queue: { icon: "queue", label: t("spotify.up_next"), onClick: () => player.sheet(w, source, "queue") },
      devices: { icon: "devices", label: t("spotify.devices"), onClick: () => player.sheet(w, source, "devices") },
      save: { icon: s.saved ? "check" : "album", label: t(s.saved ? "spotify.album_saved" : "spotify.save_album_short"), active: s.saved, action: "spotify.save", path: ["spotify", "saved"] },
      follow: { icon: s.following ? "user-unfollow" : "user-follow", label: t(s.following ? "spotify.following" : "spotify.follow"), active: s.following, action: "spotify.follow", path: ["spotify", "following"] },
    };
    return (w.controls ?? ["shuffle", "repeat", "like"]).map((k) => all[k]).filter(Boolean);
  },
  details: (m, w) => {
    const s = sp();
    const pick = fallback() ? [] : w.details ?? [];
    return [
      pick.includes("album") && s.album && s.album !== s.track && s.album,
      pick.includes("context") && s.context?.name && t("spotify.from_name", { name: s.context.name }),
      pick.includes("device") && s.device && s.device,
      pick.includes("next") && html`<${NextLine} />`,
    ].filter(Boolean);
  },
  get panels() {
    return fallback() ? [] : PANELS;
  },
};

const PANELS = [
    { id: "queue", icon: "queue", get label() { return t("spotify.up_next"); }, render: ({ w }) => html`<div class="sp-panel"><${QueueView} w=${w} onOpen=${(item) => browse(w, item)} /></div>` },
    { id: "devices", icon: "devices", get label() { return t("spotify.devices"); }, render: ({ w }) => html`<div class="sp-panel"><${DevicesView} w=${w} /></div>` },
];

player.register("spotify.player", source);

// On the generic media player, when the song plays in the Spotify app of this PC.
player.extend((m) => {
  const s = state.value.spotify;
  if (!s?.connected || !String(m.app ?? "").includes("spotify")) return null;
  return [
    { icon: "shuffle", label: t("spotify.shuffle"), active: s.shuffle, action: "spotify.shuffle", path: ["spotify", "shuffle"] },
    { icon: s.repeat === "track" ? "repeat-one" : "repeat", label: t("spotify.repeat"), active: !!s.repeat && s.repeat !== "off", action: "spotify.repeat" },
    { icon: s.track === m.title && s.liked ? "heart-fill" : "heart", label: t("spotify.like"), active: s.track === m.title && s.liked, action: "spotify.like", path: ["spotify", "liked"] },
  ];
});
