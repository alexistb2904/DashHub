export type Side = "left" | "top" | "right" | "bottom" | "all";
export type Zone = Side | "";
export type Section = { light: string; side: Side | "none"; first: number; last: number; flip?: boolean; from?: number; to?: number; hand?: boolean };

const UPRIGHT = new Set<Zone>(["left", "right"]);
// How long a side is on a wide screen.
const LONG: Record<Side, number> = { left: 9, right: 9, top: 16, bottom: 16, all: 0 };

export const sameSections = (a: Section, b: Section) => a.side === b.side && a.first === b.first && a.last === b.last;

// Where the corner shared with a neighbor falls along a side: 0 is its top or left end.
function corner(side: Side, next?: Zone) {
	if (!next || next === "all" || side === "all" || UPRIGHT.has(side) === UPRIGHT.has(next)) return undefined;
	return next === "top" || next === "left" ? 0 : 1;
}

export function zonesOf(sections: Section[], light: string, leds: number): Zone[] {
	const out: Zone[] = Array(leds).fill("");
	for (const s of sections) if (s.light === light && s.side !== "none") for (let i = s.first; i <= Math.min(s.last, leds); i++) out[i - 1] = s.side;
	return out;
}

// Turns painted LEDs into sections. A strip runs through the corners, so its neighbors tell which way each one goes,
// and the sides it covers whole tell how far it reaches along the one where it stops.
// A section keeps what was set by hand until its LEDs change.
export function arrange(light: string, zones: Zone[], before: Section[] = []): Section[] {
	const runs: { side: Side; first: number; last: number }[] = [];
	zones.forEach((side, i) => {
		const run = runs[runs.length - 1];
		if (!side) return;
		if (run && run.side === side && run.last === i) run.last = i + 1;
		else runs.push({ side, first: i + 1, last: i + 1 });
	});
	if (!runs.length) return [{ light, side: "none", first: 1, last: zones.length }];
	const ends = runs.map((r, i) => {
		const [a, b] = [runs[i - 1], runs[i + 1]];
		return [a?.last === r.first - 1 ? corner(r.side, a.side) : undefined, b?.first === r.last + 1 ? corner(r.side, b.side) : undefined];
	});
	const steps = runs.flatMap((r, i) => (ends[i].every((e) => e !== undefined) && ends[i][0] !== ends[i][1] ? [LONG[r.side] / (r.last - r.first + 1)] : []));
	const step = steps.length ? steps.reduce((a, b) => a + b) / steps.length : 0;
	return runs.map((r, i) => {
		const kept = before.find((s) => s.hand && s.light === light && sameSections(s, { ...r, light }));
		if (kept) return kept;
		if (r.side === "all") return { light, ...r };
		const [start, end] = ends[i];
		const flip = start !== undefined ? start === 1 : end !== undefined ? end === 0 : r.side === "left" || r.side === "bottom";
		const anchor = start ?? end;
		const share = step && (start === undefined) !== (end === undefined) ? ((r.last - r.first + 1) * step) / LONG[r.side] : 1;
		if (share > 0.85) return { light, ...r, flip, from: 0, to: 1 };
		const reach = Math.round(share * 100) / 100;
		return { light, ...r, flip, from: anchor === 0 ? 0 : 1 - reach, to: anchor === 0 ? reach : 1 };
	});
}
