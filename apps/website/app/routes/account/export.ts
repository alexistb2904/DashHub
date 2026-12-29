import { and, desc, eq } from "drizzle-orm";
import { requireUser } from "../../../server/auth";
import { audit, comments, db, extensions, likes, packs, reviewMessages, shareComments, shareRatings, shares, uploads } from "../../../server/db";
import type { Route } from "./+types/export";

/** Everything stored about the signed-in person, as one JSON file (GDPR right of access). */
export async function loader({ request }: Route.LoaderArgs) {
	const user = await requireUser(request);
	const [exts, liked, said, review, pictures, shareSaid, rated, profiles, shared, decisions] = await Promise.all([
		db.select().from(extensions).where(eq(extensions.authorId, user.id)),
		db.select({ extension: extensions.slug, at: likes.createdAt }).from(likes).innerJoin(extensions, eq(extensions.id, likes.extensionId)).where(eq(likes.userId, user.id)),
		db
			.select({ extension: extensions.slug, body: comments.body, at: comments.createdAt })
			.from(comments)
			.innerJoin(extensions, eq(extensions.id, comments.extensionId))
			.where(eq(comments.userId, user.id)),
		db
			.select({ extension: extensions.slug, kind: reviewMessages.kind, body: reviewMessages.body, at: reviewMessages.createdAt })
			.from(reviewMessages)
			.innerJoin(extensions, eq(extensions.id, reviewMessages.extensionId))
			.where(eq(reviewMessages.userId, user.id)),
		db.select({ url: uploads.url, at: uploads.createdAt }).from(uploads).where(eq(uploads.userId, user.id)),
		db
			.select({ share: shares.slug, kind: shares.kind, body: shareComments.body, at: shareComments.createdAt })
			.from(shareComments)
			.innerJoin(shares, eq(shares.id, shareComments.shareId))
			.where(eq(shareComments.userId, user.id)),
		db
			.select({ share: shares.slug, kind: shares.kind, stars: shareRatings.stars, at: shareRatings.createdAt, updated_at: shareRatings.updatedAt })
			.from(shareRatings)
			.innerJoin(shares, eq(shares.id, shareRatings.shareId))
			.where(eq(shareRatings.userId, user.id)),
		db.select().from(packs).where(eq(packs.authorId, user.id)),
		db.select().from(shares).where(eq(shares.authorId, user.id)),
		db
			.select({ action: audit.action, detail: audit.detail, at: audit.createdAt })
			.from(audit)
			.where(and(eq(audit.targetType, "user"), eq(audit.targetId, user.id)))
			.orderBy(desc(audit.createdAt)),
	]);
	const body = JSON.stringify(
		{
			exported_at: new Date(),
			account: user,
			extensions: exts,
			profiles,
			themes_and_widgets: shared,
			likes: liked,
			comments: said,
			share_comments: shareSaid,
			ratings: rated,
			review_messages: review,
			uploads: pictures,
			account_decisions: decisions,
		},
		null,
		2
	);
	return new Response(body, {
		headers: {
			"content-type": "application/json; charset=utf-8",
			"content-disposition": `attachment; filename="dashhub-${user.username}.json"`,
			"cache-control": "no-store",
		},
	});
}
