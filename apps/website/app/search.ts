export type Entry = { to: string; title: string; text: string; body: string };

export const fold = (text: string) =>
	text
		.toLowerCase()
		.normalize("NFD")
		.replace(/[\u0300-\u036f]/g, "");

export const wordsOf = (text: string) =>
	fold(text)
		.split(/[^\p{L}\p{N}.]+/u)
		.filter(Boolean);

/** The entries that hold every word, those with the words in their title first. When none does, the ones that hold at least half of them. */
export function match<T extends Entry>(q: string, entries: T[]): T[] {
	const words = [
		...new Set(
			fold(q)
				.split(/[^\p{L}\p{N}.]+/u)
				.filter(Boolean)
		),
	];
	if (!words.length) return [];
	const has = (text: string) => words.filter((w) => text.includes(w)).length;
	const rated = entries
		.map((entry) => {
			const title = fold(entry.title);
			const text = fold(entry.text);
			return { entry, held: has(`${title} ${text} ${fold(entry.body)}`), rank: has(title) * 4 + has(text) };
		})
		.sort((a, b) => b.held - a.held || b.rank - a.rank);
	const enough = rated[0]?.held === words.length ? words.length : Math.max(1, Math.ceil(words.length / 2));
	return rated.filter((r) => r.held >= enough).map((r) => r.entry);
}

/** The first heading of a page that holds every word, when its title does not. */
export function headingFor(q: string, title: string, headings: { id: string; text: string }[]) {
	const holds = (text: string) => wordsOf(q).every((w) => fold(text).includes(w));
	return holds(title) ? undefined : headings.find((h) => holds(h.text));
}

/* How many letters to add, drop, change or swap to go from one word to the other. */
function distance(a: string, b: string) {
	const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array<number>(b.length).fill(0)]);
	for (let j = 1; j <= b.length; j++) d[0][j] = j;
	for (let i = 1; i <= a.length; i++)
		for (let j = 1; j <= b.length; j++) {
			d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + Number(a[i - 1] !== b[j - 1]));
			if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
		}
	return d[a.length][b.length];
}

/** The search with its mistyped words replaced by the closest known ones. A short word has too many neighbours to guess. */
export function correct(q: string, known: Set<string>) {
	return wordsOf(q)
		.map((word) => {
			if (word.length < 4 || known.has(word)) return word;
			let [best, least] = [word, word.length < 7 ? 2 : 3];
			for (const other of known) {
				if (other.length < 4 || Math.abs(other.length - word.length) >= least) continue;
				// Each letter the other word lacks is at least one change. This spares most of the slow comparisons.
				let missing = 0;
				for (const letter of word) if (!other.includes(letter)) missing++;
				if (missing >= least) continue;
				const far = distance(word, other);
				if (far < least) [best, least] = [other, far];
			}
			return best;
		})
		.join(" ");
}
