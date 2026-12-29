/** An address made from a title, numbered when `taken` finds it in use. `fallback` stands in for a title with no letter or digit an address can hold. */
export async function freeSlug(title: string, fallback: string, taken: (slug: string) => Promise<boolean>) {
	const base =
		title
			.toLowerCase()
			.normalize("NFKD")
			.replace(/[^a-z0-9]+/g, "-")
			.replace(/^-|-$/g, "")
			.slice(0, 48) || fallback;
	for (let i = 1; ; i++) {
		const slug = i === 1 ? base : `${base}-${i}`;
		if (!(await taken(slug))) return slug;
	}
}
