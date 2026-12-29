// The music apps DashHub drives on the PC share one player, one library and one search. An extension names its app and gives nothing else.
const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, Icon, Empty, openSheet, run, t, TextField, useCoverGrid } = window.DashHub;
const { useState, useEffect, useRef } = hooks;

const ICON = { track: "music", album: "album", artist: "user", playlist: "list" };
const VIEW = {
  playlists: ["list", "shared.music_playlists"],
  tracks: ["heart", "shared.music_songs"],
  albums: ["album", "shared.music_albums"],
  artists: ["user", "shared.music_artists"],
  recent: ["history", "shared.music_recent"],
  queue: ["queue", "shared.music_queue"],
};
const ROWS = ["tracks", "artists", "queue"];
const GROUPS = [
  ["track", "shared.music_tracks"],
  ["artist", "shared.music_artists"],
  ["album", "shared.music_albums"],
  ["playlist", "shared.music_playlists"],
];
const MEDIA = { toggle: "media.toggle", next: "media.next", prev: "media.prev", seek: "media.seek" };
const HINTS = ["closed", "unlinked", "starting", "signed_out", "token", "hidden", "yt_closed", "yt_server", "yt_pair"];
const OPENS = { closed: "shared.music_open", unlinked: "shared.music_connect", yt_closed: "shared.music_open", yt_pair: "shared.music_connect" };
const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

const seen = new Map();

async function load(url, name) {
  const hit = seen.get(url);
  if (hit && Date.now() - hit.at < 60_000) return hit.data;
  const r = await fetch(url);
  const data = await r.json().catch(() => ({}));
  if (r.status === 403) throw new Error(t("shared.music_view_only", { app: name }));
  if (!r.ok) throw Object.assign(new Error(data.error || t("shared.music_not_answering", { app: name })), { again: data.problem !== "unsupported" });
  seen.set(url, { at: Date.now(), data });
  while (seen.size > 60) seen.delete(seen.keys().next().value);
  return data;
}

// Google refuses pictures at random (429) to a page served from 127.0.0.1.
function Art({ item, size }) {
  return html`<span class=${`mu-art${item.type === "artist" ? " round" : ""}`} style=${size && { "--s": `${size}px` }}>
		<${Icon} name=${ICON[item.type] ?? "music"} size=${size ? Math.round(size / 2) : 28} />
		${item.art && html`<img src=${item.art} referrerpolicy="no-referrer" alt="" loading="lazy" decoding="async" onError=${(e) => e.currentTarget.remove()} />`}
	</span>`;
}

function Status({ list, icon }) {
  if (list.error) return html`<${Empty} icon=${icon} title=${list.error} />`;
  if (!list.pages.length) return html`<div class="mu-skeleton" aria-busy="true"><span /><span /><span /></div>`;
  return list.items.length ? null : html`<${Empty} icon=${icon} title=${t("shared.music_empty")} />`;
}

function app({ id, name, owns }) {
  const { player } = window.DashHub;
  const now = () => state.value[id] ?? {};
  const example = (key) => now().examples?.[key];
  const act = (w, action, params) => !editing.value && run(w, `${id}.${action}`, params);

  function useList(route, params, key) {
    const given = example(key);
    const ready = now().connected && !given;
    const url = `/p/${id}/${route}?${new URLSearchParams({ ...params, rev: now().rev ?? 0 })}`;
    const [got, setGot] = useState({ url: "", pages: [], error: null });
    const more = (page) =>
      load(page ? `${url}&page=${encodeURIComponent(page)}` : url, name).then(
        (data) => setGot((old) => ({ url, error: null, pages: page && old.url === url ? [...old.pages, data] : [data] })),
        (e) => setGot((old) => ({ url, error: e.message, again: e.again, pages: page && old.url === url ? old.pages : [] }))
      );
    useEffect(() => {
      if (ready) more("");
    }, [url, ready]);
    useEffect(() => {
      if (!ready || !got.again || got.pages.length || got.url !== url) return;
      const timer = setTimeout(more, 5000, "");
      return () => clearTimeout(timer);
    }, [got, url, ready]);
    const pages = given ? [given] : got.url === url ? got.pages : [];
    const next = pages.at(-1)?.next;
    return {
      pages,
      items: pages.flatMap((p) => p.items ?? []),
      within: pages[0]?.within,
      error: !pages.length && got.url === url ? got.error : null,
      more: next ? () => more(next) : null,
    };
  }

  // What comes next changes with the song.
  const useShelf = (view) => useList("browse", view === "queue" ? { view, now: now().uri ?? "" } : { view }, view);

  function Gate({ w, children }) {
    const s = state.value[id];
    if (!s) return html`<${Empty} icon=${id} title=${t("shared.music_off", { app: name })} hint=${t("shared.music_off_hint")} />`;
    if (s.connected) return children;
    const open = OPENS[s.problem];
    return html`<div class="mu-gate">
			<${Icon} name=${id} size=${28} />
			<b>${t("shared.music_not_connected", { app: name })}</b>
			<span>${t(`shared.music_${HINTS.includes(s.problem) ? s.problem : "not_answering"}`, { app: name })}</span>
			${open && html`<button class="mu-pill on" onClick=${() => act(w, "connect")}><${Icon} name=${id} size=${18} />${t(open, { app: name })}</button>`}
		</div>`;
  }

  function Row({ w, item, onPick }) {
    const [more, setMore] = useState(false);
    const current = item.uri === now().uri;
    const chip = (icon, label, action, params) =>
      html`<button class="mu-pill" onClick=${() => (setMore(false), act(w, action, { uri: item.uri, ...params }))}><${Icon} name=${icon} size=${18} />${t(label)}</button>`;
    return html`<li>
			<div class="mu-line">
				<button class=${`mu-row${current ? " now" : ""}`} onClick=${onPick}>
					<${Art} item=${item} size=${44} />
					<span class="mu-text"><span class="mu-t" data-fit="0.8">${item.name}</span>${item.sub && html`<span class="mu-s" data-fit="0.8">${item.sub}</span>`}</span>
					${item.dur > 0 && html`<span class="mu-dur">${clock(item.dur)}</span>`}
					${item.type !== "track" && html`<${Icon} name="chevron-right" size=${18} />`}
				</button>
				${item.type === "track" && !current && now().can?.includes("queue") && html`<button class="mu-back" aria-label=${t("shared.music_more_options")} aria-expanded=${more} onClick=${() => setMore(!more)}><${Icon} name="more" size=${22} /></button>`}
			</div>
			${
        more &&
        html`<div class="mu-options">
				${chip("arrow-up", "shared.music_play_next", "play_next", item.spot == null ? {} : { spot: item.spot })}
				${item.spot == null ? chip("queue", "shared.music_add_to_queue", "queue") : chip("x", "shared.music_remove_from_queue", "unqueue", { spot: item.spot })}
			</div>`
      }
		</li>`;
  }

  function Rows({ w, list, onOpen }) {
    const pick = (item, i) => (item.type === "track" ? act(w, "play", { uri: item.uri, within: list.within ?? "", at: i }) : !editing.value && onOpen(item));
    return html`<ul class="mu-rows">
			${list.items.map((item, i) => html`<${Row} key=${item.uri + i} w=${w} item=${item} onPick=${() => pick(item, i)} />`)}
			${list.more && html`<li><button class="mu-pill" onClick=${list.more}>${t("shared.music_more")}</button></li>`}
		</ul>`;
  }

  function Cards({ list, onOpen, fit = [] }) {
    return html`<div class="mu-cards" ref=${fit[0]} style=${fit[1]}>
			${list.items.map(
        (item, i) => html`<button key=${item.uri + i} class="mu-card" onClick=${() => !editing.value && onOpen(item)}>
				<${Art} item=${item} /><span class="mu-t" data-fit="0.8">${item.name}</span>${item.sub && html`<span class="mu-s" data-fit="0.8">${item.sub}</span>`}
			</button>`
      )}
			${list.more && html`<button class="mu-pill" onClick=${list.more}>${t("shared.music_more")}</button>`}
		</div>`;
  }

  function View({ w, view, onOpen }) {
    const list = useShelf(view);
    return (
      Status({ list, icon: VIEW[view][0] }) ?? (ROWS.includes(view) ? html`<${Rows} w=${w} list=${list} onOpen=${onOpen} />` : html`<${Cards} list=${list} onOpen=${onOpen} />`)
    );
  }

  function Item({ w, item }) {
    const list = useList("item", { uri: item.uri }, item.uri);
    return html`<div class="mu-hero">
				<${Art} item=${item} size=${120} />
				<div class="mu-text"><h3>${item.name}</h3>${item.sub && html`<p class="mu-s">${item.sub}</p>`}
					<button class="mu-pill on" onClick=${() => act(w, "play", { uri: item.uri })}><${Icon} name="play" size=${18} />${t("shared.player_play")}</button></div>
			</div>
			${Status({ list, icon: "music" }) ?? html`<${Rows} w=${w} list=${list} />`}`;
  }

  function Sheet({ w, start }) {
    const [nav, setNav] = useState({ start, item: start.item });
    // The sheet layer keeps this component between openings: another start goes back to it.
    const item = nav.start === start ? nav.item : start.item;
    const body = useRef(null);
    useEffect(() => body.current?.scrollTo(0, 0), [item]);
    return html`<div class="sheet-body mu-sheet">
			${
        start.view &&
        html`<div class="mu-head">
				${item && html`<button class="mu-back" aria-label=${t("shared.music_back")} onClick=${() => setNav({ start, item: null })}><${Icon} name="chevron-left" size=${24} /></button>`}
				<span class="mu-name">${t(VIEW[start.view][1])}</span>
			</div>`
      }
			<div class="mu-scroll" ref=${body}><${Gate} w=${w}>
				${item ? html`<${Item} key=${item.uri} w=${w} item=${item} />` : html`<${View} w=${w} view=${start.view} onOpen=${(next) => setNav({ start, item: next })} />`}
			<//></div>
		</div>`;
  }

  const open = (w, start) => openSheet(Sheet, { w, start });

  function Library({ w }) {
    const view = VIEW[w.view] ? w.view : "playlists";
    const layout = w.layout || "grid";
    const list = useShelf(view);
    const rows = layout === "list" || ROWS.includes(view);
    const blocked = Status({ list, icon: VIEW[view][0] });
    const fit = useCoverGrid(blocked || rows ? 0 : list.items.length, { min: 90, ideal: 140, scroll: layout === "shelf" ? "horizontal" : "vertical", cover: ".mu-art" });
    const shown = { ...list, more: null };
    const show = (item) => open(w, { item });
    return html`<${Gate} w=${w}><div class=${`mu-tile${layout === "shelf" ? " shelf" : ""}`}>
			<button class="mu-head" onClick=${() => !editing.value && open(w, { view })}><span class="mu-name" data-fit="0.8">${t(VIEW[view][1])}</span><${Icon} name="chevron-right" size=${16} /></button>
			${blocked ?? (rows ? html`<${Rows} w=${w} list=${shown} onOpen=${show} />` : html`<${Cards} list=${shown} onOpen=${show} fit=${fit} />`)}
		</div><//>`;
  }

  function Results({ w, q, onOpen }) {
    const list = useList("search", { q }, "search");
    const groups = list.pages[0]?.groups ?? {};
    const shown = GROUPS.filter(([kind]) => groups[kind]?.length);
    if (!list.pages.length) return Status({ list, icon: "search" });
    if (!shown.length) return html`<${Empty} icon="search" title=${t("shared.music_no_result")} />`;
    return html`<div class="mu-results">${shown.map(
      ([kind, label]) => html`<section key=${kind}><h4>${t(label)}</h4>
			${kind === "track" || kind === "artist" ? html`<${Rows} w=${w} list=${{ items: groups[kind] }} onOpen=${onOpen} />` : html`<${Cards} list=${{ items: groups[kind] }} onOpen=${onOpen} />`}</section>`
    )}</div>`;
  }

  function Search({ w }) {
    const [typed, setTyped] = useState("");
    const [q, setQ] = useState("");
    useEffect(() => {
      const id = setTimeout(() => setQ(typed.trim()), 350);
      return () => clearTimeout(id);
    }, [typed]);
    return html`<${Gate} w=${w}><div class="mu-tile">
			<label class="mu-field"><${Icon} name="search" size=${20} /><${TextField} value=${typed} onInput=${setTyped} label=${t("shared.music_search")} placeholder=${t("shared.music_search_placeholder")} /></label>
			${q || example("search") ? html`<${Results} w=${w} q=${q} onOpen=${(item) => open(w, { item })} />` : html`<${Empty} icon="search" title=${t("shared.music_search_hint")} />`}
		</div><//>`;
  }

  const buttons = (s) => {
    const all = {
      shuffle: { icon: "shuffle", label: t("shared.music_shuffle"), active: !!s.shuffle, action: `${id}.shuffle`, path: [id, "shuffle"] },
      repeat: { icon: s.repeat === "one" ? "repeat-one" : "repeat", label: t("shared.music_repeat"), active: !!s.repeat && s.repeat !== "off", action: `${id}.repeat` },
      like: {
        icon: s.liked ? "heart-fill" : "heart",
        label: t(s.liked ? "shared.music_liked" : "shared.music_like"),
        active: !!s.liked,
        action: `${id}.like`,
        path: [id, "liked"],
      },
      dislike: { icon: s.disliked ? "thumb-down-fill" : "thumb-down", label: t("shared.music_dislike"), active: !!s.disliked, action: `${id}.dislike`, path: [id, "disliked"] },
    };
    return Object.fromEntries(Object.entries(all).filter(([key]) => s.can?.includes(key)));
  };

  // Without its link the app still shows what Windows knows of it, with the buttons every player has.
  const fallback = () => !(now().connected && now().track) && !!state.value.media?.has && owns(String(state.value.media.app ?? "").toLowerCase());
  const cover = (m) => `/p/media/art?t=${encodeURIComponent(`${m.title}|${m.artist}`)}`;
  const source = {
    id,
    read: () => {
      if (fallback()) return state.value.media;
      const s = now();
      return { has: !!s.track, title: s.track, artist: s.artist, playing: !!s.playing, pos: s.pos, dur: s.dur, at: s.at, app: id, can: { seek: !!s.can?.includes("seek") } };
    },
    path: () => [fallback() ? "media" : id],
    localAudio: true,
    art: (m) => (fallback() ? cover(m) : (now().art ?? "")),
    get actions() {
      return fallback() ? MEDIA : { toggle: `${id}.toggle`, next: `${id}.next`, prev: `${id}.prev`, seek: `${id}.seek` };
    },
    lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist ?? "", dur: m.dur ?? 0 })}`,
    hint: () => t("shared.music_play_something_in", { app: name }),
    empty: (w) => (now().connected ? null : html`<${Gate} w=${w} />`),
    buttons: (m, w) => {
      const link = OPENS[now().problem];
      if (link) return [{ icon: id, label: t(link, { app: name }), action: `${id}.connect` }];
      const all = now().connected && !fallback() ? buttons(now()) : {};
      return (w.controls ?? ["shuffle", "repeat", "like", "dislike"]).map((key) => all[key]).filter(Boolean);
    },
  };

  player.register(`${id}.player`, source);
  registerWidget(`${id}.library`, Library);
  registerWidget(`${id}.search`, Search);
  registerWidget(`${id}.queue`, ({ w }) => html`<${Library} w=${{ ...w, view: "queue" }} />`);
  player.extend((m) => {
    const from = String(m.app ?? "").toLowerCase();
    // On Linux an app made of web pages goes by the name of its browser engine: the title tells it apart.
    const ours = owns(from) || (/chrom|electron/.test(from) && now().track === m.title);
    return now().connected && ours ? Object.values(buttons(now())) : null;
  });
  const Hint = ({ about }) => html`<${Empty} icon=${id} title=${t(`shared.music_${about}`, { app: name })} />`;
  return { Gate, Art, Hint };
}

window.DashHub.music = { app };
