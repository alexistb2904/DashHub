import type { MakeFixture } from "../fixture";

const slug = (text: string) =>
	text
		.trim()
		.toLowerCase()
		.replace(/[^\p{L}\p{N}_]+/gu, "_")
		.replace(/^_+|_+$/g, "");

const make: MakeFixture = (T) => {
	type Rec = Record<string, unknown>;
	const home = (items: [string, string, string][]) => {
		const things: Record<string, Rec> = {};
		const rooms: Record<string, { name: string; things: string[] }> = {};
		for (const [room, name, kind] of items) {
			const key = `d:${slug(name)}`;
			things[key] = { name, kind, room: slug(room) };
			(rooms[slug(room)] ??= { name: room, things: [] }).things.push(key);
		}
		return { rooms, things };
	};
	const known = (items: [string, string, string][], at: number) =>
		Object.fromEntries(
			items.map(([room, name, kind], i) => {
				const d: Rec = { name, at: at - i * 300, said: "Okay, done." };
				if (kind === "light") Object.assign(d, { on: i % 2 === 0, level: 40 + i * 10 });
				else if (kind === "plug" || kind === "fan") Object.assign(d, { on: i % 2 === 1, level: 60 });
				else if (kind === "blind") Object.assign(d, { open: true, level: 70 });
				else if (kind === "garage") Object.assign(d, { open: false });
				else if (kind === "lock") Object.assign(d, { locked: true });
				else if (kind === "vacuum") Object.assign(d, { running: false });
				else if (kind === "tv" || kind === "speaker") Object.assign(d, { on: true, muted: false });
				return [slug(name), d];
			})
		);
	const items: [string, string, string][] = [
		["Living room", "Living room lamp", "light"],
		["Living room", "Sofa lamp", "light"],
		["Living room", "Ceiling light", "light"],
		["Living room", "Living room blinds", "blind"],
		["Living room", "Television", "tv"],
		["Living room", "Floor fan", "fan"],
		["Bedroom", "Bedside lamp", "light"],
		["Bedroom", "Bedroom blinds", "blind"],
		["Bedroom", "Heater plug", "plug"],
		["Kitchen", "Kitchen light", "light"],
		["Kitchen", "Robot vacuum", "vacuum"],
		["Hall", "Front door", "lock"],
		["Hall", "Garage door", "garage"],
		["Hall", "Movie night", "scene"],
		["Hall", "Good morning", "scene"],
	];
	const cast = (name: string, kind: string, o: Rec = {}): Rec => ({
		name,
		model: "Sample Cast",
		kind,
		online: true,
		volume: 0.45,
		muted: false,
		has: false,
		playing: false,
		hub: false,
		...o,
	});
	const casts = {
		"cast-1111": cast("Kitchen Display", "screen", {
			app: "YouTube Music",
			has: true,
			playing: true,
			title: "Midnight Drive",
			artist: "Neon Harbor",
			album: "City Lights",
			art: "/p/googlehome/art/1",
			pos: 62,
			dur: 214,
			at: T,
			can_seek: true,
			can_skip: true,
		}),
		"cast-2222": cast("Bedroom Speaker", "speaker", { volume: 0.3 }),
		"cast-3333": cast("Living room TV", "screen", {
			app: "Netflix",
			has: true,
			playing: false,
			title: "Episode 4",
			artist: "Sample Series",
			pos: 1200,
			dur: 2700,
			at: T,
			volume: 0.6,
			muted: true,
		}),
		"cast-4444": cast("Whole home", "group", {
			app: "Spotify",
			has: true,
			playing: true,
			title: "Sunday Morning",
			artist: "The Paper Kites",
			art: "/p/googlehome/art/4",
			pos: 30,
			dur: 188,
			at: T,
			can_skip: true,
			volume: 0.5,
		}),
		"cast-5555": cast("Garage Speaker", "speaker", { online: false }),
	};
	const nest = {
		thermo1: {
			name: "Hallway thermostat",
			room: "Hall",
			type: "thermostat",
			scale: "C",
			temp: 20.5,
			humidity: 44,
			mode: "HEAT",
			modes: ["HEAT", "COOL", "HEATCOOL", "OFF", "ECO"],
			target: 21.5,
			hvac: "HEATING",
			online: true,
		},
		thermo2: {
			name: "Bedroom thermostat",
			room: "Bedroom",
			type: "thermostat",
			scale: "C",
			temp: 18.2,
			humidity: 51,
			mode: "HEATCOOL",
			modes: ["HEAT", "COOL", "HEATCOOL", "OFF"],
			low: 17,
			high: 24,
			hvac: "OFF",
			online: true,
		},
	};
	const feed = [
		{ id: "gh1", icon: "chat", title: "What is the weather today?", body: "It is sunny, 22 degrees, with a light breeze.", time: T - 600 },
		{ id: "gh2", icon: "lightbulb", title: "Turn off the lights", body: "Okay, turning off 3 lights.", time: T - 300 },
	];
	const link = { signed_in: true, client: "sample-client-id.apps.example.com", language: "en-US", speakers: 5, playing: 2, problem: null };
	const longName = "A device with an extremely long name that goes past sixty characters in total";
	const bigItems: [string, string, string][] = Array.from({ length: 36 }, (_, i) => [
		i < 3 ? "A living room with an extremely long name for testing the layout" : `Room ${i % 8}`,
		i === 0 ? longName : i === 1 ? "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_lamp" : `Device ${i}`,
		["light", "plug", "fan", "blind", "tv", "speaker", "vacuum", "lock", "garage", "scene"][i % 10],
	]);
	const bigCasts = Object.fromEntries(
		Array.from({ length: 30 }, (_, i) => [
			`cast-${i}`,
			cast(i === 0 ? longName : i === 1 ? "Pneumonoultramicroscopicsilicovolcanoconiosis_speaker" : `Speaker ${i}`, ["speaker", "screen", "group"][i % 3], {
				has: true,
				playing: i % 2 === 0,
				title: "A song title that is much longer than sixty characters and just keeps going on and on",
				artist: "An artist with a very long name indeed",
				pos: 50,
				dur: 99999,
				at: T,
				volume: 0.5,
			}),
		])
	);
	const bigNest = Object.fromEntries(Array.from({ length: 8 }, (_, i) => [`t${i}`, { ...nest.thermo1, name: i === 0 ? longName : `Thermostat ${i}`, room: `Room ${i}` }]));
	const bigFeed = Array.from({ length: 12 }, (_, i) => ({
		id: `f${i}`,
		icon: "chat",
		title: longName,
		body: "An answer that is long enough to wrap onto many lines inside the answers panel of the assistant widget. ".repeat(3),
		time: T - i * 60,
	}));
	return {
		state: {
			googlehome: link,
			googlehome_casts: casts,
			googlehome_devices: known(items, T),
			googlehome_nest: nest,
			googlehome_home: home(items),
			googlehome_feed: feed,
		},
		long: {
			googlehome: { ...link, speakers: 30, playing: 15 },
			googlehome_casts: bigCasts,
			googlehome_devices: known(bigItems, T),
			googlehome_nest: bigNest,
			googlehome_home: home(bigItems),
			googlehome_feed: bigFeed,
		},
		empty: {
			googlehome: { signed_in: false, client: "", language: "auto", speakers: 0, playing: 0, problem: "Sign in to Google to control your home." },
			googlehome_casts: {},
			googlehome_devices: {},
			googlehome_nest: {},
			googlehome_home: { rooms: {}, things: {} },
			googlehome_feed: [],
		},
		routes: {},
		widgets: {
			"googlehome.player": { device: "cast-1111" },
			"googlehome.speakers": { devices: [] },
			"googlehome.device": { device: "Living room lamp", kind: "light", dim: true, color: true },
			"googlehome.room": { room: "Living room", devices: ["Living room lamp", "Sofa lamp", "Ceiling light", "Living room blinds: blind"] },
			"googlehome.thermostat": { nest: "thermo1" },
			"googlehome.home": { rooms: [] },
			"googlehome.lights": { area: "", things: [] },
			"googlehome.covers": { area: "", things: [] },
			"googlehome.scenes": { things: ["d:movie_night", "d:good_morning"] },
			"googlehome.remote": { thing: "c:cast-3333" },
			"googlehome.assistant": { quick: ["Turn off all the lights", "What time is it?", "Good night"], broadcast: true },
		},
	};
};
export default make;
