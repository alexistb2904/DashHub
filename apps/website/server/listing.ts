import { t } from "../app/i18n.ts";
import { imageAllowed, rawImage } from "./markdown.ts";
import { localSvg } from "./pictures/imgur.ts";

/** What the forms of an extension, a profile and a theme or widget all ask, checked by the same rules. `s` reads one field of the form, trimmed, and `tooMany` is the error past `maxImages`.
 * `errors` only has a key for what is wrong. */
export function readListing(s: (name: string) => string, maxImages: number, tooMany: string) {
	const errors: Partial<Record<"title" | "summary" | "tags" | "images", string>> = {};
	const title = s("title");
	const summary = s("summary").replace(/\s+/g, " ");
	const tags = [
		...new Set(
			s("tags")
				.toLowerCase()
				.split(",")
				.map((t) => t.trim())
				.filter(Boolean)
		),
	];
	const images = [...new Set(s("images").split(/\s+/).filter(Boolean).map(rawImage))];

	if (title.length < 2 || title.length > 60) errors.title = t("store.a_title_is_2_to_60");
	if (summary.length < 10 || summary.length > 200) errors.summary = t("store.write_one_sentence_of_10_to");
	if (tags.length > 8 || tags.some((t) => t.length > 24)) errors.tags = t("store.up_to_8_tags_of_24");
	if (images.length > maxImages) errors.images = tooMany;
	else if (images.some((i) => !imageAllowed(i) && !localSvg(i))) errors.images = t("store.each_picture_must_be_an_https");
	return { title, summary, tags, images, errors };
}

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
