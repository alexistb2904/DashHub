const { effect, live: state = window.DashHub.state, ambient, player, t } = window.DashHub;

const art = (m) => `/p/media/art?t=${encodeURIComponent(`${m.title}|${m.artist}`)}`;

const source = {
  read: () => state.value.media,
  localAudio: true,
  path: () => ["media"],
  volume: () => ({ control: "windows.volume", level: state.value.windows?.volume }),
  art,
  actions: { toggle: "media.toggle", next: "media.next", prev: "media.prev", seek: "media.seek" },
  lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist ?? "", dur: m.dur ?? 0 })}`,
  hint: (big) => t(big ? "media.play_something_on_spotify_or_in" : "media.play_something_on_spotify_or_in_2"),
};

player.register("media.player", source);
player.registerLyrics("media.lyrics", source);

let tinted = "";
effect(() => {
  const m = state.value.media;
  if (!m?.has || !m.ambient) {
    tinted = "";
    ambient.value = null;
    return;
  }
  const key = `${m.title}|${m.artist}`;
  if (key === tinted) return;
  tinted = key;
  const img = new Image();
  img.onload = () => {
    if (tinted !== key) return;
    const ctx = Object.assign(document.createElement("canvas"), { width: 24, height: 24 }).getContext("2d");
    ctx.drawImage(img, 0, 0, 24, 24);
    const px = ctx.getImageData(0, 0, 24, 24).data;
    let r = 0,
      g = 0,
      b = 0,
      total = 0;
    for (let i = 0; i < px.length; i += 4) {
      const max = Math.max(px[i], px[i + 1], px[i + 2]),
        min = Math.min(px[i], px[i + 1], px[i + 2]);
      const weight = (max - min) ** 2 + 1;
      r += px[i] * weight;
      g += px[i + 1] * weight;
      b += px[i + 2] * weight;
      total += weight;
    }
    ambient.value = `rgb(${Math.round(r / total)} ${Math.round(g / total)} ${Math.round(b / total)})`;
  };
  img.src = art(m);
});
