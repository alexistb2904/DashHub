import type { MakeFixture } from "../fixture";

const SCENES = ["Starting soon", "Gameplay", "Just chatting", "Be right back"];
const INPUTS = ["Desktop audio", "Mic", "Music"];

const make: MakeFixture = () => {
	const obs = (scenes: string[], inputs: string[]) => ({
		connected: true,
		status: "ready",
		scene: scenes[1],
		scenes,
		current: { [scenes[1]]: true },
		previous: scenes[0],
		streaming: true,
		recording: true,
		paused: false,
		reconnecting: false,
		replay: true,
		virtualcam: false,
		studio: false,
		preview: "",
		previewing: {},
		muted: Object.fromEntries(inputs.map((i) => [i, false])),
		volume: Object.fromEntries(inputs.map((i, n) => [i, 0.3 + (n % 7) / 10])),
		inputs,
		mixer: inputs,
		monitored: {},
		visible: {},
		filters: {},
		playing: {},
		profile: "Main",
		profile_on: { Main: true },
		collection: "Main",
		collection_on: { Main: true },
		transition: "Fade",
		transition_on: { Fade: true },
		transition_ms: 300,
		meters: false,
		mic: "Mic",
		mic_muted: false,
	});
	const long = "A scene with a very long name for the stream overlay Supercalifragilisticexpialidocious";
	return {
		state: {
			obs: obs(SCENES, INPUTS),
			obs_stats: {
				cpu: 6.4,
				memory: 418,
				fps: 60,
				frame_ms: 2.1,
				disk: 214.6,
				low_disk: false,
				bitrate: 6040,
				dropped: 12,
				dropped_pct: 0.02,
				dropping: 0,
				dropping_now: false,
			},
			obs_time: { stream: "1:12:32", record: "00:40:02" },
		},
		long: {
			obs: obs([long, ...Array.from({ length: 30 }, (_, i) => `Scene ${i + 1}`)], [long, ...Array.from({ length: 12 }, (_, i) => `Input ${i + 1}`)]),
		},
		empty: { obs: { connected: false, status: "off" } },
	};
};

export default make;
