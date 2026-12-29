import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const names = [
		"Portal 2",
		"Hades",
		"Stardew Valley",
		"Celeste",
		"Hollow Knight",
		"Factorio",
		"Terraria",
		"Dave the Diver",
		"Vampire Survivors",
		"Slay the Spire",
		"Outer Wilds",
		"Disco Elysium",
	];
	const friends = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => {
			const st = ["in_game", "online", "busy", "away", "snooze", "offline"][i % 6];
			return {
				id: `7656119${String(8000000000 + i).padStart(10, "0")}`,
				name: long
					? `Bartholomew_the_Magnificent_${"Verylongnicknameunbroken".repeat(3)}_${i}`
					: ["Nova", "Pixel", "Kestrel", "Juniper", "Orion", "Mako"][i % 6] + (i > 5 ? i : ""),
				state: st,
				game: st === "in_game" ? (long ? "A Game With An Extremely Long Title That Keeps Going Past Any Reasonable Width" : names[i % names.length]) : null,
				game_id: st === "in_game" ? String(1000 + i) : null,
				avatar: i % 3 !== 0,
				since: st === "offline" ? T - 86400 : null,
			};
		});
	const build = (f: ReturnType<typeof friends>) => {
		const online = f.filter((x) => x.state !== "offline");
		return {
			steam: { found: true, api: true, connected: true, friends_online: online.length, friends_in_game: online.filter((x) => x.game).length },
			steam_friends: f,
			steam_recent: names.slice(0, 5).map((name, i) => ({ id: String(1000 + i), name, minutes_2w: 90, minutes: i * 137 + 25 })),
		};
	};
	return {
		state: build(friends(8, false)),
		long: build(friends(40, true)),
		empty: { steam: { found: false, api: false, connected: false, friends_online: 0, friends_in_game: 0 }, steam_friends: [], steam_recent: [] },
		widgets: { "steam.friends": { offline: true } },
	};
};
export default make;
