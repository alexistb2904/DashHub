import type { MakeFixture } from "../fixture";

type Look = { fx?: number; pal?: number; effect?: string; look: string[] };
const RAINBOW = ["#ff0000", "#ffb000", "#e6ff00", "#00ff33", "#00e5ff", "#2b3cff", "#c300ff", "#ff0055"];
const LAVA = ["#5a0000", "#a80c00", "#ff3b00", "#ff9d00", "#ffe27a", "#ff5a00", "#8a0500"];
const AURORA = ["#003b22", "#00c26a", "#3dffa8", "#00a4c2", "#2a3cc9", "#7d2ad1"];
const SCENES: [string, string[]][] = [
	["Evening", ["#ff8a3d", "#ffb266"]],
	["Movie night", ["#2a1a8a", "#5a2ad1", "#a02ad1"]],
	["Aurora", AURORA],
	["Work light", ["#fff1dd"]],
	["Fireplace", LAVA],
	["Christmas", ["#ff2020", "#20c040", "#ff2020", "#20c040"]],
	["Party", RAINBOW],
	["Off to bed", ["#5a1c00"]],
];

const light = (name: string, on: boolean, brightness: number, { fx = 0, pal = 0, effect = "Solid", look }: Look, more: Record<string, unknown> = {}) => ({
	name,
	online: true,
	on,
	brightness: on ? brightness : 0,
	effect,
	fx,
	pal,
	color: look[0],
	speed: 0.5,
	intensity: 0.7,
	look,
	moving: on && fx > 0,
	source: "",
	preset: "",
	playing: {},
	nightlight: false,
	minutes: 30,
	sync: false,
	colors: true,
	whites: true,
	...more,
});

const NAMES = [
	"Solid",
	"Android",
	"Aurora",
	"BPM",
	"Blends",
	"Blink",
	"Bouncing Balls",
	"Breathe",
	"Candle",
	"Chase",
	"Colorloop",
	"Colorwaves",
	"Comet",
	"Dancing Shadows",
	"Dissolve",
	"Fade",
	"Fire 2012",
	"Fireworks",
	"Flow",
	"Glitter",
	"Heartbeat",
	"Juggle",
	"Lake",
	"Lightning",
	"Meteor",
	"Noise 1",
	"Pacifica",
	"Plasma",
	"Police",
	"Pride 2015",
	"Rainbow",
	"Ripple",
	"Running",
	"Scan",
	"Sinelon",
	"Sparkle",
	"Sunrise",
	"Sweep",
	"Theater",
	"Twinkle",
	"Washing Machine",
	"Wipe",
];
const all = { on: true, brightness: 0.72, nightlight: false, sync: false };
const presets = (long = false) => SCENES.map(([name, look], i) => ({ id: String(i + 1), name: long ? `${name} with the lights of the whole living room` : name, look }));
const LIVE = Array.from({ length: 32 }, (_, i) => AURORA[Math.floor(i / 5.4)]);

const make: MakeFixture = () => ({
	state: {
		wled: {
			connected: true,
			lights: {
				"60019423b441": light("Desk strip", true, 0.72, { fx: 38, pal: 50, effect: "Aurora", look: AURORA }, { preset: "Aurora", playing: { "3": true } }),
				a0b7651fe2d8: light("TV backlight", true, 0.45, { fx: 66, pal: 8, effect: "Fire 2012", look: LAVA }),
				"3c71bf10aa02": light("Bookshelf", true, 1, { look: ["#ffb066"] }),
				b8d61a0f7711: light("Bed", false, 0.3, { look: ["#ff5a2a"] }),
				all,
			},
		},
		wled_presets: { "60019423b441": presets() },
		wled_segments: {
			"60019423b441": {
				"0": { ...light("Desk edge", true, 1, { fx: 38, pal: 50, effect: "Aurora", look: AURORA }) },
				"1": { ...light("Monitor", true, 0.6, { look: ["#ffb066"] }) },
			},
		},
	},
	long: {
		wled: {
			connected: true,
			lights: {
				...Object.fromEntries(
					Array.from({ length: 14 }, (_, i) => [
						i ? `60019423b4${String(i).padStart(2, "0")}` : "60019423b441",
						light(
							`Living room ceiling strip behind the very wide television ${i + 1}`,
							i % 3 !== 2,
							0.2 + i / 18,
							{ fx: 9, pal: 11, effect: "Rainbow Runner Deluxe", look: RAINBOW },
							{ preset: "Dinner with the whole family and candles" }
						),
					])
				),
				"60019423b4ff": { name: "Unplugged one", online: false, on: false, brightness: 0, nightlight: false, sync: false },
				all,
			},
		},
		wled_presets: { "60019423b441": presets(true) },
		wled_segments: {},
	},
	empty: { wled: { connected: false, lights: {} }, wled_presets: {}, wled_segments: {} },
	routes: {
		"/p/wled/live": { colors: LIVE },
		"/p/wled/lights": [{ value: "60019423b441", label: "Desk strip" }],
		"/p/wled/effects": [
			{ value: "r", label: "Random effect" },
			...NAMES.map((label, i) => ({ value: label === "Aurora" ? "38" : String(i + 100), label, speed: "!", intensity: i % 3 ? "!" : "Trail length", palette: true })),
		],
		"/p/wled/palettes": [
			{ value: "r", label: "Random palette", look: [] },
			{ value: "50", label: "Aurora", look: AURORA },
			{ value: "8", label: "Lava", look: LAVA },
			{ value: "11", label: "Rainbow", look: RAINBOW },
			{ value: "3", label: "Colors 1&2", look: ["c1", "c2"] },
		],
	},
	widgets: { "wled.strip": { title: "", light: "60019423b441" }, "wled.lights": { title: "", lights: [] } },
});
export default make;
