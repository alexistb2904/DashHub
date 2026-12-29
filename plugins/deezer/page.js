// Runs inside Deezer's own page, where plugin.py sends it with the name of an operation and its values.
async (op, args) => {
  const p = window.dzPlayer;
  if (!p?.control) return { problem: "starting" };
  const mine = (window.__dashhub ??= { user: null, met: 0, liked: null, read: 0 });
  const ask = async (method, body, token) =>
    (
      await fetch(`/ajax/gw-light.php?method=${method}&input=3&api_version=1.0&api_token=${encodeURIComponent(token)}`, {
        method: "POST",
        credentials: "include",
        body: JSON.stringify(body),
      })
    ).json();
  const meet = async () => {
    mine.met = Date.now();
    const me = (await ask("deezer.getUserData", {}, "")).results;
    const id = String(me?.USER?.USER_ID || "");
    if (id !== mine.user?.id) mine.liked = null;
    mine.user = id ? { id, loved: String(me.USER.LOVEDTRACKS_ID ?? ""), token: me.checkForm } : null;
  };
  const failed = (r) => r.error && Object.keys(r.error).length > 0;
  const call = async (method, body) => {
    let r = await ask(method, body, mine.user?.token ?? "");
    if (failed(r)) {
      await meet();
      r = await ask(method, body, mine.user?.token ?? "");
    }
    if (failed(r)) throw new Error(JSON.stringify(r.error));
    return r.results;
  };
  const song = (key) => p.getCurrentSong(key);
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));

  if (Date.now() - mine.met > (mine.user ? 300_000 : 10_000)) await meet();
  if (!mine.user) return { problem: "signed_out" };

  const ops = {
    async state() {
      if (!mine.liked || Date.now() - mine.read > 300_000) {
        mine.read = Date.now();
        mine.liked = new Set(((await call("song.getFavoriteIds", { start: 0, nb: 10_000 })).data ?? []).map((s) => String(s.SNG_ID)));
      }
      const id = String(song("SNG_ID") || "");
      return {
        id,
        title: [song("SNG_TITLE"), song("VERSION")].filter(Boolean).join(" "),
        artist: song("ART_NAME"),
        album: song("ALB_TITLE"),
        picture: song("ALB_PICTURE"),
        playing: !!p.isPlaying(),
        pos: p.getPosition(),
        dur: p.getDuration(),
        shuffle: !!p.isShuffle(),
        repeat: p.getRepeat(),
        volume: p.getVolume(),
        radio: !!p.isRadio(),
        seek: p.control.canSeek?.() !== false,
        liked: mine.liked.has(id),
      };
    },
    play: () => p.control.play(),
    pause: () => p.control.pause(),
    next: () => p.control.nextSong(),
    prev: () => p.control.prevSong(),
    // Deezer takes a share of the song, from 0 to 1.
    seek: ({ value }) => p.getDuration() > 0 && p.control.seek(Math.min(value / p.getDuration(), 1)),
    shuffle: ({ value }) => p.control.setShuffle(value),
    repeat: ({ value }) => p.control.setRepeat(value),
    volume: ({ value }) => p.control.setVolume(value, true),
    async like({ value }) {
      const id = String(song("SNG_ID") || "");
      await call(value ? "song.addFavorites" : "song.removeFavorites", { IDS: [id], CTXT: { id, t: "song" } });
      mine.liked?.[value ? "add" : "delete"](id);
    },
    // `index` is the place of the song in the list the screen showed. Deezer may have sorted or shuffled its own, so the song itself has the last word.
    async start({ type, id, index, track }) {
      const own = type === "loved" ? { type: "playlist", id: mine.user.loved } : type === "flow" ? { type: "user", id: mine.user.id, radio: true } : { type, id };
      p.play({ radio: false, ...own, index, context: { ID: own.id, TYPE: `${own.type}_page`, CONTEXT_ID: own.id } });
      if (!track) return;
      for (let i = 0; i < 40; i++) {
        await wait(100);
        if (String(song("SNG_ID")) === track) return;
        const at = i < 5 ? -1 : (p.getTrackList() ?? []).findIndex((s) => String(s?.SNG_ID) === track);
        if (at >= 0) return void (await p.playTrackAtIndex(at));
      }
    },
    async browse({ view, start, nb }) {
      if (view === "tracks") return call("playlist.getSongs", { playlist_id: mine.user.loved, start, nb });
      return (await call("deezer.pageProfile", { user_id: mine.user.id, tab: view, nb: 500 })).TAB?.[view];
    },
    item({ type, id, start, nb }) {
      if (type === "album") return call("song.getListByAlbum", { alb_id: id, start, nb });
      if (type === "artist") return call("artist.getTopTrack", { art_id: id, start, nb });
      return call("playlist.getSongs", { playlist_id: type === "loved" ? mine.user.loved : id, start, nb });
    },
    search: ({ q, output, nb }) => call("search.music", { query: q, start: 0, nb, filter: "ALL", output }),
  };
  return { result: (await ops[op](args)) ?? null };
};
