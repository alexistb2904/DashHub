export type RingPlan = { cols: number; rows: number; dial: number; side: boolean; big: boolean; shown: number };

export const GAP = 12;
const MIN = 36;
const MAX = 220;
const BIG = 100;

function fit(width: number, height: number, count: number, card: boolean, ts: number) {
	const ratio = card ? 1 : 0.94;
	let best = { cols: 1, rows: 1, dial: 0, side: false, big: false };
	for (let cols = 1; cols <= count; cols++) {
		const rows = Math.ceil(count / cols);
		const cw = (width - GAP * (cols - 1)) / cols;
		const ch = (height - GAP * (rows - 1)) / rows;
		for (const side of [false, true]) {
			const size = (big: boolean) => {
				const room = side ? [card ? 76 : 60, card ? 96 : 84][+big] * ts : [card ? 30 : 36, card ? 34 : 52][+big] * ts;
				return Math.min(MAX, side ? Math.min(cw - room - 10, ch / ratio) : Math.min(cw, (ch - room) / ratio));
			};
			const big = size(true) >= BIG;
			const dial = big ? size(true) : size(false);
			if (dial * (side ? 0.92 : 1) > best.dial * (best.side ? 0.92 : 1)) best = { cols, rows, dial, side, big };
		}
	}
	return best;
}

export function ringPlan(width: number, height: number, count: number, card: boolean, ts = 1): RingPlan {
	for (let shown = count; shown > 1; shown--) {
		const best = fit(width, height, shown, card, ts);
		if (best.dial >= MIN) return { ...best, shown };
	}
	const one = fit(width, height, 1, card, ts);
	return { ...one, dial: Math.max(16, one.dial), shown: 1 };
}
