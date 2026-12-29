import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const trend = Array.from({ length: 60 }, (_, i) => Math.round(900 + 6 * i + 120 * Math.sin(i / 5)));
	const live = {
		connected: true,
		live: true,
		viewers: 1243,
		title: "Building a dashboard live",
		subscribers: 48200,
		likes: 318,
		started: T - 5400,
		uptime: "1:30",
		moderate: true,
		chat: "on",
		back_at: null,
		trend,
	};
	const chat = Array.from({ length: 12 }, (_, i) => ({
		id: `m${i}`,
		user: `u${i % 4}`,
		name: ["Nova", "Birch", "Cedar", "Dahlia"][i % 4],
		color: ["", "", "", ""][i % 4],
		tag: i === 9 ? "€5.00" : "",
		text: ["Hello everyone", "That looks great", "How long have you been working on this?", "LOL", "Can you show the settings page again?", "Nice one"][i % 6],
	}));
	const longChat = Array.from({ length: 40 }, (_, i) => ({
		id: `lm${i}`,
		user: `u${i}`,
		name: i === 38 ? "AUserWithAnExtremelyLongUsernameThatGoesOnAndOn" : `viewer_${i}`,
		color: ["", "", "", ""][i % 4],
		tag: i === 37 ? "Member for 12 months" : "",
		text:
			i === 39
				? "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_word_in_a_chat_message_that_never_stops"
				: "A chat message that is quite long and should wrap onto several lines in the chat widget without any trouble at all. ".repeat(2),
	}));
	return {
		state: { youtube: live, youtube_chat: chat },
		long: {
			youtube: {
				...live,
				viewers: 9876543,
				title: "A stream title that is extremely long and goes past sixty characters in total, Supercalifragilisticexpialidocious",
				subscribers: 123400000,
				likes: 987654,
				chat: "paused",
				back_at: "09:00",
			},
			youtube_chat: longChat,
		},
		empty: {
			youtube: {
				connected: false,
				live: null,
				viewers: null,
				title: null,
				subscribers: null,
				likes: null,
				started: null,
				uptime: null,
				moderate: false,
				chat: null,
				back_at: null,
				trend: [],
			},
			youtube_chat: [],
		},
		routes: {},
		widgets: { "youtube.live": {}, "youtube.chat": {} },
	};
};

export default make;
