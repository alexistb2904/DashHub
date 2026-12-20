const flushers: (() => Promise<void>)[] = [];

/** Adds up hits in memory and writes them in one call every few seconds, so a busy download costs no database write. */
export function tally(write: (counts: Map<number, number>) => Promise<unknown>, ms = 45_000) {
	let counts = new Map<number, number>();
	const flush = async () => {
		if (!counts.size) return;
		const batch = counts;
		counts = new Map();
		try {
			await write(batch);
		} catch (e) {
			console.error("Saving download counts failed:", (e as Error).message);
			for (const [id, n] of batch) counts.set(id, (counts.get(id) ?? 0) + n);
		}
	};
	setInterval(flush, ms).unref();
	if (!flushers.length) for (const signal of ["SIGTERM", "SIGINT"]) process.once(signal, () => void Promise.all(flushers.map((f) => f())));
	flushers.push(flush);
	return { add: (id: number) => void counts.set(id, (counts.get(id) ?? 0) + 1), flush };
}
