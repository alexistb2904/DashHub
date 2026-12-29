import type { Idle, Saver } from "../core/store";

export const SAVERS: Saver[] = ["dim", "clock", "photos", "page", "black"];
export const OVERLAYS = ["time", "music", "notification"];

const minutes = (hour: string) => Number(hour.slice(0, 2)) * 60 + Number(hour.slice(3, 5));

export function within(now: Date, from: string, to: string) {
	const at = now.getHours() * 60 + now.getMinutes(),
		start = minutes(from),
		end = minutes(to);
	return start < end ? at >= start && at < end : at >= start || at < end;
}

/** A screen's own choice replaces the deck's for the day. The night hours, when set, win on every screen. */
export function saverAt(idle: Idle, now: Date, screen?: Saver): Saver {
	const night = idle.night;
	if (night && within(now, night.from, night.to)) return night.mode;
	return screen ?? idle.mode ?? "dim";
}
