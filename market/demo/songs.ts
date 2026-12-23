// The queue of the demo: four made-up songs that loop. Titles, artists, covers and words were written for DashHub.
type Song = { title: string; artist: string; art: string; dur: number; lines: [number, string][] };

const REST = "";
const words = (start: number, gap: number, ...parts: (string[] | string)[]): [number, string][] => {
  const lines: [number, string][] = [];
  let at = start;
  for (const part of parts) {
    if (part === REST) at += gap * 2;
    else for (const text of part) lines.push([at, text]), (at += gap);
  }
  return lines;
};

const harbor = ["Neon harbor, hold the light", "Paint the water gold and blue", "Neon harbor, through the night", "Every signal leads to you"];
const greenhouse = ["Midnight greenhouse, keep me warm", "All the city sounds like rain", "Midnight greenhouse, ride the storm", "Till the morning comes again"];
const orbit = ["Slow orbit, I'm still around", "Looking for a softer ground", "Slow orbit, no rush, no sound", "Tell me when you're homeward bound"];
const copper = ["Copper morning, take it slow", "Every window wants to glow", "Copper morning, let it show", "I have nowhere else to go"];

export const SONGS: Song[] = [
  {
    title: "Neon Harbor", artist: "Glass Coast", art: "/home/cover.svg", dur: 214,
    lines: words(30, 4,
      ["Salt and static in the air", "Every ferry leaves at three", "I keep waiting on the stair"], harbor,
      ["Counting cranes along the pier", "Radio in the passenger seat", "Turn it up and disappear"], harbor, REST,
      ["Lanterns swinging on a wire", "Letters folded into boats", "You were humming with the tide", "I was learning all the notes"], harbor,
      ["If the morning takes the glow", "Leave the colours on the bay", "I will find the way back home", "By the light you gave away"], harbor, harbor),
  },
  {
    title: "Midnight Greenhouse", artist: "Fern Arcade", art: "/home/cover-greenhouse.svg", dur: 142,
    lines: words(9, 4.5,
      ["Rain is tapping on the glass", "Every leaf is leaning in", "Someone left the heater on", "Let the quiet hour begin"], greenhouse,
      ["Violets asleep in rows", "Muddy boots beside the door", "I could name them one by one", "I could stay a little more"], greenhouse, REST,
      ["Grow slow, grow slow", "Nobody has to know"], greenhouse),
  },
  {
    title: "Slow Orbit", artist: "Tin Satellite", art: "/home/cover-orbit.svg", dur: 158,
    lines: words(12, 5,
      ["Blinking over empty roads", "Twice a night I pass your town", "Sending little notes in code", "Hoping one of them comes down"], orbit,
      ["Coffee going cold in space", "All the maps are upside down", "I still know your kitchen light", "Smallest star in the whole town"], orbit, REST,
      ["Ten, nine, eight, seven", "Halfway home from heaven"], orbit),
  },
  {
    title: "Copper Morning", artist: "Low Meadow", art: "/home/cover-copper.svg", dur: 131,
    lines: words(8, 4,
      ["Kettle singing in the hall", "Shadows folding on the floor", "Someone's painting every wall", "With the light beneath the door"], copper,
      ["Bicycles and borrowed coats", "Bread still warm inside the bag", "You leave all your little notes", "Corners folded like a flag"], copper, REST,
      ["And the day can wait", "We were always late"], copper),
  },
];

/* What a player shows for one of them, whichever way it is counted. */
export const track = (index: number) => {
  const { title, artist, art, dur } = SONGS[index];
  return { title, artist, art, dur, up_next: SONGS[(index + 1) % SONGS.length].title };
};
