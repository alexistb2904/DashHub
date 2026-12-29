const { live: state = window.DashHub.state, t, player } = window.DashHub;

const players = () => state.value.plex_players ?? {};
const pick = (w) => (w.player ? w.player : (Object.keys(players()).find((id) => players()[id].playing) ?? Object.keys(players())[0]));

player.register("plex.player", {
  read: (w) => players()[pick(w)],
  path: (w) => ["plex_players", pick(w)],
  art: (m, w) => (m.art ? `/p/plex/art?player=${encodeURIComponent(pick(w))}&k=${encodeURIComponent(m.key)}` : ""),
  actions: { toggle: "plex.command", next: "plex.command", prev: "plex.command", seek: "plex.seek" },
  params: (w, name) => ({ player: pick(w), command: { toggle: "play_pause", next: "next", prev: "previous" }[name] }),
  lyrics: (m) => (m.music ? `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist, dur: m.dur })}` : undefined),
  hint: () => t(state.value.plex?.connected ? "plex.play_something" : "plex.see_extensions"),
});
