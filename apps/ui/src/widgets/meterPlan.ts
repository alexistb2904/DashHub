export type MeterPlan = { cols: number; rows: number; kind: "stack" | "row"; shown: number };

export const GAP = 14;
const STACK = { w: 72, h: 76, ratio: 1.2 };
const ROW = { w: 150, h: 40, weight: 0.8 };
const LEAST = 0.5;

function fit(width: number, height: number, count: number, ts: number) {
	let best = { cols: 1, rows: count, kind: "row" as MeterPlan["kind"], score: 0 };
	for (let cols = 1; cols <= count; cols++) {
		const rows = Math.ceil(count / cols);
		const cw = (width - GAP * (cols - 1)) / cols;
		const ch = (height - GAP * (rows - 1)) / rows;
		if (cw <= 0 || ch <= 0) continue;
		const shape = cw / ch / STACK.ratio;
		const stack = Math.min(cw / (STACK.w * ts), ch / (STACK.h * ts), 1) * (0.4 + 0.1 * Math.min(shape, 1 / shape) + 0.5 * (count / (cols * rows)));
		const row = Math.min(cw / (ROW.w * ts), ch / (ROW.h * ts), 1) * ROW.weight;
		if (stack > best.score) best = { cols, rows, kind: "stack", score: stack };
		if (row > best.score) best = { cols, rows, kind: "row", score: row };
	}
	return best;
}

export function meterPlan(width: number, height: number, count: number, ts = 1): MeterPlan {
	for (let shown = count; shown > 1; shown--) {
		const { score, ...best } = fit(width, height, shown, ts);
		if (score >= LEAST) return { ...best, shown };
	}
	const { score, ...one } = fit(width, height, 1, ts);
	return { ...one, shown: 1 };
}
