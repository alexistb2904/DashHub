const { html, live: state = window.DashHub.state, editing, registerWidget, Icon, Empty, run, t, openSheet, player, home } = window.DashHub;
const { Range, Button } = home.ui;

const rooms = () => state.value.sonos_rooms ?? {};
const groups = () => state.value.sonos_groups ?? {};
const valueOf = (v) => v?.value ?? v;
const pct = (n) => t("sonos.n_percent", { n: Math.round(n ?? 0) });
const live = (w, name, params) => !editing.value && run(w, `sonos.${name}`, params);
const groupOf = (w) => {
  const all = rooms();
  const id = w.room && all[w.room] ? w.room : (Object.keys(all).find((k) => all[k].coordinator && all[k].playing) ?? Object.keys(all).find((k) => all[k].coordinator));
  return all[id]?.group;
};

function line(id, r) {
  const g = groups()[r.group];
  const others = (g?.members ?? [])
    .filter((k) => k !== id)
    .map((k) => rooms()[k]?.name)
    .filter(Boolean);
  if (others.length) return t("sonos.with_rooms", { names: others.join(", ") });
  if (!g?.has) return t("sonos.nothing_playing");
  return [g.title, g.artist].filter(Boolean).join(" · ") + (g.playing ? "" : ` · ${t("sonos.paused")}`);
}

function GroupSheet({ w, id }) {
  const all = rooms();
  const me = all[id];
  if (!me) return html`<div class="sheet-body"><h2 class="sheet-title">${t("sonos.room_gone")}</h2></div>`;
  const others = Object.keys(all)
    .filter((k) => k !== id)
    .sort((a, b) => all[a].name.localeCompare(all[b].name));
  return html`
    <div class="sheet-body sonos-sheet">
      <h2 class="sheet-title">${t("sonos.play_room_with", { name: me.name })}</h2>
      <div class="sonos-choices">
        ${others.map((k) => {
          const on = all[k].group === me.group;
          return html`<${Button} key=${k} wide icon=${on ? "check" : "speaker"} text=${all[k].name} on=${on}
            onClick=${() => live(w, on ? "leave" : "join", on ? { room: k } : { room: k, to: id })} />`;
        })}
      </div>
    </div>`;
}

function Room({ w, id, r }) {
  const g = groups()[r.group];
  const art = g?.art ? `/p/sonos/art?group=${encodeURIComponent(r.group)}&k=${encodeURIComponent(g.key)}` : "";
  return html`
    <div class="sonos-room${r.playing ? " on" : ""}">
      <div class="sonos-room-head">
        ${
          art
            ? html`<img class="sonos-art" src=${art} alt="" loading="lazy" />`
            : html`<span class="sonos-art sonos-art-icon"><${Icon} name=${r.group !== id || g?.members?.length > 1 ? "group" : "speaker"} size=${20} /></span>`
        }
        <span class="sonos-room-text"><span class="sonos-room-name" data-fit="0.8">${r.name}</span><span class="sonos-room-state" data-fit="0.8">${line(id, r)}</span></span>
        ${
          Object.keys(rooms()).length > 1 &&
          html`<button class="sonos-round" aria-label=${t("sonos.play_room_with", { name: r.name })}
          onClick=${() => !editing.value && openSheet(GroupSheet, { w, id })}><${Icon} name="group" size=${20} /></button>`
        }
        ${
          g?.has &&
          html`<button class="sonos-round" aria-label=${t(r.playing ? "sonos.pause" : "sonos.play")}
          onClick=${() => live(w, "command", { room: id, command: "play_pause" })}><${Icon} name=${r.playing ? "pause" : "play"} size=${22} /></button>`
        }
      </div>
      ${
        r.volume != null &&
        html`
        <div class="sonos-room-volume">
          <button class="sonos-mute${r.muted ? " on" : ""}" aria-pressed=${Boolean(r.muted)} aria-label=${t("sonos.mute")}
            onClick=${() => live(w, "mute", { room: id })}><${Icon} name=${r.muted ? "volume-off" : "volume"} size=${18} /></button>
          <${Range} label=${t("sonos.volume_label")} value=${Math.round(r.volume * 100)} show=${pct} onSet=${(v) => live(w, "set_volume", { room: id, percent: v })} />
        </div>`
      }
    </div>`;
}

function Rooms({ w }) {
  const all = rooms();
  if (!state.value.sonos?.connected) return html`<${Empty} icon="speaker" title=${t("sonos.not_connected")} hint=${t("sonos.see_extensions")} />`;
  const picked = (w.rooms ?? []).map(valueOf);
  const ids = (picked.length ? picked : Object.keys(all)).filter((id) => all[id]);
  ids.sort((a, b) => all[b].playing - all[a].playing || all[a].name.localeCompare(all[b].name));
  if (!ids.length) return html`<${Empty} icon="speaker" title=${t("sonos.no_rooms")} hint=${t("sonos.see_extensions")} />`;
  return html`<div class="sonos-rooms" data-noswipe>${ids.map((id) => html`<${Room} key=${id} w=${w} id=${id} r=${all[id]} />`)}</div>`;
}

registerWidget("sonos.rooms", Rooms);

player.register("sonos.player", {
  read: (w) => groups()[groupOf(w)],
  path: (w) => ["sonos_groups", groupOf(w)],
  volume: (m, w) => ({ control: "sonos.volume", level: rooms()[w.room]?.volume }),
  art: (m, w) => (m.art ? `/p/sonos/art?group=${encodeURIComponent(groupOf(w))}&k=${encodeURIComponent(m.key)}` : ""),
  actions: { toggle: "sonos.command", next: "sonos.command", prev: "sonos.command", seek: "sonos.seek" },
  params: (w, name) => ({ room: w.room ?? "", command: { toggle: "play_pause", next: "next", prev: "previous" }[name] }),
  details: (m, w) => {
    const names = (m.members ?? []).map((k) => rooms()[k]?.name).filter(Boolean);
    return names.length > 1 ? [names.join(", ")] : [];
  },
  lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist ?? "", dur: m.dur ?? 0 })}`,
  hint: () => t(state.value.sonos?.connected ? "sonos.play_something" : "sonos.see_extensions"),
});
