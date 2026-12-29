import { and, eq, gt, sql } from "drizzle-orm";
import { log } from "./admin/audit";
import { canModerate } from "./auth";
import { type User, type comments, db, type shareComments, users } from "./db";
import { t } from "../app/i18n";

type Comments = typeof comments | typeof shareComments;

/** Why this comment can't be posted, or null. One account writes five in ten minutes under the extensions, and as many under the themes and widgets. */
export async function commentProblem(table: Comments, userId: number, body: string) {
	if (body.length < 2 || body.length > 2000) return { error: t("store.a_comment_is_2_to_2"), status: 400 };
	const [{ recent }] = await db
		.select({ recent: sql<number>`count(*)::int` })
		.from(table)
		.where(and(eq(table.userId, userId), gt(table.createdAt, new Date(Date.now() - 10 * 60_000))));
	return recent >= 5 ? { error: t("store.thats_a_lot_of_comments_in"), status: 429 } : null;
}

/** The comment with this id, if this person may delete it: their own, or anyone's for a moderator. */
export const deletable = (table: Comments, id: number, user: User) => (canModerate(user) ? eq(table.id, id) : and(eq(table.id, id), eq(table.userId, user.id)));

/** Notes in the activity log that a moderator deleted a comment of someone else. */
export async function logDeleted(user: User, slug: string, gone: { userId: number; body: string }) {
	const by = await db.query.users.findFirst({ where: eq(users.id, gone.userId), columns: { username: true } });
	await log(user.id, "delete-comment", { type: "user", id: gone.userId, label: by?.username ?? "someone" }, `On ${slug}: ${gone.body.slice(0, 300)}`);
}
