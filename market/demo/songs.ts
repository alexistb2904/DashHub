// The queue of the demo: real songs that loop. Nothing is played, and `lines` is only what shows when LRCLIB does not answer.
type Song = { title: string; artist: string; art: string; dur: number; lines: [number, string][] };

export const SONGS: Song[] = [
  {
    title: "Shape of You",
    artist: "Ed Sheeran",
    art: "/home/covers/shape-of-you.webp",
    dur: 233,
    lines: [
      [0, "♪"],
      [47, "I'm in love with the shape of you"],
      [55, "♪"],
    ],
  },
  {
    title: "Viva La Vida",
    artist: "Coldplay",
    art: "/home/covers/viva-la-vida.webp",
    dur: 241,
    lines: [
      [0, "♪"],
      [6, "I used to rule the world"],
      [14, "♪"],
    ],
  },
  {
    title: "Sunflower",
    artist: "Post Malone, Swae Lee",
    art: "/home/covers/sunflower.webp",
    dur: 158,
    lines: [
      [0, "♪"],
      [6, "You're a sunflower"],
      [14, "♪"],
    ],
  },
  {
    title: "Get Lucky",
    artist: "Daft Punk",
    art: "/home/covers/get-lucky.webp",
    dur: 369,
    lines: [
      [0, "♪"],
      [6, "We're up all night to get lucky"],
      [14, "♪"],
    ],
  },
  {
    title: "As It Was",
    artist: "Harry Styles",
    art: "/home/covers/as-it-was.webp",
    dur: 167,
    lines: [
      [0, "♪"],
      [6, "In this world, it's just us"],
      [14, "♪"],
    ],
  },
];

/* What a player shows for one of them, whichever way it is counted. */
export const track = (index: number) => {
  const { title, artist, art, dur } = SONGS[index];
  return { title, artist, art, dur, up_next: SONGS[(index + 1) % SONGS.length].title };
};

/* LRCLIB is where the app finds its lyrics too. They are asked for when a tile shows them, and never kept on the site. */
export const lyricsUrl = ({ title, artist, dur }: Song) => `https://lrclib.net/api/get?${new URLSearchParams({ track_name: title, artist_name: artist, duration: String(dur) })}`;

/* "[01:02.50] words" becomes [62.5, "words"]. A line without words is a pause in the singing. */
export const readLrc = (text: string): [number, string][] =>
  [...text.matchAll(/^\[(\d+):(\d+(?:\.\d+)?)\][ \t]*(.*)$/gm)].map(([, minutes, seconds, words]) => [Number(minutes) * 60 + Number(seconds), words.trim() || "♪"]);
