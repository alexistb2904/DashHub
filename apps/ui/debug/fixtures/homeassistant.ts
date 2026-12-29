import type { MakeFixture } from "../fixture";

type Rec = Record<string, unknown>;

const light = (name: string, level: number, o: Rec = {}): Rec => ({
	name,
	state: level ? "on" : "off",
	on: level > 0,
	icon: "lightbulb",
	level,
	dim: true,
	color: true,
	white: true,
	kelvin: 3000,
	min_k: 2000,
	max_k: 6500,
	...o,
});
const info: Record<string, Rec> = {
	"sensor.living_temp": { name: "Living room temperature", unit: "°C", cls: "temperature", icon: "thermometer" },
	"sensor.living_humidity": { name: "Living room humidity", unit: "%", cls: "humidity", icon: "drop" },
	"sensor.solar": { name: "Solar panels", unit: "W", cls: "power", icon: "bolt" },
	"sensor.oven": { name: "Oven", unit: "kW", cls: "power", icon: "bolt" },
	"sensor.door_battery": { name: "Front door battery", unit: "%", cls: "battery", icon: "battery" },
	"binary_sensor.window": { name: "Kitchen window", cls: "window", icon: "window" },
	"binary_sensor.leak": { name: "Sink leak", cls: "moisture", icon: "water" },
	"binary_sensor.motion": { name: "Hall motion", cls: "motion", icon: "walk" },
};

const make: MakeFixture = (T) => {
	const iso = (at: number) => new Date(at * 1000).toISOString();
	const devices: Record<string, Rec> = {
		"light.floor_lamp": light("Floor lamp", 0.8),
		"light.shelf_strip": light("Shelf strip", 0.55, { effects: ["rainbow", "fire"], effect: "fire" }),
		"light.ceiling": light("Ceiling", 0),
		"light.counter": light("Counter lights", 0.9),
		"switch.coffee": { name: "Coffee maker", state: "on", on: true, icon: "plug" },
		"cover.blinds": { name: "Blinds", state: "open", on: true, icon: "window", level: 0.7, stop: true, tilt: true },
		"cover.garage": { name: "Garage door", state: "closed", on: false, icon: "garage", stop: true },
		"climate.living": {
			name: "Thermostat",
			state: "heat",
			on: true,
			icon: "thermometer",
			current: 20.5,
			target: 21.5,
			step: 0.5,
			min: 7,
			max: 35,
			modes: ["off", "heat", "auto"],
			doing: "heating",
			presets: ["eco", "comfort"],
			preset: "comfort",
			fans: ["low", "high"],
			fan: "low",
		},
		"water_heater.boiler": { name: "Water heater", state: "eco", on: true, icon: "water", current: 48, target: 55, step: 1, modes: ["eco", "electric", "off"] },
		"media_player.speaker": {
			name: "Speaker",
			state: "playing",
			on: true,
			icon: "speaker",
			level: 0.4,
			muted: false,
			title: "Paper Lanterns",
			artist: "Harbor Static",
			source: "Line in",
			sources: ["Line in", "Bluetooth", "Radio"],
			skip: true,
			steps: true,
			mute: true,
		},
		"lock.front_door": { name: "Front door", state: "unlocked", on: false, icon: "lock-open" },
		"vacuum.robot": { name: "Robot", state: "docked", on: false, icon: "bot", battery: 92, speeds: ["quiet", "max"], speed: "quiet" },
		"lawn_mower.garden": { name: "Mower", state: "mowing", on: true, icon: "leaf" },
		"alarm_control_panel.home": { name: "Alarm", state: "armed_home", on: true, icon: "shield", arms: ["arm_home", "arm_away", "arm_night"] },
		"weather.home": { name: "Weather", state: "partlycloudy", on: false, icon: "cloud-sun", current: 12.5 },
		"calendar.family": { name: "Family", state: "off", on: false, icon: "clock", title: "Dentist", starts: "2026-12-24 09:30:00" },
		"event.doorbell": { name: "Doorbell", state: iso(T - 900), on: false, icon: "bell", cls: "doorbell" },
		"person.sam": { name: "Sam", state: "home", on: true, icon: "user" },
		"camera.door": { name: "Front door camera", state: "idle", on: false, icon: "video" },
		"todo.shopping": { name: "Shopping", state: 3, on: false, icon: "list" },
		"scene.movie": { name: "Movie night", state: iso(T), on: false, icon: "star" },
		"scene.dinner": { name: "Dinner", state: iso(T), on: false, icon: "star" },
		"script.goodnight": { name: "Good night", state: "off", on: false, icon: "play" },
		"update.core": { name: "Core update", state: "on", on: true, icon: "download" },
	};
	const values = {
		"sensor.living_temp": 21.4,
		"sensor.living_humidity": 48,
		"sensor.solar": 1840,
		"sensor.oven": 2.1,
		"sensor.door_battery": 9,
		"binary_sensor.window": "on",
		"binary_sensor.leak": "off",
		"binary_sensor.motion": "on",
	};
	const rooms = {
		living_room: {
			name: "Living room",
			lights: ["light.floor_lamp", "light.shelf_strip", "light.ceiling"],
			temp: "sensor.living_temp",
			humidity: "sensor.living_humidity",
			things: [
				"light.floor_lamp",
				"light.shelf_strip",
				"light.ceiling",
				"climate.living",
				"cover.blinds",
				"media_player.speaker",
				"vacuum.robot",
				"scene.movie",
				"scene.dinner",
			],
			sensors: ["sensor.living_temp", "sensor.living_humidity"],
			alerts: [],
		},
		kitchen: {
			name: "Kitchen",
			lights: ["light.counter"],
			temp: null,
			humidity: null,
			things: ["light.counter", "switch.coffee", "water_heater.boiler"],
			sensors: ["binary_sensor.window", "binary_sensor.leak"],
			alerts: [],
		},
		hall: {
			name: "Hall",
			lights: [],
			temp: null,
			humidity: null,
			things: ["lock.front_door", "cover.garage", "alarm_control_panel.home", "script.goodnight"],
			sensors: ["binary_sensor.motion"],
			alerts: ["sensor.door_battery"],
		},
		garden: { name: "Garden", lights: [], temp: null, humidity: null, things: ["lawn_mower.garden"], sensors: ["sensor.solar"], alerts: [] },
	};
	const todo = [
		{ uid: "a", summary: "Oat milk", done: false, due: "2026-12-20" },
		{ uid: "b", summary: "Fresh basil", done: false, due: "2030-01-04" },
		{ uid: "c", summary: "Coffee beans", done: false },
		{ uid: "d", summary: "Butter", done: true },
	];
	const media = {
		title: "Paper Lanterns",
		artist: "Harbor Static",
		album: "Slow Weather",
		playing: true,
		pos: 84,
		dur: 215,
		at: T,
		volume: 0.4,
		muted: false,
		source: "Line in",
		art: false,
	};
	const feed = [
		{ id: "f1", icon: "bell", title: "Someone is at the front door", body: "Doorbell", time: T - 600 },
		{ id: "f2", icon: "bolt", title: "Washing machine finished", body: "Cycle done, 1 h 12 min", time: T - 300 },
	];
	const longName = "A device with an extremely long name that goes past sixty characters in total";
	const word = "Pneumonoultramicroscopicsilicovolcanoconiosis_unbroken_sensor";
	const bigInfo: Record<string, Rec> = { ...info };
	const bigValues: Record<string, unknown> = { ...values };
	const bigDevices: Record<string, Rec> = Object.fromEntries(Object.entries(devices).map(([id, e], i) => [id, { ...e, name: i % 2 ? word : longName }]));
	const bigRooms: Record<string, unknown> = {};
	for (let a = 0; a < 25; a++) {
		const lights = Array.from({ length: 6 }, (_, i) => `light.l${a}_${i}`);
		const sensors = Array.from({ length: 24 }, (_, i) => `sensor.s${a}_${i}`);
		lights.forEach((id, i) => (bigDevices[id] = light(i ? `Light ${a} ${i}` : longName, i / 6)));
		sensors.forEach((id, i) => {
			bigInfo[id] = { name: i ? `Reading ${a} ${i}` : word, unit: ["°C", "%", "lx"][i % 3], cls: ["temperature", "humidity", "illuminance"][i % 3], icon: "chart" };
			bigValues[id] = 123456.78 + i;
		});
		bigRooms[`room_${a}`] = {
			name: a ? `Room ${a}` : longName,
			lights,
			temp: sensors[0],
			humidity: sensors[1],
			things: [...lights, ...(a ? [] : Object.keys(devices))],
			sensors,
			alerts: [],
		};
	}
	const link = { connected: true, status: "ready", lights_on: 3, on: {}, state: {}, names: {}, brightness: {}, level: {}, current: {}, target: {} };
	const state = {
		homeassistant: link,
		homeassistant_entities: [devices],
		homeassistant_info: info,
		homeassistant_values: values,
		homeassistant_fresh: { "sensor.living_temp": 21.6 },
		homeassistant_rooms: rooms,
		homeassistant_meters: ["sensor.solar", "sensor.oven"],
		homeassistant_todo: { "todo.shopping": todo },
		homeassistant_media: { "media_player.speaker": media },
		homeassistant_feed: feed,
	};
	const wave = (n: number, low: number, high: number) =>
		Array.from({ length: n }, (_, i) => [T - (n - i) * 900, low + ((high - low) * (1 + Math.sin((i - n) / 9 + 0.8) + Math.sin((i - n) / 3.1) / 3)) / 2.6]);
	return {
		state,
		long: {
			...state,
			homeassistant_entities: [bigDevices],
			homeassistant_info: bigInfo,
			homeassistant_values: bigValues,
			homeassistant_rooms: { living_room: bigRooms.room_0, ...bigRooms },
			homeassistant_todo: { "todo.shopping": Array.from({ length: 60 }, (_, i) => ({ uid: `t${i}`, summary: i ? longName : word, done: i % 5 === 4, due: "2026-12-20" })) },
			homeassistant_media: { "media_player.speaker": { ...media, title: longName, artist: word } },
			homeassistant_feed: Array.from({ length: 30 }, (_, i) => ({ id: `f${i}`, icon: "bell", title: longName, body: `${longName}. `.repeat(4), time: T - i * 60 })),
		},
		empty: {
			homeassistant: { ...link, connected: false, status: "off", lights_on: null },
			homeassistant_entities: [{}],
			homeassistant_info: {},
			homeassistant_values: {},
			homeassistant_fresh: {},
			homeassistant_rooms: {},
			homeassistant_meters: [],
			homeassistant_todo: {},
			homeassistant_media: {},
			homeassistant_feed: [],
		},
		routes: { "/p/homeassistant/history": { points: wave(96, 19.2, 22.4) }, "/p/homeassistant/watch": { ok: true } },
		widgets: {
			"homeassistant.player": { entity: "media_player.speaker" },
			"homeassistant.entity": { entity: "light.floor_lamp" },
			"homeassistant.thermostat": { entity: "climate.living" },
			"homeassistant.camera": { entity: "camera.door" },
			"homeassistant.room": { area: "living_room" },
			"homeassistant.home": { rooms: [] },
			"homeassistant.covers": { area: "", entities: ["cover.blinds", "cover.garage"] },
			"homeassistant.scenes": { entities: ["scene.movie", "scene.dinner", "script.goodnight"] },
			"homeassistant.remote": { entity: "media_player.speaker" },
			"homeassistant.alarm": { entity: "alarm_control_panel.home" },
			"homeassistant.graph": { entity: "sensor.living_temp", hours: "24" },
			"homeassistant.todo": { entity: "todo.shopping", done: true },
		},
	};
};
export default make;
