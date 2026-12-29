import "../../src/widgets/OpenWindows";
import type { MakeFixture } from "../fixture";
const make: MakeFixture = () => {
	const apps = ["Spotify", "Discord", "Firefox", "Steam", "OBS Studio", "VLC media player", "Microsoft Teams", "Telegram"];
	const channels = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => ({
			app: `app${i}.exe`,
			name: long ? `${apps[i % apps.length]} ${"Extraordinarilylongapplicationname".repeat(2)} ${i}` : apps[i % apps.length] + (i > 7 ? ` ${i}` : ""),
			volume: ((i * 23 + 15) % 100) / 100,
			muted: i % 4 === 3,
		}));
	const build = (c: ReturnType<typeof channels>) => ({
		windows: {
			locked: false,
			idle: 12,
			away: false,
			mic: false,
			mic_apps: [],
			camera: false,
			camera_apps: [],
			commands: {},
			apps: Object.fromEntries(c.map((x) => [x.app, x.volume])),
			app_muted: Object.fromEntries(c.map((x) => [x.app, x.muted])),
			mixer: c,
		},
	});
	const titles = ["Discover Weekly", "#general", "DashHub on GitHub", "Library", "Scene 1", "", "Weekly review", "Saved messages"];
	const open = (n: number, long: boolean) => ({
		windows_open: {
			list: Array.from({ length: n }, (_, i) => ({
				id: `${1000 + i}`,
				app: `app${i % apps.length}.exe`,
				name: long ? `${apps[i % apps.length]} ${"Extraordinarilylongapplicationname".repeat(2)}` : apps[i % apps.length],
				title: long ? "Quarterly planning notes and everything that was left over from the last meeting" : titles[i % titles.length],
				min: i % 4 === 3,
				active: i === 2,
			})),
		},
	});
	return {
		state: { ...build(channels(5, false)), ...open(7, false) },
		long: { ...build(channels(30, true)), ...open(40, true) },
		empty: { ...build([]), ...open(0, false) },
		routes: {},
		widgets: { "windows.mixer": {}, "windows.open_windows": {} },
	};
};
export default make;
