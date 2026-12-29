import { and, desc, eq, ilike, or, sql } from "drizzle-orm";
import { canModerate, getUser } from "../accounts/auth";
import { PRIVATE, json } from "../api";
import { cached, forget, limited } from "../cache";
import { db, shareComments, shareRatings, shares, users } from "../db";
import { shareDownloads } from "../downloads/downloads";
import { env } from "../env";
import { KINDS, type Kind, type Sort } from "./shares";

const TTL = 60_000;

export const SHARE_PAGE = 48;

/** Without a page, the first 120. With one, a row more than the page holds when another page follows. */
export const listShares = (kind: Kind, q: string, sort: Sort, page = 0) =>
	cached(`share:list:${kind}:${sort}:${page}:${q.toLowerCase()}`, TTL, () => {
		const like = `%${q.replace(/[%_\\]/g, "\\$&")}%`;
		return db
			.select({
				id: shares.id,
				slug: shares.slug,
				kind: shares.kind,
				title: shares.title,
				summary: shares.summary,
				tags: shares.tags,
				image: sql<string | null>`${shares.images}[1]`,
				downloads: shares.downloads,
				createdAt: shares.createdAt,
				revision: shares.revision,
				updatedAt: shares.updatedAt,
				flags: shares.flags,
				preview: shares.preview,
				author: users.username,
				rating: sql<number | null>`(select round(avg(r.stars), 1)::float8 from share_ratings r where r.share_id = ${shares.id})`,
				ratings: sql<number>`(select count(*)::int from share_ratings r where r.share_id = ${shares.id})`,
			})
			.from(shares)
			.innerJoin(users, eq(users.id, shares.authorId))
			.where(
				and(
					eq(shares.kind, kind),
					eq(shares.blocked, false),
					eq(shares.approved, true),
					q ? or(ilike(shares.title, like), ilike(shares.summary, like), ilike(users.username, like), sql`${q.toLowerCase()} = any(${shares.tags})`) : undefined
				)
			)
			.orderBy(sort === "new" ? desc(shares.createdAt) : desc(shares.downloads), desc(shares.id))
			.limit(page ? SHARE_PAGE + 1 : 120)
			.offset(page ? (page - 1) * SHARE_PAGE : 0);
	});

export const getShare = (slug: string) =>
	cached(`share:one:${slug}`, TTL, async () => {
		const [row] = await db
			.select({ share: shares, author: { username: users.username, avatarUrl: users.avatarUrl, verified: users.verified } })
			.from(shares)
			.innerJoin(users, eq(users.id, shares.authorId))
			.where(eq(shares.slug, slug));
		return row ?? null;
	});

export const listShareComments = (shareId: number) =>
	db
		.select({
			id: shareComments.id,
			body: shareComments.body,
			createdAt: shareComments.createdAt,
			userId: shareComments.userId,
			username: users.username,
			avatarUrl: users.avatarUrl,
			role: users.role,
		})
		.from(shareComments)
		.innerJoin(users, eq(users.id, shareComments.userId))
		.where(eq(shareComments.shareId, shareId))
		.orderBy(desc(shareComments.createdAt))
		.limit(200);

export async function shareRating(shareId: number) {
	const [row] = await db
		.select({ rating: sql<number | null>`round(avg(${shareRatings.stars}), 1)::float8`, ratings: sql<number>`count(*)::int` })
		.from(shareRatings)
		.where(eq(shareRatings.shareId, shareId));
	return row;
}

export const forgetShares = () => forget("share:");

export async function freeShareSlug(title: string, kind: Kind) {
	const base =
		title
			.toLowerCase()
			.normalize("NFKD")
			.replace(/[^a-z0-9]+/g, "-")
			.replace(/^-|-$/g, "")
			.slice(0, 48) || kind;
	for (let i = 1; ; i++) {
		const slug = i === 1 ? base : `${base}-${i}`;
		if (!(await db.query.shares.findFirst({ where: eq(shares.slug, slug), columns: { id: true } }))) return slug;
	}
}

type Row = Awaited<ReturnType<typeof listShares>>[number];

export const apiItem = (r: Row) => ({
	slug: r.slug,
	kind: r.kind,
	title: r.title,
	summary: r.summary,
	tags: r.tags,
	author: r.author,
	image: r.image,
	downloads: r.downloads,
	rating: r.rating,
	ratings: r.ratings,
	createdAt: r.createdAt.toISOString(),
	revision: r.revision,
	updatedAt: r.updatedAt.toISOString(),
	flags: r.flags,
	preview: r.preview,
	url: `${env.publicUrl}${KINDS[r.kind].path}/${r.slug}`,
});

/** The share as one person may see it: a blocked or waiting one only shows to its author and the moderators. */
export async function readableShare(request: Request, slug: string) {
	const row = await getShare(slug);
	if (!row) return null;
	if (!row.share.blocked && row.share.approved) return { ...row, open: true };
	const user = await getUser(request);
	return user && (user.id === row.share.authorId || canModerate(user)) ? { ...row, open: false } : null;
}

export const DATA_CACHE = "public, max-age=300, stale-while-revalidate=86400";

/** One share for the API: the item and its code, or the bare code for a download. Answers 304 while the code is unchanged, and counts a download once an hour per address. */
export async function shareResponse(request: Request, slug: string, download: boolean) {
	const row = await readableShare(request, slug);
	if (!row) return null;
	const { share, author } = row;
	const tag = `"${share.id}-${share.updatedAt.getTime()}"`;
	const headers: Record<string, string> = { "cache-control": row.open ? DATA_CACHE : PRIVATE, etag: tag };
	if (row.open && request.headers.get("if-none-match") === tag) return new Response(null, { status: 304, headers });
	if (!download) {
		const item = apiItem({ ...share, ...(await shareRating(share.id)), image: share.images[0] ?? null, author: author.username });
		return json({ ...item, data: share.data }, { headers });
	}
	if (row.open && !limited(request, `share:${share.id}`, 1, 60 * 60_000)) shareDownloads.add(share.id);
	return json(share.data, { headers: { ...headers, "content-disposition": `attachment; filename="${share.slug}.json"` } });
}
