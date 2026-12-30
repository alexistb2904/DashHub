import type { Dependency } from "../../app/dependencies";
import { cached } from "../cache";
import { and, desc, eq, ilike, inArray, or, sql, type SQL } from "drizzle-orm";
import { comments, containing, db, extensions, likes, releases, users } from "../db";

export { CATEGORIES, SORTS, categoryName, type Sort } from "../../app/categories";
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

const ORDER: Record<Sort, SQL[]> = {
	downloads: [desc(extensions.downloads), desc(likeCount)],
	likes: [desc(likeCount), desc(extensions.downloads)],
	updated: [sql`coalesce(${extensions.releasedAt}, ${extensions.publishedAt}) desc nulls last`],
	new: [sql`${extensions.publishedAt} desc nulls last`],
};

type CardQuery = { q?: string; category?: string; source?: "builtin" | "community"; sort?: Sort; page?: number; size?: number; author?: number };

export const listCards = (opts: CardQuery) => cached(`cards:${JSON.stringify(opts)}`, 30_000, () => queryCards(opts));

async function queryCards(opts: CardQuery) {
	const size = opts.size ?? 24;
	const page = Math.max(1, opts.page ?? 1);
	const filters = [eq(extensions.status, "published")];
	if (opts.q) {
		const like = containing(opts.q);
		filters.push(
			or(ilike(extensions.title, like), ilike(extensions.summary, like), ilike(extensions.slug, like), sql`array_to_string(${extensions.tags}, ' ') ilike ${like}`)!
		);
	}
	if (opts.category) filters.push(eq(extensions.category, opts.category));
	if (opts.source) filters.push(eq(extensions.builtin, opts.source === "builtin"));
	if (opts.author) filters.push(eq(extensions.authorId, opts.author));
	const where = and(...filters);
	const [items, [{ total }]] = await Promise.all([
		db
			.select(card)
			.from(extensions)
			.leftJoin(users, eq(users.id, extensions.authorId))
			.where(where)
			.orderBy(...ORDER[opts.sort ?? "downloads"], extensions.title)
			.limit(size)
			.offset((page - 1) * size),
		db
			.select({ total: sql<number>`count(*)::int` })
			.from(extensions)
			.where(where),
	]);
	return { items, total, page, pages: Math.max(1, Math.ceil(total / size)) };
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
