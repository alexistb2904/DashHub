const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, Icon, Empty, openSheet, run, guess, t, player, TextField, locale, useCoverGrid } = window.DashHub;
const { useState, useEffect, useRef } = hooks;

const sp = () => state.value.spotify ?? {};
const HELD = ["quota", "rate", "offline"];
const reachable = () => sp().connected || HELD.includes(sp().problem);
const SONGS = ["track", "episode"];
const KIND_ICON = { track: "music", episode: "mic", album: "album", artist: "user", playlist: "list", show: "mic" };
const DEVICE_ICON = {
  computer: "computer",
  smartphone: "smartphone",
  tablet: "tablet",
  speaker: "speaker",
  tv: "tv",
  castvideo: "tv",
  castaudio: "speaker",
  automobile: "car",
  avr: "speaker",
  stb: "tv",
  audiodongle: "speaker",
  gameconsole: "gamepad",
};
const clock = (s) => `${Math.floor((s ?? 0) / 60)}:${String(Math.floor((s ?? 0) % 60)).padStart(2, "0")}`;
const act = (w, name, params) => !editing.value && run(w, `spotify.${name}`, params);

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
  pending.then(
    (data) => cache.set(url, { at: Date.now(), data }),
    () => cache.delete(url)
  );
  while (cache.size > 150) cache.delete(cache.keys().next().value);
  return pending;
}

const address = (route, params) => `/p/spotify/${route}?${new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""))}`;

// The catalogue shows a page before anyone signed in: its example brings the lists the account would give.
const exampleOf = (route, params) => sp().examples?.[params.view ?? route];

function useList(route, params, ttl = 60_000, enabled = true) {
  const example = exampleOf(route, params);
  const rev = sp().rev ?? 0;
  const base = address(route, { ...params, rev });
  const [pages, setPages] = useState({ base: "", list: [] });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = (page, replace) => {
    setBusy(true);
    fetchJSON(page ? `${base}&page=${encodeURIComponent(page)}` : base, ttl)
      .then(
        (data) => {
          setError(null);
          setPages((old) => ({ base, list: replace || old.base !== base ? [data] : [...old.list, data] }));
        },
        (e) => setError(e.message)
      )
      .finally(() => setBusy(false));
  };
  useEffect(() => {
    if (reachable() && enabled && !example) load("", true);
  }, [base, reachable(), enabled, !example]);
  const list = example ? [example] : pages.list;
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
  const example = exampleOf(route, params);
  const [data, setData] = useState(null);
  const url = address(route, params);
  useEffect(() => {
    let alive = true;
    if (reachable() && !example)
      fetchJSON(url, ttl).then(
        (d) => alive && setData(d),
        () => alive && setData(null)
      );
    return () => (alive = false);
  }, [url, reachable(), !example]);
  return example ?? data;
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

function Art({ item, size = 48, big }) {
  const round = item?.type === "artist";
  return html`<span class=${`sp-art${round ? " round" : ""}${big ? " big" : ""}`} style=${{ "--s": `${size}px` }}>
    <${Icon} name=${KIND_ICON[item?.type] ?? "music"} size=${Math.min(28, Math.round(size / 2))} />
    ${item?.art && html`<img src=${item.art} alt="" loading="lazy" decoding="async" onError=${(e) => e.currentTarget.remove()} />`}
  </span>`;
}

function Mark({ title, sub, onBack, onTitle }) {
  const head = html`<span class="sp-name" data-fit="0.8">${title}</span>${sub != null && html`<span class="sp-count">${sub}</span>`}`;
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
  if (s.problem === "desktop")
    return html`<${Seen} /><div class="sp-gate">
    <${Icon} name="spotify" size=${28} />
    <b>${t("spotify.spotify_unavailable")}</b>
    <span>${t(s.desktopHint ?? "spotify.desktop_open")}</span>
    ${
      s.desktopHint !== "spotify.desktop_missing" &&
      html`<button class="sp-pill on" onClick=${() => act(w, "connect")}>
      <${Icon} name="spotify" size=${18} />${t("spotify.open_spotify")}</button>`
    }
  </div>`;
  const hint = {
    setup: "spotify.hint_setup",
    signed_out: "spotify.hint_signed_out",
    quota: "spotify.hint_quota",
    rate: "spotify.hint_rate",
    offline: "spotify.hint_offline",
    allowlist: "spotify.hint_allowlist",
    premium: "spotify.this_needs_premium",
  }[s.problem];
  const connect = s.problem === "setup" || s.problem === "signed_out";
  return html`<${Seen} /><div class="sp-gate">
    <${Icon} name="spotify" size=${28} />
    <b>${t(connect ? "spotify.not_connected" : "spotify.spotify_unavailable")}</b>
    ${hint && html`<span>${t(hint)}</span>`}
    ${connect && html`<button class="sp-pill on" onClick=${() => act(w, "connect")}><${Icon} name="computer" size=${18} />${t("spotify.connect_on_the_pc")}</button>`}
  </div>`;
}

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
          <span class="sp-t" data-fit="0.8">${item.name}</span>
          <span class="sp-s" data-fit="0.8">${item.explicit && html`<span class="sp-e" aria-label=${t("spotify.explicit")}>E</span>`}${item.sub}</span>
        </span>
        ${item.dur > 0 && html`<span class="sp-dur">${clock(item.dur)}</span>`}
        ${!song && html`<${Icon} name="chevron-right" size=${18} />`}
      </button>
      ${
        !item.local &&
        html`<button class="sp-icon" aria-label=${t("spotify.more_options")} aria-expanded=${open} onClick=${() => setOpen(!open)}>
        <${Icon} name="more" size=${22} />
      </button>`
      }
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
    ${item.spot > 0 && chip("arrow-up", t("spotify.play_next"), () => act(w, "play_next", { uri: item.uri, spot: item.spot }))}
    ${item.spot != null && chip("x", t("spotify.remove_from_queue"), () => act(w, "unqueue", { uri: item.uri, spot: item.spot }))}
    ${song && item.spot == null && chip("queue", t("spotify.add_to_queue"), () => act(w, "queue", { uri: item.uri }))}
    ${
      now != null &&
      chip(
        song ? (now ? "heart-fill" : "heart") : item.type === "artist" ? (now ? "user-unfollow" : "user-follow") : now ? "check" : "plus",
        t(
          song
            ? now
              ? "spotify.liked"
              : "spotify.like"
            : item.type === "artist"
              ? now
                ? "spotify.following"
                : "spotify.follow"
              : now
                ? "spotify.in_library"
                : "spotify.add_to_library"
        ),
        () => {
          setSaved(!now);
          act(w, keep, { uri: item.uri, mode: now ? "remove" : "add" });
        },
        now
      )
    }
    ${song && item.type === "track" && chip("playlist-add", t("spotify.add_to_playlist"), () => onOpen({ type: "add", uri: item.uri, name: item.name }))}
    ${song && editable && within && chip("trash", t("spotify.remove_from_playlist"), () => act(w, "remove", { playlist: within, uri: item.uri }))}
    ${item.album && chip("album", t("spotify.album"), () => onOpen({ type: "album", uri: item.album }))}
    ${item.artist && chip("user", t("spotify.artist"), () => onOpen({ type: "artist", uri: item.artist }))}
  </div>`;
}

function Rows({ w, list, within, editable, onOpen, numbered, current }) {
  return html`<ul class="sp-rows">
    ${list.items.map(
      (item, i) => html`<${Row} key=${item.uri + i} w=${w} item=${item} within=${within} editable=${editable}
      onOpen=${onOpen} index=${numbered ? i + 1 : null} playing=${current && item.uri === current} />`
    )}
    ${list.more && html`<li><button class="sp-pill sp-moreload" onClick=${list.more}>${t("spotify.show_more")}</button></li>`}
  </ul>`;
}

function Cards({ list, onPick, titles = true, fit = [] }) {
  return html`<div class="sp-cards" ref=${fit[0]} style=${fit[1]}>
    ${list.items.map(
      (item, i) => html`<button key=${item.uri + i} class="sp-card" onClick=${() => !editing.value && onPick(item)}
      aria-label=${[item.name, item.sub].filter(Boolean).join(", ")}>
      <${Art} item=${item} size=${160} />
      ${titles && html`<span class="sp-t" data-fit="0.8">${item.name}</span><span class="sp-s" data-fit="0.8">${item.sub}</span>`}
    </button>`
    )}
    ${list.more && html`<button class="sp-card sp-cardmore" onClick=${list.more}><${Icon} name="plus" size=${28} /><span class="sp-s" data-fit="0.8">${t("spotify.show_more")}</span></button>`}
  </div>`;
}

function Status({ list, icon, empty }) {
  if (list.error) return html`<${Problem} error=${list.error} />`;
  if (list.loading) return html`<div class="sp-skeleton" aria-busy="true">${[0, 1, 2, 3].map((i) => html`<span key=${i} />`)}</div>`;
  if (!list.items.length) return html`<${Empty} icon=${icon} title=${empty} />`;
  return null;
}

const VIEW_LABEL = {
  playlists: "spotify.playlists",
  tracks: "spotify.liked_songs",
  albums: "spotify.albums",
  artists: "spotify.artists",
  shows: "spotify.podcasts",
  episodes: "spotify.episodes",
  recent: "spotify.recently_played",
  top_tracks: "spotify.top_tracks",
  top_artists: "spotify.top_artists",
};
const VIEW_ICON = {
  playlists: "list",
  tracks: "heart",
  albums: "album",
  artists: "user",
  shows: "mic",
  episodes: "mic",
  recent: "history",
  top_tracks: "trophy",
  top_artists: "trophy",
};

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
  const facts = [
    head.sub,
    head.count != null && songs(head.count),
    head.followers != null && t("spotify.n_followers", { n: head.followers.toLocaleString(locale()) }),
    ...(head.genres ?? []),
  ].filter(Boolean);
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
          ${
            keep != null &&
            html`<button class=${`sp-pill${keep ? " on" : ""}`} aria-pressed=${!!keep}
            onClick=${() => {
              setSaved(!keep);
              act(w, keepAction, { uri, mode: keep ? "remove" : "add" });
            }}>
            <${Icon} name=${kind === "artist" ? (keep ? "user-unfollow" : "user-follow") : keep ? "check" : "plus"} size=${18} />${t(keepLabel)}</button>`
          }
        </div>
      </div>
    </div>
    ${
      kind === "artist"
        ? html`<h4 class="sp-sub">${t("spotify.albums_and_singles")}</h4><${Cards} list=${list} onPick=${onOpen} />`
        : html`<${Rows} w=${w} list=${list} within=${uri} editable=${head.editable} onOpen=${onOpen} numbered=${kind === "album"} current=${sp().uri} />`
    }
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
      <button class="sp-pill" disabled=${!name.trim()} onClick=${() => {
        act(w, "new_playlist", { name, uri });
        done();
      }}>
        <${Icon} name="plus" size=${18} />${t("spotify.create")}</button>
    </div>
    ${
      blocked ||
      html`<ul class="sp-rows">${own.map(
        (p) => html`<li key=${p.uri} class=${`sp-row sp-pick${picked.includes(p.uri) ? " now" : ""}`}>
      <button class="sp-hit" role="checkbox" aria-checked=${picked.includes(p.uri)} onClick=${() => toggle(p.uri)}>
        <${Art} item=${p} size=${44} />
        <span class="sp-text"><span class="sp-t" data-fit="0.8">${p.name}</span><span class="sp-s" data-fit="0.8">${p.count != null ? songs(p.count) : ""}</span></span>
        <span class="sp-tick"><${Icon} name=${picked.includes(p.uri) ? "check" : "plus"} size=${20} /></span>
      </button></li>`
      )}
      ${list.more && html`<li><button class="sp-pill sp-moreload" onClick=${list.more}>${t("spotify.show_more")}</button></li>`}</ul>`
    }
    <div class="sp-footer">
      <button class="sp-pill on" disabled=${!picked.length} onClick=${() => {
        act(w, "add_to", { playlists: picked, uri });
        done();
      }}>
        <${Icon} name="playlist-add" size=${18} />${picked.length > 1 ? t("spotify.add_to_n_playlists", { n: picked.length }) : t("spotify.add")}</button>
    </div>
  </div>`;
}

const TYPE_LABEL = {
  track: "spotify.songs",
  artist: "spotify.artists",
  album: "spotify.albums",
  playlist: "spotify.playlists",
  show: "spotify.podcasts",
  episode: "spotify.episodes",
};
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
    ${
      best &&
      html`<button class="sp-best" onClick=${() => !editing.value && (SONGS.includes(best.type) ? act(w, "play", { uri: best.uri }) : onOpen(best))}>
      <${Art} item=${best} size=${96} big />
      <span class="sp-text"><span class="sp-t" data-fit="0.8">${best.name}</span><span class="sp-s" data-fit="0.8">${[t(ONE_LABEL[best.type] ?? TYPE_LABEL[best.type] ?? "spotify.song"), best.sub].filter(Boolean).join(" · ")}</span></span>
    </button>`
    }
    ${groups.map(
      ([k, items]) => html`<section key=${k}>
      <h4 class="sp-sub">${t(TYPE_LABEL[k])}</h4>
      ${SONGS.includes(k) || k === "artist" ? html`<${Rows} w=${w} list=${{ items }} onOpen=${onOpen} />` : html`<${Cards} list=${{ items }} onPick=${onOpen} />`}
    </section>`
    )}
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
    ${
      types.length > 1 &&
      html`<div class="sp-chips">${types.map(
        (k) => html`<button key=${k} class=${`sp-pill${only === k ? " on" : ""}`}
      aria-pressed=${only === k} onClick=${() => setOnly(only === k ? null : k)}>${t(TYPE_LABEL[k])}</button>`
      )}</div>`
    }
    <${Results} w=${w} q=${q.trim()} types=${shown} onOpen=${onOpen} />
  </div>`;
}

function QueueView({ w, onOpen }) {
  const s = sp();
  const data = useOne("queue", { at: s.uri, rev: s.rev }, 15_000);
  if (!data) return html`<div class="sp-skeleton" aria-busy="true"><span /><span /><span /></div>`;
  const items = data.items ?? [];
  const added = items.filter((i) => i.added);
  const rest = items.filter((i) => !i.added);
  const then = s.desktopMode && s.context?.name ? t("spotify.next_from", { name: s.context.name }) : t(added.length ? "spotify.up_next" : "spotify.next_in_queue");
  return html`<div class="sp-queue">
    ${
      data.current &&
      html`<h4 class="sp-sub">${t("spotify.now_playing")}</h4>
      <ul class="sp-rows"><${Row} w=${w} item=${data.current} onOpen=${onOpen} playing /></ul>`
    }
    ${added.length > 0 && html`<h4 class="sp-sub">${t("spotify.next_in_queue")}</h4><${Rows} w=${w} list=${{ items: added, more: null }} onOpen=${onOpen} />`}
    ${
      rest.length > 0 &&
      html`<h4 class="sp-sub">${then}</h4>
      <${Rows} w=${w} list=${{ items: rest, more: null }} onOpen=${onOpen} />`
    }
    ${
      !items.length &&
      html`<h4 class="sp-sub">${t("spotify.next_in_queue")}</h4>
      <${Empty} icon="queue" title=${t("spotify.queue_is_empty")} hint=${t("spotify.queue_empty_hint")} />`
    }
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
    onPointerDown=${(e) => {
      if (editing.value) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      setDrag(at(e));
    }}
    onPointerMove=${(e) => drag !== null && setDrag(at(e))}
    onPointerUp=${(e) => {
      if (drag === null) return;
      const level = at(e);
      setDrag(null);
      act(w, "volume_to", { level });
      guess(["spotify", "volume"], level / 100);
    }}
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
  if (!devices.length)
    return html`<i class="sp-seen" ref=${ref} aria-hidden="true"></i><${Empty} icon="devices" title=${t("spotify.no_device_found")} hint=${t("spotify.no_device_hint")} />`;
  return html`<ul class="sp-rows sp-devices" ref=${ref}>
    ${devices.map(
      (d) => html`<li key=${d.id} class=${`sp-row sp-device${d.active ? " now" : ""}`}>
      <button class="sp-hit" disabled=${d.restricted} aria-pressed=${d.active} onClick=${() => !d.active && act(w, "device", { device: d.id })}>
        <span class="sp-devicon"><${Icon} name=${DEVICE_ICON[d.type] ?? "speaker"} size=${24} /></span>
        <span class="sp-text"><span class="sp-t" data-fit="0.8">${d.name}</span>
          <span class="sp-s" data-fit="0.8">${d.active ? t("spotify.playing_here") : d.restricted ? t("spotify.cant_be_controlled") : t("spotify.tap_to_play_here")}</span></span>
      </button>
      ${volume && d.active && d.volume_ok && html`<${Volume} w=${w} level=${s.volume != null ? Math.round(s.volume * 100) : d.volume} />`}
    </li>`
    )}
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
  const title =
    top.type === "view"
      ? t(VIEW_LABEL[top.view] ?? "spotify.library")
      : top.type === "search"
        ? t("spotify.search")
        : top.type === "add"
          ? t("spotify.add_name_to", { name: top.name || t("spotify.this_song") })
          : top.name || t(VIEW_LABEL[top.type + "s"] ?? "spotify.library");
  return html`<div class="sheet-body sp-sheet">
    <${Mark} title=${title} onBack=${back} />
    <div class="sp-scroll" ref=${body}>
      <${Gate} w=${w}>
        ${
          top.type === "view"
            ? html`<${LibraryView} key=${stack.length} w=${w} view=${top.view} range=${top.range} onOpen=${open} />`
            : top.type === "search"
              ? html`<${SearchView} w=${w} types=${top.types} onOpen=${open} />`
              : top.type === "add"
                ? html`<${AddView} w=${w} uri=${top.uri} done=${() => (back ? back() : window.DashHub.closeSheet())} />`
                : top.type === "queue"
                  ? html`<${QueueView} w=${w} onOpen=${open} />`
                  : html`<${ItemView} key=${top.uri} w=${w} uri=${top.uri} onOpen=${open} />`
        }
      <//>
    </div>
  </div>`;
}

const browse = (w, start) => openSheet(Browser, { w, start });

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
  const rows = layout === "list" || songs || view.endsWith("artists");
  const fit = useCoverGrid(blocked || rows ? 0 : list.items.length, { min: 90, ideal: 140, scroll: layout === "shelf" ? "horizontal" : "vertical", cover: ".sp-art" });
  return html`<div class=${`sp-tile l-${layout}`}>
    <${Mark} title=${title} sub=${list.first?.total ?? undefined} onTitle=${() => browse(w, { type: "view", view, range: w.range })} />
    ${
      blocked ||
      (rows
        ? html`<${Rows} w=${w} list=${shown} within=${list.first?.context} onOpen=${open} numbered=${view === "top_tracks"} current=${sp().uri} />`
        : html`<${Cards} list=${shown} onPick=${open} titles=${w.titles !== false} fit=${fit} />`)
    }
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
        <span class="sp-name" data-fit="0.8">${head?.name ?? t("spotify.playlist")}</span><${Icon} name="chevron-right" size=${16} />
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
  return html`<${Gate} w=${w}>${
    w.design === "next"
      ? html`<${NextCard} w=${w} />`
      : html`<div class="sp-tile l-list">
    <${Mark} title=${t("spotify.up_next")} onTitle=${() => browse(w, { type: "queue" })} />
    <${QueueView} w=${w} onOpen=${(item) => browse(w, item)} />
  </div>`
  }<//>`;
}

function NextCard({ w }) {
  const s = sp();
  const data = useOne("queue", { at: s.uri, rev: s.rev }, 15_000);
  const next = data?.items?.[0];
  return html`<button class="sp-next" onClick=${() => !editing.value && browse(w, { type: "queue" })}>
    <span class="sp-kicker">${t("spotify.next_up")}<${Badge} /></span>
    ${
      next
        ? html`<span class="sp-nextitem"><${Art} item=${next} size=${64} /><span class="sp-text"><span class="sp-t" data-fit="0.8">${next.name}</span><span class="sp-s" data-fit="0.8">${next.sub}</span></span></span>`
        : html`<span class="sp-s" data-fit="0.8">${data ? t("spotify.queue_is_empty") : "…"}</span>`
    }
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

// Jam: a shared session friends join from their phone. The code stays white on black so any camera reads it.

function useTicking(ms) {
  const [tick, setTick] = useState(0);
  const [ref, shown] = useInView();
  useEffect(() => {
    if (!shown) return;
    const id = setInterval(() => document.visibilityState === "visible" && setTick((n) => n + 1), ms);
    return () => clearInterval(id);
  }, [shown]);
  return [ref, tick];
}

function JamCode({ jam, big, onOpen }) {
  const img = html`<img src=${`/p/spotify/jam_code?k=${encodeURIComponent(jam.link)}`} alt=${t("spotify.jam_scan")} />`;
  if (big) return html`<figure class="sp-qr big">${img}<figcaption>${t("spotify.jam_scan")}</figcaption></figure>`;
  return html`<button class="sp-qr" aria-label=${t("spotify.jam_scan_bigger")} onClick=${onOpen}>${img}<span>${t("spotify.jam_scan")}</span></button>`;
}

function JamSheet({ w }) {
  const jam = useOne("jam", { rev: sp().rev }, 10_000);
  return html`<div class="sheet-body sp-sheet">
    <${Mark} title=${t("spotify.jam")} />
    <div class="sp-jamsheet">${jam?.link ? html`<${JamCode} jam=${jam} big />` : html`<${Empty} icon="group" title=${t("spotify.jam_ended")} />`}</div>
  </div>`;
}

function Jam({ w }) {
  const [ref, tick] = useTicking(10_000);
  const list = useList("jam", { n: tick }, 8_000);
  const jam = list.first;
  const showCode = w.code !== false;
  const body = list.error
    ? html`<${Problem} error=${list.error} icon="group" />`
    : !jam
      ? html`<div class="sp-skeleton" aria-busy="true"><span /><span /></div>`
      : !jam.active
        ? html`<div class="sp-jamidle">
        <span class="sp-jamring"><${Icon} name="group" size=${30} /></span>
        <b>${t("spotify.jam_idle_title")}</b>
        <span>${t("spotify.jam_idle_hint")}</span>
        <button class="sp-pill on" onClick=${() => act(w, "jam", { state: "on" })}><${Icon} name="play" size=${18} />${t("spotify.jam_start")}</button>
      </div>`
        : html`<div class=${`sp-jam${showCode && jam.link ? " coded" : ""}`}>
        ${showCode && jam.link && html`<${JamCode} jam=${jam} onOpen=${() => !editing.value && openSheet(JamSheet, { w })} />`}
        <ul class="sp-rows sp-members">
          ${jam.members.map(
            (m, i) => html`<li key=${m.id} class="sp-row"><div class="sp-line">
            <span class="sp-hit sp-member">
              <${Art} item=${{ type: "artist", art: m.art }} size=${40} />
              <span class="sp-text"><span class="sp-t" data-fit="0.8">${m.name}</span>
                <span class="sp-s" data-fit="0.8">${[m.me && t("spotify.you"), i === 0 && t("spotify.jam_host")].filter(Boolean).join(" · ")}</span></span>
            </span>
            ${
              jam.owner &&
              !m.me &&
              html`<button class="sp-icon" aria-label=${t("spotify.jam_remove_name", { name: m.name })}
              onClick=${() => act(w, "jam_kick", { user: m.id })}><${Icon} name="user-unfollow" size=${20} /></button>`
            }
          </div></li>`
          )}
        </ul>
        <div class="sp-jamfoot">
          ${
            showCode &&
            jam.link &&
            html`<button class="sp-pill sp-jamshow" aria-label=${t("spotify.jam_scan_bigger")}
            onClick=${() => !editing.value && openSheet(JamSheet, { w })}><${Icon} name="grid" size=${18} /></button>`
          }
          ${
            jam.owner &&
            html`
            <button class=${`sp-pill${jam.queue_only ? " on" : ""}`} aria-pressed=${jam.queue_only}
              onClick=${() => act(w, "jam_rules", { queue_only: !jam.queue_only })}><${Icon} name="queue" size=${18} />${t("spotify.jam_queue_only_short")}</button>
            <button class=${`sp-pill${jam.volume_control ? " on" : ""}`} aria-pressed=${jam.volume_control}
              onClick=${() => act(w, "jam_rules", { volume_control: !jam.volume_control })}><${Icon} name="volume" size=${18} />${t("spotify.jam_volume_short")}</button>`
          }
          <button class="sp-pill sp-jamend" onClick=${() => act(w, "jam", { state: "off" })}>
            <${Icon} name=${jam.owner ? "stop" : "door"} size=${18} />${t(jam.owner ? "spotify.jam_stop" : "spotify.jam_leave")}</button>
        </div>
      </div>`;
  return html`<${Gate} w=${w}><div class="sp-tile" ref=${ref}>
    <${Mark} title=${t("spotify.jam")} sub=${jam?.active ? jam.members.length : undefined} />
    ${body}
  </div><//>`;
}

registerWidget("spotify.jam", Jam);

const stressed = (text) => text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? html`<b>${part}</b>` : part));

function Taste({ w }) {
  const list = useList("taste", {}, 3_600_000);
  const data = list.first;
  const body = list.error
    ? html`<${Problem} error=${list.error} icon="sparkle" />`
    : !data
      ? html`<div class="sp-skeleton" aria-busy="true"><span /><span /><span /></div>`
      : !data.identity
        ? html`<${Empty} icon="sparkle" title=${t("spotify.taste_empty")} />`
        : html`<div class="sp-taste">
        <p class="sp-identity">${stressed(data.identity)}</p>
        ${
          data.artists?.length > 0 &&
          html`<ul class="sp-faces" aria-label=${t("spotify.taste_artists")}>
          ${data.artists.map(
            (a) => html`<li key=${a.uri}><button class="sp-face" onClick=${() => act(w, "play", { uri: a.uri })}
            aria-label=${t("spotify.play_name", { name: a.name })}><${Art} item=${a} size=${56} /><span class="sp-s" data-fit="0.8">${a.name}</span></button></li>`
          )}
        </ul>`
        }
      </div>`;
  return html`<${Gate} w=${w}><div class="sp-tile">
    <${Mark} title=${t("spotify.taste")} />
    ${body}
  </div><//>`;
}

registerWidget("spotify.taste", Taste);

const SOLFEGE = { fr: "Do Ré Mi Fa Sol La Si", es: "Do Re Mi Fa Sol La Si", it: "Do Re Mi Fa Sol La Si", pt: "Dó Ré Mi Fá Sol Lá Si" };
const note = (key) => {
  const [, letter, mark] = /^([A-G])([#b]?)/.exec(key ?? "") ?? [];
  if (!letter) return key;
  const names = SOLFEGE[locale().slice(0, 2)]?.split(" ");
  return (names ? names["CDEFGAB".indexOf(letter)] : letter) + ({ "#": "♯", b: "♭" }[mark] ?? "");
};
const compact = (n) => new Intl.NumberFormat(locale(), { notation: "compact", maximumSignificantDigits: 2 }).format(n);

function About({ w }) {
  const s = sp();
  const list = useList("about", { at: s.uri }, 3_600_000, !!s.uri);
  const data = list.first;
  const song = data?.track;
  const who = data?.artist;
  const stat = (value, label, cls = "") => value != null && html`<div class=${`sp-stat ${cls}`}><b>${value}</b><span>${label}</span></div>`;
  const body = !s.uri
    ? html`<${Empty} icon="info" title=${t("spotify.about_empty")} />`
    : list.error
      ? html`<${Problem} error=${list.error} icon="info" />`
      : !data
        ? html`<div class="sp-skeleton" aria-busy="true"><span /><span /><span /></div>`
        : !song
          ? html`<${Empty} icon="info" title=${t("spotify.about_songs_only")} />`
          : html`<div class="sp-about">
        <button class="sp-abouthead" onClick=${() => act(w, "reveal", { uri: song.uri })} aria-label=${t("spotify.show_name_in_spotify", { name: song.name })}>
          <${Art} item=${{ type: "track", art: song.art }} size=${72} />
          <span class="sp-text">
            <span class="sp-t" data-fit="0.8">${song.name}</span>
            <span class="sp-s" data-fit="0.8">${who?.name ?? s.artist}</span>
            <span class="sp-tags">
              ${song.explicit && html`<span class="sp-e" aria-label=${t("spotify.explicit")}>E</span>`}
              ${song.lossless && html`<span class="sp-tag">${t("spotify.lossless")}</span>`}
              ${song.year && html`<span class="sp-s" data-fit="0.8">${song.year}</span>`}
            </span>
          </span>
        </button>
        <div class="sp-stats">
          ${stat(song.bpm, t("spotify.bpm"))}
          ${stat(
            song.key && t(song.mode === "minor" ? "spotify.key_minor" : "spotify.key_major", { note: note(song.key) }),
            [t("spotify.key"), song.camelot].filter(Boolean).join(" · "),
            "sp-key"
          )}
          ${stat(song.plays != null ? compact(song.plays) : null, t("spotify.plays"))}
        </div>
        ${
          who &&
          html`<button class="sp-aboutartist" onClick=${() => act(w, "reveal", { uri: who.uri })} aria-label=${t("spotify.show_name_in_spotify", { name: who.name })}>
          <${Art} item=${{ type: "artist", art: who.art }} size=${44} />
          <span class="sp-text">
            <span class="sp-t" data-fit="0.8">${who.name}${who.verified && html`<span class="sp-verified" aria-label=${t("spotify.verified")}><${Icon} name="check" size=${12} /></span>`}</span>
            <span class="sp-s" data-fit="0.8">${who.listeners != null ? t("spotify.monthly_listeners", { count: compact(who.listeners) }) : who.genres.join(", ")}</span>
          </span>
        </button>`
        }
        ${w.bio !== false && who?.bio && html`<p class="sp-bio">${who.bio}</p>`}
      </div>`;
  return html`<${Gate} w=${w}><div class="sp-tile">
    <${Mark} title=${t("spotify.about_song")} />
    ${body}
  </div><//>`;
}

registerWidget("spotify.about", About);

function NextLine() {
  const s = sp();
  const data = useOne("queue", { at: s.uri, rev: s.rev }, 15_000);
  const next = data?.items?.[0];
  return next ? t("spotify.then_name", { name: next.name }) : null;
}

const shuffleButton = (s) => ({
  icon: "shuffle",
  label: t(s.smart ? "spotify.smart_shuffle" : "spotify.shuffle"),
  active: s.shuffle,
  badge: s.smart ? "✦" : undefined,
  action: "spotify.shuffle",
  path: ["spotify", "shuffle"],
});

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
  art: (m) => (fallback() ? `/p/media/art?t=${encodeURIComponent(`${m.title}|${m.artist}`)}` : (sp().art ?? "")),
  get actions() {
    return fallback() ? MEDIA : SPOTIFY;
  },
  lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist ?? "", dur: m.dur ?? 0 })}`,
  hint: () => t(sp().desktopMode && !sp().connected ? (sp().desktopHint ?? "spotify.desktop_open") : "spotify.play_something_on_spotify"),
  badge: ({ w }) => html`<${Seen} /><${Badge} float />`,
  buttons: (m, w) => {
    const s = sp();
    if (!s.connected || fallback()) return [];
    const all = {
      shuffle: { ...shuffleButton(s), disabled: s.can?.shuffle === false },
      repeat: {
        icon: s.repeat === "track" ? "repeat-one" : "repeat",
        label: t("spotify.repeat"),
        active: !!s.repeat && s.repeat !== "off",
        action: "spotify.repeat",
        disabled: s.can?.repeat === false,
      },
      like: { icon: s.liked ? "heart-fill" : "heart", label: t(s.liked ? "spotify.liked" : "spotify.like"), active: s.liked, action: "spotify.like", path: ["spotify", "liked"] },
      add: { icon: "playlist-add", label: t("spotify.add_to_playlist"), onClick: () => browse(w, { type: "add", uri: s.uri, name: s.track }), disabled: s.kind !== "track" },
      queue: { icon: "queue", label: t("spotify.up_next"), onClick: () => player.sheet(w, source, "queue") },
      devices: { icon: "devices", label: t("spotify.devices"), onClick: () => player.sheet(w, source, "devices") },
      save: {
        icon: s.saved ? "check" : "album",
        label: t(s.saved ? "spotify.album_saved" : "spotify.save_album_short"),
        active: s.saved,
        action: "spotify.save",
        path: ["spotify", "saved"],
      },
      follow: {
        icon: s.following ? "user-unfollow" : "user-follow",
        label: t(s.following ? "spotify.following" : "spotify.follow"),
        active: s.following,
        action: "spotify.follow",
        path: ["spotify", "following"],
      },
    };
    return (w.controls ?? ["shuffle", "repeat", "like"]).map((k) => all[k]).filter(Boolean);
  },
  details: (m, w) => {
    const s = sp();
    const pick = fallback() ? [] : (w.details ?? []);
    return [
      pick.includes("album") && s.album && s.album !== s.track && s.album,
      pick.includes("context") && s.context?.name && t("spotify.from_name", { name: s.context.name }),
      pick.includes("device") && s.device && s.device,
      pick.includes("next") && html`<${NextLine} />`,
    ].filter(Boolean);
  },
  volume: () => (fallback() ? null : { control: "spotify.volume", level: sp().volume }),
  get panels() {
    return fallback() ? [] : PANELS;
  },
};

const PANELS = [
  {
    id: "queue",
    icon: "queue",
    get label() {
      return t("spotify.up_next");
    },
    render: ({ w }) => html`<div class="sp-panel"><${QueueView} w=${w} onOpen=${(item) => browse(w, item)} /></div>`,
  },
  {
    id: "devices",
    icon: "devices",
    get label() {
      return t("spotify.devices");
    },
    render: ({ w }) => html`<div class="sp-panel"><${DevicesView} w=${w} /></div>`,
  },
];

player.register("spotify.player", source);

player.extend((m) => {
  const s = state.value.spotify;
  if (!s?.connected || !String(m.app ?? "").includes("spotify")) return null;
  return [
    shuffleButton(s),
    { icon: s.repeat === "track" ? "repeat-one" : "repeat", label: t("spotify.repeat"), active: !!s.repeat && s.repeat !== "off", action: "spotify.repeat" },
    {
      icon: s.track === m.title && s.liked ? "heart-fill" : "heart",
      label: t("spotify.like"),
      active: s.track === m.title && s.liked,
      action: "spotify.like",
      path: ["spotify", "liked"],
    },
  ];
});
