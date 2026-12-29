import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => ({
	state: { adblock: { connected: true, problem: "", kind: "pihole", total: 48213, blocked: 11874, percent: 24.6, paused: false, until: null } },
	long: { adblock: { connected: true, problem: "", kind: "adguard", total: 987654321, blocked: 123456789, percent: 12.5, paused: true, until: T + 7200 } },
	empty: { adblock: { connected: false, problem: "The server is not answering.", kind: "pihole", total: 0, blocked: 0, percent: 0, paused: false, until: null } },
	routes: {},
	widgets: { "adblock.stats": { minutes: 5 } },
});
export default make;
