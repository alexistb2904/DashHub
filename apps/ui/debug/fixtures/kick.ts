import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const trend = Array.from({ length: 60 }, (_, i) => Math.round(900 + 6 * i + 120 * Math.sin(i / 5)));
	const live = {
		connected: true,
		live: true,
		viewers: 1243,
		title: "Building a dashboard live",
		category: "Software and Game Development",
		started: T - 5400,
		uptime: "1:30",
		subscribers: 318,
		events: true,
		heard: true,
		moderate: true,
		trend,
	};
	const ev = (id: string, icon: string, title: string, body: string, ago: number) => ({ id, icon, title, body, time: T - ago });
	const feed = [
		ev("k1", "user-add", "Nova followed", "", 3000),
		ev("k2", "star", "Birch subscribed for 3 months", "", 2400),
		ev("k3", "gift", "Cedar gifted 5 subs", "", 1500),
		ev("k4", "coin", "Dahlia sent 500 kicks", "Great stream, keep going!", 600),
		ev("k5", "broadcast", "You're live", "", 300),
	];
	const longFeed = Array.from({ length: 36 }, (_, i) =>
		ev(
			`lk${i}`,
			["user-add", "star", "gift", "coin"][i % 4],
			i === 0 ? "A viewer with an extremely long username followed and this title goes past sixty characters" : `Viewer${i} did something`,
			i % 2 ? "A message that is long enough to wrap over several lines inside the feed row of the events widget." : "",
			i * 120
		)
	);
	const chat = Array.from({ length: 12 }, (_, i) => ({
		id: `m${i}`,
		user: `u${i % 4}`,
		name: ["Nova", "Birch", "Cedar", "Dahlia"][i % 4],
		color: ["#53FC18", "#FF6B6B", "#4DABF7", ""][i % 4],
		tag: i === 9 ? "" : "",
		text: ["Hello everyone", "That looks great", "How long have you been working on this?", "LOL", "Can you show the settings page again?", "Nice one"][i % 6],
	}));
	const longChat = Array.from({ length: 40 }, (_, i) => ({
		id: `lm${i}`,
		user: `u${i}`,
		name: i === 38 ? "AUserWithAnExtremelyLongUsernameThatGoesOnAndOn" : `viewer_${i}`,
		color: ["#53FC18", "#FF6B6B", "#4DABF7", ""][i % 4],
		tag: i === 37 ? "Member for 12 months" : "",
		text:
			i === 39
				? "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_word_in_a_chat_message_that_never_stops"
				: "A chat message that is quite long and should wrap onto several lines in the chat widget without any trouble at all. ".repeat(2),
	}));
	return {
		state: { kick: live, kick_feed: feed, kick_chat: chat },
		long: {
			kick: {
				...live,
				viewers: 9876543,
				title: "A stream title that is extremely long and goes past sixty characters in total, Supercalifragilisticexpialidocious",
				subscribers: 123456,
			},
			kick_feed: longFeed,
			kick_chat: longChat,
		},
		empty: {
			kick: {
				connected: false,
				live: null,
				viewers: null,
				title: null,
				category: null,
				started: null,
				uptime: null,
				subscribers: null,
				events: false,
				heard: false,
				moderate: false,
				trend: [],
			},
			kick_feed: [],
			kick_chat: [],
		},
		routes: {},
		widgets: { "kick.live": {}, "kick.events": {}, "kick.chat": {} },
	};
};

export default make;
