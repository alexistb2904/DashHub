import type { MakeFixture } from "../fixture";

const make: MakeFixture = () => {
	type S = Record<string, unknown>;
	const s = (id: string, name: string, game: string, address: string, up: boolean | null, o: S = {}): S => ({
		id,
		name,
		game,
		address,
		up,
		players: null,
		max: null,
		bots: null,
		map: null,
		game_name: null,
		motd: null,
		version: null,
		sample: [],
		ms: null,
		reason: null,
		...o,
	});
	const pack = (servers: S[]) => ({
		servers,
		total: servers.length,
		online: servers.filter((x) => x.up === true).length,
		players: servers.reduce((n, x) => n + ((x.players as number) || 0), 0),
	});
	const base = [
		s("mc", "Survival World", "minecraft", "play.example.net:25565", true, {
			players: 7,
			max: 20,
			motd: "Welcome to the survival world",
			version: "1.21.4",
			sample: ["Alder", "Birch", "Cedar", "Dahlia"],
			ms: 42,
		}),
		s("cs", "CS2 Practice", "source", "10.0.0.20:27015", true, { players: 3, max: 16, bots: 5, map: "de_dust2", game_name: "Counter-Strike 2", version: "1.40.2", ms: 18 }),
		s("tf", "Team Fortress", "source", "10.0.0.21:27015", false, { reason: "No answer from the server." }),
		s("gm", "Sandbox", "source", "10.0.0.22:27015", null),
	];
	const long = Array.from({ length: 32 }, (_, i) =>
		s(
			`s${i}`,
			i === 0
				? "An extraordinarily long server name that goes well past sixty characters in total"
				: i === 1
					? "Pneumonoultramicroscopicsilicovolcanoconiosis_server_unbroken_word"
					: `Server ${i}`,
			i % 2 ? "source" : "minecraft",
			`host-${i}.example.com:${25565 + i}`,
			i % 6 === 5 ? false : true,
			i % 6 === 5
				? { reason: "Could not connect." }
				: {
						players: 100 + i * 37,
						max: 5000,
						bots: 12,
						map: "de_extremely_long_map_name_v2_final",
						game_name: "Some Game",
						motd: "A message of the day that is long enough to wrap onto several lines of text inside the card",
						version: "1.21.4-snapshot-experimental",
						sample: Array.from({ length: 12 }, (_, k) => `Player${k}`),
						ms: 1234,
					}
		)
	);
	return {
		state: { gameservers: pack(base) },
		long: { gameservers: pack(long) },
		empty: { gameservers: pack([]) },
		routes: { "/p/gameservers/servers": [{ value: "", label: "Every server" }, ...base.map((x) => ({ value: x.id, label: x.name }))] },
		widgets: { "gameservers.status": {} },
	};
};
export default make;
