// The Music app of a Mac goes by one plain word, which others hold in their names, such as YouTube Music.
window.DashHub.music.app({ id: "applemusic", name: "Apple Music", owns: (app) => app === "music" || /applemusic|cider/.test(app) });
