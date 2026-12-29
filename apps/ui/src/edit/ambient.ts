export type Side = "left" | "top" | "right" | "bottom" | "all";
export type Zone = Side | "";
// Left, top, right and bottom, from 0 to 1 of the screen.
export type Box = [number, number, number, number];
// `zone` is the part of the screen a section follows, `own` when it was set by hand. `x` and `y` place a single lamp, beyond 0 and 1 around the screen.
export type Section = {
	light: string;
	side: Side | "none";
	first: number;
	last: number;
	flip?: boolean;
	from?: number;
	to?: number;
	hand?: boolean;
	far?: number;
	zone?: Box;
	own?: boolean;
	x?: number;
	y?: number;
};

const UPRIGHT = new Set<Zone>(["left", "right"]);
// How long a side is on a wide screen.
const LONG: Record<Side, number> = { left: 9, right: 9, top: 16, bottom: 16, all: 0 };

// The width of the screen is 1: a light can be this far from it.
export const REACH = 0.25;
export const ASPECT = 16 / 9;
const LEAST = 0.02;
const within = (v: number, low = 0, high = 1) => Math.min(high, Math.max(low, v));
const round = (v: number) => Math.round(v * 1000) / 1000;

// A strip can go past the ends of its side, as far as a light can be from the screen.
export const past = (side: Side | "none") => REACH * (UPRIGHT.has(side as Side) ? ASPECT : 1);

export function stretch(s: Section, key: "from" | "to", at: number): Partial<Section> {
	const { from = 0, to = 1 } = s;
	const room = past(s.side);
	return { [key]: round(key === "from" ? within(at, -room, to - LEAST) : within(at, from + LEAST, 1 + room)) };
}

export function slide(s: Section, by: number): Partial<Section> {
	const { from = 0, to = 1 } = s;
	const room = past(s.side);
	const moved = within(by, -room - from, 1 + room - to);
	return { from: round(from + moved), to: round(to + moved) };
}

// The part of a box that is on the screen.
export function clip([left, top, right, bottom]: Box): Box {
	const [x, y] = [within(left, 0, 1 - LEAST), within(top, 0, 1 - LEAST)];
	return [x, y, within(right, x + LEAST), within(bottom, y + LEAST)];
}

export function edgeZone(box: Box, edge: number, at: number): Box {
	const out = [...box] as Box;
	out[edge] = round(edge < 2 ? within(at, 0, box[edge + 2] - LEAST) : within(at, box[edge - 2] + LEAST));
	return out;
}

export const sameSections = (a: Section, b: Section) => a.side === b.side && a.first === b.first && a.last === b.last;

// Where the corner shared with a neighbor falls along a side: 0 is its top or left end.
function corner(side: Side, next?: Zone) {
	if (!next || next === "all" || side === "all" || UPRIGHT.has(side) === UPRIGHT.has(next)) return undefined;
	return next === "top" || next === "left" ? 0 : 1;
}

export function placeOf(s: Section): [number, number] {
	if (s.x !== undefined && s.y !== undefined) return [s.x, s.y];
	const gap = 0.04 + (s.far ?? 0) * REACH;
	return { left: [-gap, 0.5], right: [1 + gap, 0.5], top: [0.5, -gap * ASPECT], bottom: [0.5, 1 + gap * ASPECT], all: [0.5, 0.5], none: [0.5, 0.5] }[s.side] as [number, number];
}

// What a light follows until someone says otherwise: what is next to it, and more of it the farther it is.
export function autoZone(s: Section, lone: boolean): Box {
	const far = s.far ?? 0;
	if (s.side === "all" || s.side === "none") return [0, 0, 1, 1];
	const { from = 0, to = 1 } = s;
	const deep = lone ? 0.3 + 0.7 * far : 0.12 + 0.5 * far;
	if (s.x !== undefined && s.y !== undefined) {
		const at = [s.x, s.y].map((v) => round(within(within(v) - deep / 2, 0, 1 - deep)));
		return [at[0], at[1], round(at[0] + deep), round(at[1] + deep)];
	}
	return { left: [0, from, round(deep), to], right: [round(1 - deep), from, 1, to], top: [from, 0, to, round(deep)], bottom: [from, round(1 - deep), to, 1] }[s.side] as Box;
}

// Without a distance or a zone, a section keeps reading the very edge of the screen.
export function settle(s: Section, lone: boolean): Section {
	if (s.own && s.zone) return s;
	const { zone: _, own: __, far, ...rest } = s;
	const next: Section = far ? { ...rest, far } : rest;
	return far || s.x !== undefined ? { ...next, zone: autoZone(next, lone) } : next;
}

export function placeLamp(x: number, y: number): Partial<Section> {
	const at = { x: round(within(x, -REACH, 1 + REACH)), y: round(within(y, -REACH * ASPECT, 1 + REACH * ASPECT)) };
	const [dx, dy] = [at.x - within(at.x), (at.y - within(at.y)) / ASPECT];
	if (!dx && !dy) return { ...at, side: "all", far: 0 };
	const side: Side = Math.abs(dx) >= Math.abs(dy) ? (dx < 0 ? "left" : "right") : dy < 0 ? "top" : "bottom";
	return { ...at, side, far: round(within(Math.hypot(dx, dy) / REACH)) };
}

// Moves a lamp away from the closest point of the screen, in the direction it already is.
export function pushLamp(s: Section, far: number): Partial<Section> {
	const [x, y] = placeOf(s);
	const [dx, dy] = [x - within(x), (y - within(y)) / ASPECT];
	const length = Math.hypot(dx, dy);
	return length ? placeLamp(within(x) + (dx / length) * Math.max(0.01, far) * REACH, within(y) + (dy / length) * Math.max(0.01, far) * REACH * ASPECT) : {};
}

// `corner` holds the two edges of the box that follow the pointer. Without it, the whole box moves.
export function dragZone(box: Box, dx: number, dy: number, corner?: [0 | 2, 1 | 3]): Box {
	if (!corner) {
		const [mx, my] = [within(dx, -box[0], 1 - box[2]), within(dy, -box[1], 1 - box[3])];
		return [round(box[0] + mx), round(box[1] + my), round(box[2] + mx), round(box[3] + my)];
	}
	return corner.reduce((out, edge, i) => edgeZone(out, edge, box[edge] + (i ? dy : dx)), box);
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
		// Painting a few more LEDs keeps the distance and the zone of their side.
		const same = before.find((s) => s.light === light && s.side === r.side && (s.far || s.own));
		const keep = same && { ...(same.far && { far: same.far }), ...(same.own && { own: true, zone: same.zone }) };
		const done = (s: Section) => (keep ? settle({ ...s, ...keep }, zones.length === 1) : s);
		if (r.side === "all") return done({ light, ...r });
		const [start, end] = ends[i];
		const flip = start !== undefined ? start === 1 : end !== undefined ? end === 0 : r.side === "left" || r.side === "bottom";
		const anchor = start ?? end;
		const share = step && (start === undefined) !== (end === undefined) ? ((r.last - r.first + 1) * step) / LONG[r.side] : 1;
		if (share > 0.85) return done({ light, ...r, flip, from: 0, to: 1 });
		const reach = Math.round(share * 100) / 100;
		return done({ light, ...r, flip, from: anchor === 0 ? 0 : 1 - reach, to: anchor === 0 ? reach : 1 });
	});
}
