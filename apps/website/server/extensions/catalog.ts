import type { Dependency } from "../../app/dependencies";
import { cached } from "../cache.ts";
import { and, desc, eq, inArray, sql, type SQL } from "drizzle-orm";
import { correct } from "../../app/search.ts";
import { comments, db, extensions, likes, releases, users } from "../db/index.ts";
import { SYNONYM_WORDS, searchWords, tsquery } from "./search-terms.ts";

export { CATEGORIES, SORTS, categoryName, type Sort } from "../../app/categories.ts";
import type { Sort } from "../../app/categories";

const likeCount = sql<number>`(select count(*)::int from likes l where l.extension_id = "extensions"."id")`;
const latestTag = sql<string | null>`(select r.version from releases r where r.extension_id = "extensions"."id" order by r.published_at desc limit 1)`;

export const card = {
	id: extensions.id,
	slug: extensions.slug,
	title: extensions.title,
	summary: extensions.summary,
	category: extensions.category,
	tags: extensions.tags,
	images: extensions.images,
	logo: extensions.logo,
	youtubeId: extensions.youtubeId,
	builtin: extensions.builtin,
	downloads: extensions.downloads,
	publishedAt: extensions.publishedAt,
	releasedAt: extensions.releasedAt,
	likes: likeCount,
	version: latestTag,
	author: users.username,
	authorAvatar: users.avatarUrl,
};
export type Card = Awaited<ReturnType<typeof listCards>>["items"][number];

const ORDER: Record<Exclude<Sort, "relevance">, SQL[]> = {
	downloads: [desc(extensions.downloads), desc(likeCount)],
	likes: [desc(likeCount), desc(extensions.downloads)],
	updated: [sql`coalesce(${extensions.releasedAt}, ${extensions.publishedAt}) desc nulls last`],
	new: [sql`${extensions.publishedAt} desc nulls last`],
};

type Filters = { category?: string; source?: "builtin" | "community"; author?: number; sort?: Sort; page?: number; size?: number };
type CardQuery = Filters & { q?: string; typos?: boolean };

/** One page of cards. A search that finds nothing is tried again with its typos fixed, unless `typos` is false, then with any of its words. `corrected` is the search that was used instead. */
export function listCards({ q = "", category, source, author, sort, page = 1, size = 24, typos = true }: CardQuery) {
	const words = q.trim() ? searchWords(q) : null;
	const by = words ? (sort ?? "relevance") : !sort || sort === "relevance" ? "downloads" : sort;
	const filters = { category: category || undefined, source: source || undefined, author, sort: by, page: Math.max(1, page), size };
	return cached(`cards:${JSON.stringify([words, words && typos, filters])}`, 30_000, () => (words ? searchCards(words, typos, filters) : queryCards(filters)));
}

async function searchCards(words: string[], typos: boolean, filters: Filters): ReturnType<typeof queryCards> {
	const none = { items: [], total: 0, page: 1, pages: 1, corrected: null };
	if (!words.length) return none;
	const exact = await queryCards(filters, words);
	if (exact.total) return exact;
	const fixed = typos ? searchWords(correct(words.join(" "), await knownWords())) : words;
	const corrected = fixed.join(" ") === words.join(" ") ? null : fixed.join(" ");
	if (corrected) {
		const found = await queryCards(filters, fixed);
		if (found.total) return { ...found, corrected };
	}
	const some = fixed.length > 1 ? await queryCards(filters, fixed, true) : none;
	return some.total ? { ...some, corrected } : none;
}

// shortcut: every known word is compared in memory, only after a search with no result. Past 10,000 different words, use a pg_trgm index.
const knownWords = () =>
	cached("extension-words", 600_000, async () => {
		const rows = await db.select({ title: extensions.title, slug: extensions.slug, tags: extensions.tags }).from(extensions).where(eq(extensions.status, "published"));
		return new Set([...SYNONYM_WORDS, ...rows.flatMap((e) => searchWords([e.title, e.slug, ...e.tags].join(" ")))]);
	});

function matching(words: string[], any: boolean) {
	const document = sql`"extensions"."search"`;
	const query = sql`to_tsquery('english', ${tsquery(words, any)})`;
	const rank = (q: SQL) => sql`ts_rank('{0.05, 0.2, 0.6, 1}', ${document}, ${q})`;
	return {
		where: sql`${document} @@ ${query}`,
		// What was typed counts more than its synonyms, and a whole name more than anything.
		order: sql`${rank(query)} + ${rank(sql`to_tsquery('english', ${words.join(" | ")})`)} + (translate(${extensions.slug}, '-_', '') = ${words.join("")})::int desc`,
	};
}

async function queryCards({ category, source, author, sort = "downloads", page = 1, size = 24 }: Filters, words?: string[], any = false) {
	const search = words && matching(words, any);
	const where = and(
		eq(extensions.status, "published"),
		search?.where,
		category ? eq(extensions.category, category) : undefined,
		source ? eq(extensions.builtin, source === "builtin") : undefined,
		author ? eq(extensions.authorId, author) : undefined
	);
	const order = sort === "relevance" ? [search!.order, desc(extensions.downloads)] : ORDER[sort];
	const [items, [{ total }]] = await Promise.all([
		db
			.select(card)
			.from(extensions)
			.leftJoin(users, eq(users.id, extensions.authorId))
			.where(where)
			.orderBy(...order, extensions.title)
			.limit(size)
			.offset((page - 1) * size),
		db
			.select({ total: sql<number>`count(*)::int` })
			.from(extensions)
			.where(where),
	]);
	return { items, total, page, pages: Math.max(1, Math.ceil(total / size)), corrected: null as string | null };
}

export async function getExtension(slug: string) {
	const [row] = await db
		.select({ ext: extensions, likes: likeCount, author: { username: users.username, avatarUrl: users.avatarUrl, profileUrl: users.profileUrl, verified: users.verified } })
		.from(extensions)
		.leftJoin(users, eq(users.id, extensions.authorId))
		.where(eq(extensions.slug, slug))
		.limit(1);
	return row ?? null;
}

export const publishedTitles = async (slugs: string[]) =>
	slugs.length
		? db
				.select({ slug: extensions.slug, title: extensions.title, builtin: extensions.builtin })
				.from(extensions)
				.where(and(inArray(extensions.slug, slugs), eq(extensions.status, "published")))
		: [];

export const listReleases = (extensionId: number) => db.select().from(releases).where(eq(releases.extensionId, extensionId)).orderBy(desc(releases.publishedAt));

export const listComments = (extensionId: number) =>
	db
		.select({
			id: comments.id,
			body: comments.body,
			createdAt: comments.createdAt,
			userId: comments.userId,
			username: users.username,
			avatarUrl: users.avatarUrl,
			role: users.role,
		})
		.from(comments)
		.innerJoin(users, eq(users.id, comments.userId))
		.where(eq(comments.extensionId, extensionId))
		.orderBy(desc(comments.createdAt))
		.limit(200);

export async function hasLiked(userId: number, extensionId: number) {
	const row = await db.query.likes.findFirst({ where: and(eq(likes.userId, userId), eq(likes.extensionId, extensionId)) });
	return !!row;
}

export const visible = (ext: { status: string; authorId: number | null }, user: { id: number; role: string } | null) =>
	ext.status === "published" || (!!user && (user.id === ext.authorId || user.role !== "user"));

/** The dependencies of a listing, with the title of each extension, or null when it isn't on the marketplace. */
export async function needsOf(dependencies: Dependency[]) {
	const found = await publishedTitles(dependencies.flatMap((x) => (x.kind === "extension" ? [x.slug] : [])));
	return dependencies.map((x) => (x.kind === "extension" ? { ...x, title: found.find((f) => f.slug === x.slug)?.title ?? null } : x));
}
