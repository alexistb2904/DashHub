const lower = (s: string) => s.normalize("NFC").toLowerCase();
const fold = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
type Word = { raw: string; bare: string };
const split = (s: string): Word[] =>
	lower(s)
		.split(/[^\p{L}\p{N}]+/u)
		.filter(Boolean)
		.map((raw) => ({ raw, bare: fold(raw) }));
// The same few thousand texts are read again at each key typed.
const known = new Map<string, Word[]>();
function words(s: string) {
	let found = known.get(s);
	if (!found) {
		if (known.size > 10000) known.clear();
		known.set(s, (found = split(s)));
	}
	return found;
}

// The same words come back in most texts.
const compared = new Map<string, number>();
function mistakes(a: string, word: string) {
	const key = `${a} ${word}`;
	let n = compared.get(key);
	if (n === undefined) {
		if (compared.size > 20000) compared.clear();
		compared.set(key, (n = edits(a, word)));
	}
	return n;
}

/** The fewest mistakes between a and a start of b about as long. */
function edits(a: string, word: string) {
	const b = word.slice(0, a.length + 2);
	let row = Array.from({ length: b.length + 1 }, (_, i) => i);
	let above: number[] = [];
	for (let i = 1; i <= a.length; i++) {
		const next = [i];
		for (let j = 1; j <= b.length; j++) {
			next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
			// Two letters typed in the wrong order are one mistake.
			if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) next[j] = Math.min(next[j], above[j - 2] + 1);
		}
		[above, row] = [row, next];
	}
	return Math.min(...row.slice(Math.max(0, a.length - 2)));
}

// 1 letter only finds that very word, 2 letters the start of a word, accents included ("dé" is not "de"), 3 and 4 letters the start of a word, typos from 5 letters.
function hit(token: Word, word: Word, typos: boolean) {
	const t = token.bare,
		w = word.bare;
	if (t.length <= 2) return token.raw === word.raw ? 3 : t.length === 2 && word.raw.startsWith(token.raw) ? 2 : 0;
	if (w === t) return 5;
	if (w.startsWith(t)) return 3;
	if (t.length < 5) return 0;
	if (w.includes(t)) return 2;
	const slack = typos ? (t.length >= 7 ? 2 : 1) : 0;
	return slack && w.length >= t.length - slack && mistakes(t, w) <= slack ? 1 : 0;
}

export function fuzzy(query: string, text: string, typos = true) {
	const pool = words(text);
	const joined = pool.slice(1).map((w, i) => ({ bare: pool[i].bare + w.bare, first: pool[i].bare.length }));
	const best = (token: Word) =>
		Math.max(0, ...pool.map((w) => hit(token, w, typos)), joined.some((j) => token.bare.length > j.first && token.bare.length >= 5 && j.bare.startsWith(token.bare)) ? 2 : 0);
	const tokens = words(query);
	// The best total from token i on, or 0 when a token is found nowhere. "open rgb" also counts as "openrgb".
	const seen: number[] = [];
	const from = (i: number): number => (seen[i] ??= total(i));
	const total = (i: number): number => {
		if (i === tokens.length) return 0;
		const next = tokens[i + 1];
		const rest = (score: number, at: number) => (!score ? 0 : at === tokens.length ? score : from(at) && score + from(at));
		const pair = next && tokens[i].bare.length + next.bare.length >= 5 ? best({ raw: tokens[i].raw + next.raw, bare: tokens[i].bare + next.bare }) : 0;
		return Math.max(rest(best(tokens[i]), i + 1), rest(pair, i + 2));
	};
	return from(0);
}

/** Items found for the query, best first. A typo match only shows when nothing matches as typed, so "ville" finds the city and not "veille". Turned-off items come after the others of the same relevance, and a word nothing has is dropped when it would leave no result ("changer la ville"). */
export function rank<T extends { text: string; name: string; off?: boolean }>(query: string, items: T[]): (T & { score: number })[] {
	const run = (q: string) => {
		const found = items.map((x) => ({ ...x, score: fuzzy(q, x.text) + (fuzzy(q, x.name) ? 1 : 0), typed: fuzzy(q, x.text, false) > 0 })).filter((x) => x.score > 0);
		const typed = found.some((x) => x.typed);
		return found
			.filter((x) => x.typed || !typed)
			.map((x) => ({ ...x, score: x.score - (x.off ? 0.5 : 0) }))
			.sort((a, b) => b.score - a.score);
	};
	const out = run(query);
	if (out.length) return out;
	const all = words(query).map((w) => w.raw);
	const kept = all.filter((w) => w.length >= 3 && items.some((x) => fuzzy(w, x.text)));
	return kept.length && kept.length < all.length ? run(kept.join(" ")) : out;
}
