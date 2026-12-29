import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const icons = ["bell", "coin", "star", "heart", "chat"];
	const feed = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => ({
			id: `streamerbot${i}`,
			icon: icons[i % icons.length],
			title: long ? `${"Wonderfullylongviewernamethatneverbreaks".repeat(2)}_${i} · Twitch: Cheer Subscription Gift Bomb` : `Nova${i} · Twitch: Follow`,
			body:
				i % 2
					? long
						? "1,000,000 bits · Thank you so much for the stream, this was the best one so far and I wanted to say it loudly enough for everyone to read it twice"
						: "500 bits · Great stream!"
					: "",
			time: T - (n - i) * 420,
		}));
	return {
		state: { streamerbot: { connected: true, name: "Streamer.bot", version: "0.2.4" }, streamerbot_feed: feed(8, false) },
		long: { streamerbot: { connected: true, name: "Streamer.bot", version: "0.2.4" }, streamerbot_feed: feed(30, true) },
		empty: { streamerbot: { connected: false } },
		routes: {
			"/p/streamerbot/actions": [{ value: "a1", label: "Show alert", group: "Overlay", icon: "play" }],
			"/p/streamerbot/events": [{ value: "Twitch.Follow", label: "Twitch: Follow" }],
		},
		widgets: { "streamerbot.events": {} },
	};
};
export default make;
