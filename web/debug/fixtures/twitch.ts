import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const trend = Array.from({ length: 60 }, (_, i) => Math.round(900 + 6 * i + 120 * Math.sin(i / 5)));
	const live = {
		connected: true,
		live: true,
		viewers: 1243,
		title: "Building a dashboard live",
		game: "Software and Game Development",
		started: T - 5400,
		uptime: "1:30",
		followers: 48210,
		slow: false,
		emote_only: false,
		followers_only: true,
		subscribers_only: false,
		shield: false,
		next_ad: T + 900,
		ad_at: "15:45",
		snoozes: 2,
		events: true,
		moderate: true,
		trend,
	};
	const ev = (id: string, icon: string, title: string, body: string, ago: number) => ({ id, icon, title, body, time: T - ago });
	const feed = [
		ev("t1", "user-add", "Nova followed", "", 3000),
		ev("t2", "star", "Birch subscribed for 3 months", "Love the stream", 2400),
		ev("t3", "gift", "Cedar gifted 5 subs", "", 1500),
		ev("t4", "coin", "Dahlia cheered 500 bits", "Great stream, keep going!", 600),
		ev("t5", "group", "Rowan raided with a party of 37", "", 300),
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
		color: ["#1E90FF", "#FF69B4", "#8A2BE2", ""][i % 4],
		tag: i === 9 ? "500 bits" : "",
		text: ["Hello everyone", "That looks great", "How long have you been working on this?", "LOL", "Can you show the settings page again?", "Nice one"][i % 6],
	}));
	const longChat = Array.from({ length: 40 }, (_, i) => ({
		id: `lm${i}`,
		user: `u${i}`,
		name: i === 38 ? "AUserWithAnExtremelyLongUsernameThatGoesOnAndOn" : `viewer_${i}`,
		color: ["#1E90FF", "#FF69B4", "#8A2BE2", ""][i % 4],
		tag: i === 37 ? "Member for 12 months" : "",
		text:
			i === 39
				? "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_word_in_a_chat_message_that_never_stops"
				: "A chat message that is quite long and should wrap onto several lines in the chat widget without any trouble at all. ".repeat(2),
	}));
	return {
		state: { twitch: live, twitch_feed: feed, twitch_chat: chat },
		long: {
			twitch: {
				...live,
				viewers: 9876543,
				followers: 123456789,
				uptime: "123:45",
				title: "A stream title that is extremely long and goes past sixty characters in total, Supercalifragilisticexpialidocious",
				game: "A category with a name that never seems to end at all",
			},
			twitch_feed: longFeed,
			twitch_chat: longChat,
		},
		empty: {
			twitch: {
				connected: false,
				live: null,
				viewers: null,
				title: null,
				game: null,
				started: null,
				uptime: null,
				followers: null,
				ad_at: null,
				events: false,
				moderate: false,
				trend: [],
			},
			twitch_feed: [],
			twitch_chat: [],
		},
		routes: {},
		widgets: { "twitch.live": {}, "twitch.events": {}, "twitch.chat": {} },
	};
};

export default make;
