const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Icon, Empty, openSheet, t, now, editing } = window.DashHub;

const jf = () => state.value.jellyfin;
const shelf = () => state.value.jellyfin_shelf ?? {};
const art = (item, h) => (item?.poster ? `/p/jellyfin/poster?id=${item.poster}&tag=${item.tag}&h=${h}` : null);
const clock = (s) => {
  const v = Math.max(0, Math.floor(s ?? 0));
  const h = Math.floor(v / 3600),
    m = Math.floor((v % 3600) / 60),
    sec = String(v % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
};

function subtitle(item) {
  if (!item) return "";
  if (item.season != null && item.episode != null) {
    const code = t("jellyfin.season_episode", { season: item.season, episode: item.episode });
    return item.name ? `${code} · ${item.name}` : code;
  }
  return item.name || (item.year ? String(item.year) : "");
}

function useTick(on) {
  const [, tick] = hooks.useState(0);
  hooks.useEffect(() => {
    if (!on) return;
    const id = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, [on]);
}

const position = (s) => {
  if (s.pos == null) return null;
  const pos = s.paused ? s.pos : s.pos + (now() - s.at);
  return s.dur ? Math.min(s.dur, pos) : pos;
};

function notReady() {
  const s = jf();
  if (!s) return html`<${Empty} icon="film" title=${t("jellyfin.jellyfin_is_off")} hint=${t("jellyfin.turn_it_on_in_extensions")} />`;
  if (!s.connected) return html`<${Empty} icon="film" title=${t("jellyfin.not_connected")} hint=${t("jellyfin.see_extensions")} />`;
  return null;
}

function Poster({ item, h, cls }) {
  const src = art(item, h);
  return html`
    <span class=${`jellyfin-poster ${cls ?? ""}`} aria-hidden="true">
      <span class="jellyfin-poster-name">${item?.title ?? ""}</span>
      ${src && html`<img src=${src} alt="" loading="lazy" decoding="async" onError=${(e) => e.currentTarget.remove()} />`}
    </span>`;
}

function Controls({ w, s, big }) {
  if (!s.control) return null;
  const go = (command) => !editing.value && run(w, "jellyfin.command", { command, session: s.id });
  const size = big ? 30 : 24;
  return html`
    <div class="jellyfin-controls">
      <button class="jellyfin-btn" aria-label=${t("jellyfin.previous")} onClick=${() => go("previous")}><${Icon} name="prev" size=${size} /></button>
      <button class="jellyfin-btn main" aria-label=${t(s.paused ? "jellyfin.play" : "jellyfin.pause")} onClick=${() => go("play_pause")}>
        <${Icon} name=${s.paused ? "play" : "pause"} size=${size + 4} />
      </button>
      <button class="jellyfin-btn" aria-label=${t("jellyfin.next")} onClick=${() => go("next")}><${Icon} name="next" size=${size} /></button>
    </div>`;
}

function Progress({ s }) {
  const pos = position(s);
  const ratio = pos != null && s.dur ? Math.min(1, pos / s.dur) : null;
  if (ratio == null) return null;
  return html`
    <div class="jellyfin-progress">
      <span class="jellyfin-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow=${Math.round(ratio * 100)}>
        <i style=${{ width: `${ratio * 100}%` }} />
      </span>
      <span class="jellyfin-time">${clock(pos)} / ${clock(s.dur)}</span>
    </div>`;
}

const who = (s) => [s.user, s.device].filter(Boolean).join(" · ");

function Session({ w, s, big }) {
  return html`
    <li class="jellyfin-session">
      <${Poster} item=${s.item} h=${big ? 360 : 240} />
      <div class="jellyfin-session-text">
        <b>${s.item.title}</b>
        <span>${subtitle(s.item)}</span>
        <small>${s.paused ? t("jellyfin.paused") : ""}${s.paused && who(s) ? " · " : ""}${who(s)}</small>
        <${Progress} s=${s} />
      </div>
      <${Controls} w=${w} s=${s} big=${big} />
    </li>`;
}

function SessionsSheet({ w }) {
  const s = jf() ?? {};
  const list = s.sessions ?? [];
  useTick(list.some((x) => !x.paused));
  return html`
    <div class="sheet-body jellyfin-sheet">
      <h2 class="sheet-title">${t("jellyfin.now_playing")}</h2>
      ${
        list.length
          ? html`<ul class="jellyfin-sessions">${list.map((x) => html`<${Session} key=${x.id} w=${w} s=${x} big=${true} />`)}</ul>`
          : html`<${Empty} icon="film" title=${t("jellyfin.nothing_is_playing")} />`
      }
    </div>`;
}

function Now({ w }) {
  const blocked = notReady();
  const list = jf()?.sessions ?? [];
  const s = list[0];
  useTick(!!s && !s.paused);
  if (blocked) return blocked;
  if (!s) return html`<${Empty} icon="film" title=${t("jellyfin.nothing_is_playing")} />`;
  return html`
    <div class=${`jellyfin-now${w.poster === false ? " bare" : ""}`}>
      ${w.poster !== false && html`<${Poster} item=${s.item} h=${360} cls="jellyfin-now-poster" />`}
      <div class="jellyfin-now-main">
        <button class="jellyfin-now-text" title=${t("jellyfin.show_everything_playing")} onClick=${() => openSheet(SessionsSheet, { w })}>
          <b>${s.item.title}</b>
          <span>${subtitle(s.item)}</span>
          <small>${s.paused ? t("jellyfin.paused") : who(s)}</small>
        </button>
        <${Progress} s=${s} />
        ${w.controls !== false && html`<${Controls} w=${w} s=${s} />`}
      </div>
      ${list.length > 1 && html`<span class="jellyfin-more">${t("jellyfin.n_more", { n: list.length - 1 })}</span>`}
    </div>`;
}

function ItemSheet({ w, id }) {
  const s = jf() ?? {};
  const all = [...(shelf().resume ?? []), ...(shelf().latest ?? [])];
  const item = all.find((i) => i.id === id);
  if (!item) return html`<div class="sheet-body"><h2 class="sheet-title">${t("jellyfin.no_longer_listed")}</h2></div>`;
  const facts = [item.year, item.minutes && t("jellyfin.n_min", { n: item.minutes }), item.progress && t("jellyfin.n_watched", { n: Math.round(item.progress * 100) })].filter(
    Boolean
  );
  return html`
    <div class="sheet-body jellyfin-item">
      <${Poster} item=${item} h=${720} cls="jellyfin-item-poster" />
      <div class="jellyfin-item-text">
        <h2 class="sheet-title">${item.title}</h2>
        ${subtitle(item) && html`<p class="sheet-sub">${subtitle(item)}</p>`}
        ${facts.length > 0 && html`<p class="jellyfin-facts">${facts.join(" · ")}</p>`}
        ${item.overview && html`<p class="jellyfin-overview">${item.overview}</p>`}
        ${
          (s.devices ?? []).length > 0 &&
          html`
          <div class="jellyfin-play-on">
            <span>${t("jellyfin.play_on")}</span>
            ${s.devices.map(
              (d) => html`
              <button key=${d.id} class="jellyfin-device" onClick=${() => !editing.value && run(w, "jellyfin.play_item", { item: item.id, session: d.id })}>
                <${Icon} name="tv" size=${20} />${d.name}
              </button>`
            )}
          </div>`
        }
      </div>
    </div>`;
}

const listOf = (w) => (w.list === "latest" ? "latest" : "resume");
const listTitle = (w) => t(w.list === "latest" ? "jellyfin.latest_additions" : "jellyfin.continue_watching");

function Card({ w, i, titles }) {
  return html`
    <button class="jellyfin-card" aria-label=${[i.title, subtitle(i)].filter(Boolean).join(", ")}
      onClick=${() => !editing.value && openSheet(ItemSheet, { w, id: i.id })}>
      <${Poster} item=${i} h=${360} />
      ${i.progress != null && html`<span class="jellyfin-bar on-card"><i style=${{ width: `${i.progress * 100}%` }} /></span>`}
      ${titles && html`<span class="jellyfin-card-title">${i.title}</span>`}
    </button>`;
}

function ListSheet({ w }) {
  const items = shelf()[listOf(w)] ?? [];
  return html`
    <div class="sheet-body jellyfin-list">
      <h2 class="sheet-title">${listTitle(w)}</h2>
      ${
        items.length
          ? html`<div class="jellyfin-grid">${items.map((i) => html`<${Card} key=${i.id} w=${w} i=${i} titles=${true} />`)}</div>`
          : html`<${Empty} icon="film" title=${t(w.list === "latest" ? "jellyfin.nothing_new" : "jellyfin.nothing_to_continue")} />`
      }
    </div>`;
}

function Shelf({ w }) {
  const blocked = notReady();
  if (blocked) return blocked;
  const s = jf();
  const items = shelf()[listOf(w)] ?? [];
  const title = listTitle(w);
  if (s.user_problem) return html`<${Empty} icon="user" title=${title} hint=${t(s.user_problem === "none" ? "jellyfin.pick_a_user" : "jellyfin.user_not_found")} />`;
  if (!items.length) return html`<${Empty} icon="film" title=${title} hint=${t(w.list === "latest" ? "jellyfin.nothing_new" : "jellyfin.nothing_to_continue")} />`;
  const titles = w.titles !== false;
  return html`
    <div class=${`jellyfin-shelf${titles ? " titles" : ""}`} role="group" aria-label=${title}>
      <button class="jellyfin-shelf-title" onClick=${() => !editing.value && openSheet(ListSheet, { w })}>
        <span>${title}</span><span class="jellyfin-count">${items.length}</span><${Icon} name="chevron-right" size=${16} />
      </button>
      <div class="jellyfin-row">${items.map((i) => html`<${Card} key=${i.id} w=${w} i=${i} titles=${titles} />`)}</div>
    </div>`;
}

registerWidget("jellyfin.now", Now);
registerWidget("jellyfin.shelf", Shelf);
