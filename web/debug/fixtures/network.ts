import type { MakeFixture } from "../fixture";
const make: MakeFixture = () => ({
	state: {
		network_speed: { down: 943.6, up: 0.3, ping: 12.4, jitter: 1.1, time: "2026-12-19 14:32", server: "Cloudflare Paris (CDG)", error: null, history: [] },
	},
	long: {
		network_speed: {
			down: 9876.5,
			up: 8765.4,
			ping: 1234.5,
			jitter: 10,
			time: "2026-12-19 14:32",
			server: "Cloudflare Frankfurt am Main, Germany (FRA)",
			error: null,
			history: [],
		},
	},
});
export default make;
