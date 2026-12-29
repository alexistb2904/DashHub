import type { MakeFixture } from "../fixture";
const row = (T: number, i: number, feed: string, source: string, title: string) => ({
	id: `h${feed}${i}`,
	title,
	time: T - i * 2700,
	feed,
	source,
	link: i % 7 !== 6,
});
const make: MakeFixture = (T) => {
	const feeds = [
		["f1", "Hacker Gazette"],
		["f2", "Daily Cooking"],
		["f3", "Tech Weekly"],
	];
	const titles = [
		"New compiler halves build times",
		"Ten pasta recipes for busy weeknights",
		"Open source maintainers ask for funding",
		"Why the small web is back",
		"A tour of the new kernel release",
		"Bread baking with sourdough starters",
		"Tiny computers get a big upgrade",
		"The case for boring technology",
	];
	const items = titles.map((title, i) => {
		const [f, s] = feeds[i % 3];
		return row(T, i, f, s, title);
	});
	const by = (list: typeof items) => Object.fromEntries(feeds.map(([f]) => [f, list.filter((r) => r.feed === f)]));
	const long = Array.from({ length: 40 }, (_, i) => {
		const [f, s] = feeds[i % 3];
		return row(
			T,
			i,
			f,
			i % 3 ? s : `${s} with a very long source name Supercalifragilisticexpialidocious`,
			`Headline number ${i + 1} that is extremely long and goes on well past one line of the widget ${"and on ".repeat(8)}Supercalifragilisticexpialidocious`
		);
	});
	return {
		state: { rss: { items, by_feed: by(items), count: items.length, errors: 0 } },
		long: { rss: { items: long, by_feed: by(long), count: long.length, errors: 1 } },
		empty: { rss: { items: [], by_feed: {}, count: 0, errors: 2 } },
		routes: { "/p/rss/feeds": [{ value: "", label: "Every feed" }, ...feeds.map(([value, label]) => ({ value, label }))] },
		widgets: { "rss.list": { feed: "", source: true } },
	};
};
export default make;
