import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const kinds = ["mention", "dm"];
	const item = (i: number, long: boolean) => ({
		id: `C0${i}:${T - i * 600}.0001`,
		kind: kinds[i % 2],
		channel:
			i % 2
				? long
					? "Maya Okonkwo-Lindqvist-Featherstonehaugh-Montgomery-Abernathy-Pemberton"
					: "Maya Okonkwo"
				: i % 3
					? "general"
					: "release-planning-and-launch-coordination-supercalifragilisticexpialidocious-channel",
		author: long ? `Maya Okonkwo-Lindqvist-Featherstonehaugh-Montgomery-Abernathy-Pemberton ${i}` : ["Maya Okonkwo", "Jonas Berg", "Priya Nair", "Tomas Vega"][i % 4],
		text: long
			? `Could you take a look at https://example.com/${"averyveryverylongunbrokenword".repeat(4)} before the sync, we need a decision on the rollout plan and nobody has replied yet (${i})`
			: "Can you review the draft before tomorrow's sync?",
		permalink: `https://example.slack.com/archives/C0${i}/p${i}`,
		ts: T - i * 600,
		unread: i % 3 !== 2,
	});
	const state = (n: number, long: boolean) => {
		const recent = Array.from({ length: n }, (_, i) => item(i, long));
		const unread = recent.filter((m) => m.unread);
		return {
			connected: true,
			mentions: unread.filter((m) => m.kind === "mention").length,
			unread_dms: unread.filter((m) => m.kind === "dm").length,
			unread: unread.length,
			recent,
		};
	};
	return {
		state: { slack: state(8, false) },
		long: { slack: state(20, true) },
		empty: { slack: { connected: false, mentions: 0, unread_dms: 0, unread: 0, recent: [] } },
		routes: {},
		widgets: { "slack.mentions": {} },
	};
};
export default make;
