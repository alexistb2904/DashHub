import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => ({
	state: {
		presentation: {
			app: "powerpoint",
			slide: 7,
			slides: 24,
			notes: "Welcome the room.\nMention the roadmap and the new pricing.\nPause for questions.",
			black: false,
			can_black: true,
			timer: { ends: T * 1000 + 12 * 60 * 1000, left: null, total: 1200, over: false },
		},
	},
	long: {
		presentation: {
			app: "powerpoint",
			slide: 118,
			slides: 240,
			notes: "A very long speaker note that goes on and on. ".repeat(40) + "Supercalifragilisticexpialidocious".repeat(4),
			black: true,
			can_black: true,
			timer: { ends: null, left: 0, total: 36000, over: true },
		},
	},
	empty: {
		presentation: { app: "powerpoint", slide: null, slides: null, notes: null, black: false, can_black: true, timer: { ends: null, left: null, total: null, over: false } },
	},
	routes: {},
	widgets: { "presentation.remote": { minutes: 20 } },
});
export default make;
