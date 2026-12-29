export type Grouped<P> = { id: string; head: P; members: P[] };

/** Extensions that share a category show as one entry, named after the one whose id is the category and listing it first.
 * A category whose namesake is not in the list is not merged: each of its extensions keeps its own entry. */
export function groupByCategory<P extends { id: string; category?: string }>(list: P[]): Grouped<P>[] {
	const heads = new Set(list.filter((p) => (p.category ?? p.id) === p.id).map((p) => p.id));
	const groups = new Map<string, Grouped<P>>();
	for (const p of list) {
		const id = p.category && heads.has(p.category) ? p.category : p.id;
		const group = groups.get(id);
		if (!group) groups.set(id, { id, head: p, members: [p] });
		else if (p.id === id) Object.assign(group, { head: p, members: [p, ...group.members] });
		else group.members.push(p);
	}
	return [...groups.values()];
}

/** The items of an entry by subcategory: those that concern all of it first, then each subcategory by name, the turned-off ones last.
 * In a search the items come best first, and so do the subcategories. */
export function bySection<T extends { section?: string; sectionOff?: boolean }>(items: T[], lang?: string, ranked = false): { name: string; off: boolean; items: T[] }[] {
	const parts = new Map<string, { name: string; off: boolean; items: T[] }>();
	for (const item of items) {
		const name = item.section ?? "";
		const part = parts.get(name);
		if (part) part.items.push(item);
		else parts.set(name, { name, off: !!item.sectionOff, items: [item] });
	}
	const out = [...parts.values()];
	return ranked ? out : out.sort((a, b) => Number(!!a.name) - Number(!!b.name) || Number(a.off) - Number(b.off) || a.name.localeCompare(b.name, lang));
}

/** By name, with the entries that lead first, and the turned-off ones last among each. */
export const alphabetical = <T extends { name: string; off?: boolean }>(list: T[], lang?: string, leads: (x: T) => boolean = () => false) =>
	[...list].sort((a, b) => Number(leads(b)) - Number(leads(a)) || Number(!!a.off) - Number(!!b.off) || a.name.localeCompare(b.name, lang));
