const { live: state = window.DashHub.state, t, player } = window.DashHub;

const kodi = () => state.value.kodi;

player.register("kodi.player", {
  read: () => kodi(),
  path: () => ["kodi"],
  art: (m) => (m.art ? `/p/kodi/art?k=${encodeURIComponent(m.key)}` : ""),
  actions: { toggle: "kodi.command", next: "kodi.command", prev: "kodi.command", seek: "kodi.seek" },
  params: (w, name) => ({ command: { toggle: "play_pause", next: "next", prev: "previous" }[name] }),
  lyrics: (m) => (m.music ? `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist, dur: m.dur })}` : undefined),
  hint: () => t(kodi()?.connected ? "kodi.play_something" : "kodi.see_extensions"),
});
