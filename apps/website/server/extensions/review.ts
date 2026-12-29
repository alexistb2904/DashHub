import { and, asc, eq } from "drizzle-orm";
import { db, reviewMessages, users } from "../db";

export async function thread(extensionId: number, internal: boolean) {
	const rows = await db
		.select({
			id: reviewMessages.id,
			kind: reviewMessages.kind,
			body: reviewMessages.body,
			internal: reviewMessages.internal,
			createdAt: reviewMessages.createdAt,
			username: users.username,
			avatarUrl: users.avatarUrl,
			role: users.role,
		})
		.from(reviewMessages)
		.leftJoin(users, eq(users.id, reviewMessages.userId))
		.where(and(eq(reviewMessages.extensionId, extensionId), internal ? undefined : eq(reviewMessages.internal, false)))
		.orderBy(asc(reviewMessages.createdAt), asc(reviewMessages.id));
	return rows.map(({ role, ...m }) => ({ ...m, staff: role === "admin" || role === "moderator" }));
}

export async function say(extensionId: number, userId: number, kind: string, body = "", internal = false) {
	await db.insert(reviewMessages).values({ extensionId, userId, kind, body: body.slice(0, 4000), internal });
}
