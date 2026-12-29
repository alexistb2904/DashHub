import type { Idle, Saver, Widget } from "../core/store";

export const SAVERS: Saver[] = ["dim", "clock", "pet", "photos", "page", "black"];
export const LOST = ["clock", "pet", "page", "black"] as const;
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

/** The touch that wakes a screen does nothing else. Its click comes after the screen has changed, and would land on what it uncovered. */
export function swallow(touch: Event) {
	const next = new AbortController();
	const stop = (e: Event) => {
		e.stopPropagation();
		e.preventDefault();
	};
	stop(touch);
	window.addEventListener("click", stop, { capture: true, signal: next.signal });
	for (const type of ["pointerdown", "keydown"]) window.addEventListener(type, () => next.abort(), { capture: true, signal: next.signal });
}

const ALONE = new Set(["clock", "worldclock"]);

/** Whether a widget still tells the truth without the PC. `offline` holds the types an extension says it of. */
export function worksAlone(w: Widget, offline: Set<string>): boolean {
	if (w.type === "stack") return !!w.children?.length && w.children.every((x: Widget) => worksAlone(x, offline));
	return ALONE.has(w.type) || offline.has(w.type) || (w.type === "text" && !String(w.text ?? "").includes("{"));
}
