import { computed, signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { hourMinute, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { faceFor } from "../core/registry";
import { carryOn, check, deck, dimmed, goToSleep, lingering, link, live as state, online, plugins, viewport } from "../core/store";
import { useClock } from "../core/useClock";
import { swallow, worksAlone } from "./idle";
import { PageGrid } from "./PageGrid";
import { pullIn } from "./pull";

export const SLEEP_SHOWS = ["date", "weather", "hours"];
export const sleepShows = (): string[] => deck.value?.idle.sleep ?? ["date", "weather"];

export type SleepWeather = { temp: number; icon: string; condition: string; hours?: { time: string; temp: number; icon: string }[] };

// The codes of plugins/weather/plugin.py: with the PC off, the screen asks Open-Meteo itself.
const LOOKS: [number[], string, string][] = [
	[[0], "weather.clear_sky", "sun"],
	[[1, 2], "weather.partly_cloudy", "cloud-sun"],
	[[3], "weather.overcast", "cloud"],
	[[45, 48], "weather.fog", "fog"],
	[[51, 53, 55, 56, 57], "weather.drizzle", "rain"],
	[[61, 63, 65, 66, 67, 80, 81, 82], "weather.rain", "rain"],
	[[71, 73, 75, 77, 85, 86], "weather.snow", "snow"],
	[[95, 96, 99], "weather.thunderstorm", "bolt"],
];

export function look(code: number, day: unknown): [string, string] {
	const [, label, icon] = LOOKS.find(([codes]) => codes.includes(code)) ?? [[], "", "cloud"];
	return [label && t(label), !day && (icon === "sun" || icon === "cloud-sun") ? "moon" : icon];
}

export function liveWeather(data: any): SleepWeather {
	const { current: now, hourly } = data;
	const [condition, icon] = look(now.weather_code, now.is_day);
	const hours = (hourly?.time ?? []).slice(1, 6).map((at: string, i: number) => ({
		time: at.slice(11, 16),
		temp: Math.round(hourly.temperature_2m[i + 1]),
		icon: look(hourly.weather_code[i + 1], hourly.is_day[i + 1])[1],
	}));
	return { temp: Math.round(now.temperature_2m), icon, condition, hours };
}

function useLiveWeather(on: boolean) {
	const [live, setLive] = useState<SleepWeather | null>(null);
	const weather = state.value.weather;
	const lat = weather?.place?.lat,
		lon = weather?.place?.lon;
	const unit = weather?.units?.wind === "mph" ? "&temperature_unit=fahrenheit" : "";
	useEffect(() => {
		if (!on || lat == null || lon == null) return setLive(null);
		const url =
			`https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&timezone=auto&forecast_hours=6` +
			`&current=temperature_2m,weather_code,is_day&hourly=temperature_2m,weather_code,is_day${unit}`;
		const load = () =>
			fetch(url, { signal: AbortSignal.timeout(10000) })
				.then((r) => r.json())
				.then((d) => setLive(liveWeather(d)))
				.catch(() => {});
		void load();
		const id = setInterval(load, 15 * 60_000);
		return () => clearInterval(id);
	}, [on, lat, lon, unit]);
	return live;
}

const hour = (time: string) => new Date(2000, 0, 1, Number(time.slice(0, 2))).toLocaleTimeString(locale(), { hour: "numeric" });

/** The widgets an extension says it can draw without the PC. */
export const offlineTypes = computed(() => new Set(plugins.value.flatMap((p) => p.widgets.filter((w) => w.offline).map((w) => w.type))));

export function SleepFace({ shows, weather, style }: { shows: string[]; weather?: SleepWeather | null; style?: Record<string, any> }) {
	const now = useClock(true);
	return (
		<div class="link sleep" style={style}>
			<time class="link-time">{hourMinute(now)}</time>
			{shows.includes("date") && <span class="link-date">{now.toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" })}</span>}
			{shows.includes("weather") && weather?.temp !== undefined && (
				<span class="link-wx">
					<Icon name={weather.icon} size={28} />
					{weather.temp}° {weather.condition}
				</span>
			)}
			{shows.includes("hours") && !!weather?.hours?.length && (
				<ol class="link-hours">
					{weather.hours.map((h) => (
						<li key={h.time}>
							<span>{hour(h.time)}</span>
							<Icon name={h.icon} size={28} />
							<b>{h.temp}°</b>
						</li>
					))}
				</ol>
			)}
		</div>
	);
}

const REST_AFTER_MS = 35_000;

/** Whether someone is there: true again for a while after each touch. The touch that wakes the screen does nothing else. */
function useAwake(on: boolean, onWake: () => void) {
	const [awake, setAwake] = useState(true);
	const resting = useRef(false);
	const rest = () => {
		resting.current = true;
		setAwake(false);
	};
	useEffect(() => {
		if (!on) return;
		let timer = 0;
		const later = () => {
			clearTimeout(timer);
			timer = window.setTimeout(rest, REST_AFTER_MS);
		};
		const touch = (e: Event) => {
			later();
			if (!resting.current) return;
			resting.current = false;
			swallow(e);
			setAwake(true);
			onWake();
		};
		resting.current = false;
		setAwake(true);
		later();
		for (const type of ["pointerdown", "keydown"]) window.addEventListener(type, touch, true);
		return () => {
			clearTimeout(timer);
			for (const type of ["pointerdown", "keydown"]) window.removeEventListener(type, touch, true);
		};
	}, [on]);
	return [awake, rest] as const;
}

/** In the Android app, whether this page keeps the screen while the PC is away. Otherwise the app shows its own notice. */
const hosted = signal(false);
Object.assign(window, {
	dashhubLost: () => {
		const lost = deck.value?.idle.lost;
		if (!lost || (lost === "pet" && !faceFor("pet"))) return false;
		hosted.value = true;
		if (link.value === "up") goToSleep();
		return true;
	},
	dashhubBack: () => {
		if (hosted.value) void check();
		return hosted.value || online.value;
	},
});

function LostPage() {
	const { pages, idle } = deck.value!;
	const page = pages.find((p) => p.id === idle.lost_page) ?? pages.find((p) => !p.target) ?? pages[0];
	const offline = offlineTypes.value;
	return (
		<section class="page" inert>
			<PageGrid page={idle.lost_all ? page : { ...page, widgets: page.widgets.filter((w) => worksAlone(w, offline)) }} />
		</section>
	);
}

/** The app or the Cast screen closes. A browser only lets a page close its own window, so elsewhere the screen turns black. */
function quit() {
	if (document.documentElement.dataset.companion !== undefined) return location.assign("/_companion/quit");
	if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
	window.close();
}

/** Over the pages while the PC does not answer, until someone resumes or it comes back. `covered`: the Android app shows its own screen. */
export function LinkLayer({ covered = false }: { covered?: boolean }) {
	const away = link.value !== "up";
	const shows = away && !(covered && link.value === "down" && !hosted.value);
	const [open, setOpen] = useState(false);
	const [instead, setInstead] = useState<"clock" | "black" | null>(null);
	const [edge, setEdge] = useState<(() => number) | null>(null);
	const box = useRef<HTMLDivElement>(null);
	const bar = useRef<HTMLDivElement>(null);
	const [top, setTop] = useState(0);
	const [awake, rest] = useAwake(open, () => void check(true));
	const now = useClock(open, 15_000);
	const Pet = faceFor("pet");
	const lost = instead ?? deck.value?.idle.lost ?? "clock";
	const face = lost === "pet" && !Pet ? "clock" : lost;
	const wanted = sleepShows();
	const weather = useLiveWeather(open && (face === "pet" || (face === "clock" && (wanted.includes("weather") || wanted.includes("hours")))));

	useLayoutEffect(() => {
		if (shows) setOpen(true);
	}, [shows]);
	useLayoutEffect(() => {
		document.documentElement.toggleAttribute("data-lost", open);
		return () => document.documentElement.removeAttribute("data-lost");
	}, [open]);
	useLayoutEffect(() => {
		lingering.value = open && (face === "pet" || instead === "black");
		return () => void (lingering.value = false);
	}, [open, face, instead]);
	useLayoutEffect(() => setTop(bar.current?.offsetHeight ?? 0), [open, viewport.value, face]);

	const close = () => {
		setEdge(null);
		if (link.value !== "up") return;
		setOpen(false);
		setInstead(null);
		hosted.value = false;
	};
	const leave = () => {
		if (face !== "pet" || dimmed.value || !box.current) return close();
		const from = pullIn(box.current, close);
		if (link.value === "up" && from() > 0) setEdge(() => from);
	};
	// Someone is playing: the pages wait until they are asked for or the screen is left alone. After Quit, they wait for a touch.
	const stays = instead === "black" ? !awake : face === "pet" && awake;
	useEffect(() => {
		if (open && !away && !edge && !stays) leave();
	}, [open, away, stays]);

	if (!open) return null;
	const resume = () => {
		carryOn();
		void check();
		leave();
	};
	const leaveApp = () => {
		setInstead("black");
		rest();
		quit();
	};
	const drift = awake ? undefined : { transform: `translate(${((now.getMinutes() % 5) - 2) * 5}px, ${((now.getMinutes() % 3) - 1) * 5}px)` };
	return (
		<div ref={box} class={`link lost lost-${face}${awake ? "" : " rests"}`} role="alertdialog" aria-modal="true" aria-label={t("hub.pc_not_reachable")} data-noswipe>
			<div class="lost-face" style={{ ...drift, "--lost-top": `${top}px` }}>
				{face === "pet" && Pet && <Pet mode="lost" awake={awake && !edge} weather={weather ? { ...state.value.weather, ...weather } : state.value.weather} top={top} edge={edge ?? undefined} />}
				{/* Until Open-Meteo answers, the last weather the PC sent, without its hours: they may be old. */}
				{face === "clock" && <SleepFace shows={wanted} weather={weather ?? { ...state.value.weather, hours: undefined }} />}
				{face === "page" && <LostPage />}
			</div>
			<div class="lost-bar" ref={bar} inert={!awake || !!edge}>
				<button type="button" class="link-btn primary" onClick={resume}>
					{t("hub.resume")}
				</button>
				<button type="button" class="link-btn" onClick={() => (face === "pet" ? setInstead("clock") : leaveApp())}>
					{t("hub.quit")}
				</button>
				<p class="link-msg" role="status">
					{t(away ? "hub.pc_not_reachable" : "hub.pc_is_back")}
				</p>
			</div>
		</div>
	);
}
