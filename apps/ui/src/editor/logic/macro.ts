import type { Action } from "../../core/store";

/** One key or one click of a recording, as apps/server/dashhub/automation/recorder.py keeps it. Times are in seconds. */
export type Step = { at: number; held: string[]; key?: string; button?: string; x?: number; y?: number; hold?: number };
/** The waits between the actions: the ones recorded, the same one everywhere, or none. */
export type Pace = "mine" | "same" | "none";

const LONG = 0.35,
	DOUBLE = 0.45,
	TOGETHER = 0.06,
	// What sending a key takes by itself, taken off the wait that follows.
	SENDING = 0.1,
	LONGEST_WAIT = 10;

const typed = (s: Step) => !!s.key && (/^\p{L}$/u.test(s.key) || s.key === "space") && s.held.every((k) => k === "shift");
const char = (s: Step) => (s.key === "space" ? " " : s.held.length ? s.key!.toUpperCase() : s.key!);
const near = (a: Step, b: Step) => Math.hypot((a.x ?? 0) - (b.x ?? 0), (a.y ?? 0) - (b.y ?? 0)) < 6;
const round = (n: number) => Math.round(n * 100) / 100;

const pauses = (seconds: number): Action[] => {
	const out: Action[] = [];
	for (let left = round(seconds); left >= 0.05; left = round(left - LONGEST_WAIT)) out.push({ do: "flow.delay", ms: Math.round(Math.min(left, LONGEST_WAIT) * 1000) });
	return out;
};

/** The actions with the pauses changed by hand, by their place in the list. A pause of 0 goes away. */
export const withPauses = (actions: Action[], changed: Record<number, number>) => actions.flatMap((a, i) => (i in changed ? pauses(changed[i]) : [a]));

export function toActions(steps: Step[], pace: Pace, gap: number): Action[] {
	const out: Action[] = [];
	let free = 0;
	for (let i = 0; i < steps.length; i++) {
		const s = steps[i];
		if (s.button && !["left", "right", "middle"].includes(s.button)) continue;
		if (out.length) out.push(...pauses(pace === "mine" ? s.at - free : pace === "same" ? gap : 0));
		if (s.button) {
			const next = steps[i + 1];
			const double = next?.button === s.button && next.at - s.at < DOUBLE && near(s, next);
			if (double) i++;
			free = steps[i].at + (steps[i].hold ?? 0);
			out.push({
				do: "mouse.click",
				button: s.button,
				double,
				...(s.x === undefined ? {} : { spot: { x: s.x, y: s.y } }),
				...(s.held.length ? { keys: s.held.join("+") } : {}),
			});
			continue;
		}
		if (pace !== "mine") {
			let end = i;
			while (steps[end + 1] && typed(steps[end]) && typed(steps[end + 1])) end++;
			if (end - i >= 2) {
				out.push({
					do: "keyboard.text",
					text: steps
						.slice(i, end + 1)
						.map(char)
						.join(""),
				});
				i = end;
				continue;
			}
		}
		const keys = [...s.held, s.key!];
		let up = s.at + (s.hold ?? 0);
		while (steps[i + 1]?.key && steps[i + 1].at - s.at <= TOGETHER && up - steps[i + 1].at > SENDING) {
			keys.push(steps[++i].key!);
			up = Math.max(up, steps[i].at + (steps[i].hold ?? 0));
		}
		const hold = round(up - s.at);
		out.push({ do: "keyboard.hotkey", keys: keys.join("+"), ...(hold >= LONG ? { hold } : {}) });
		free = s.at + SENDING + (hold >= LONG ? hold - SENDING / 2 : 0);
	}
	return out;
}
