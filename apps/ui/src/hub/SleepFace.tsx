import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { PING_EVERY, carryOn, check, cycle, deck, goToSleep, link, live as state } from "../core/store";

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

export function useClock(on: boolean, every = 1000) {
	const [now, setNow] = useState(() => new Date());
	useEffect(() => {
		if (!on) return;
		setNow(new Date());
		const id = setInterval(() => setNow(new Date()), every);
		return () => clearInterval(id);
	}, [on, every]);
	return now;
}

export const clock = (now: Date) => now.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
const hour = (time: string) => new Date(2000, 0, 1, Number(time.slice(0, 2))).toLocaleTimeString(locale(), { hour: "numeric" });

export function SleepFace({ shows, weather, onWake, style }: { shows: string[]; weather?: SleepWeather | null; onWake?: () => void; style?: Record<string, any> }) {
	const now = useClock(true);
	return (
		<div class="link sleep" data-noswipe onPointerDown={onWake} style={style}>
			<time class="link-time">{clock(now)}</time>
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

// Covered: the Android app watches the PC itself and shows its own screen, so this one would only flash before it.
export function LinkLayer({ covered = false }: { covered?: boolean }) {
	const mode = link.value;
	const shows = sleepShows();
	const live = useLiveWeather(mode === "sleep" && (shows.includes("weather") || shows.includes("hours")));
	const now = useClock(mode === "down");
	if (mode === "up" || (covered && mode === "down")) return null;
	// Until Open-Meteo answers, the last weather the PC sent, without its hours: they may be old.
	if (mode === "sleep") return <SleepFace shows={shows} weather={live ?? { ...state.value.weather, hours: undefined }} onWake={() => void check(true)} />;
	return (
		<div class="link down" role="alertdialog" aria-modal="true" aria-label={t("hub.pc_not_reachable")} data-noswipe>
			<div class="link-bar" key={cycle.value} style={{ "--every": `${PING_EVERY}s` }} />
			<time class="link-time">{clock(now)}</time>
			<p class="link-msg">{t("hub.pc_not_reachable")}</p>
			<div class="link-actions">
				<button type="button" class="link-btn primary" onClick={carryOn}>
					{t("hub.continue")}
				</button>
				<button type="button" class="link-btn" onClick={goToSleep}>
					{t("hub.sleep")}
				</button>
			</div>
		</div>
	);
}
