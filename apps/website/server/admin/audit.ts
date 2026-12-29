import { and, desc, eq, or } from "drizzle-orm";
import { audit, db, users } from "../db";

export type Target = { type: "extension" | "user" | "comment" | "pack" | "share"; id: number | null; label: string };

export async function log(actorId: number | null, action: string, target: Target, detail?: string | null) {
	await db.insert(audit).values({ actorId, action, targetType: target.type, targetId: target.id, targetLabel: target.label, detail: detail?.slice(0, 2000) || null });
}

export async function activity(opts: { limit?: number; page?: number; type?: string; targetId?: number; actorId?: number; aboutUser?: number }) {
	const size = opts.limit ?? 50;
	const page = Math.max(1, opts.page ?? 1);
	const filters = [
		opts.type ? eq(audit.targetType, opts.type) : undefined,
		opts.targetId !== undefined ? eq(audit.targetId, opts.targetId) : undefined,
		opts.actorId !== undefined ? eq(audit.actorId, opts.actorId) : undefined,
		opts.aboutUser !== undefined ? or(eq(audit.actorId, opts.aboutUser), and(eq(audit.targetType, "user"), eq(audit.targetId, opts.aboutUser))) : undefined,
	];
	const where = and(...filters);
	const [rows, total] = await Promise.all([
		db
			.select({
				id: audit.id,
				action: audit.action,
				targetType: audit.targetType,
				targetId: audit.targetId,
				targetLabel: audit.targetLabel,
				detail: audit.detail,
				createdAt: audit.createdAt,
				actorId: audit.actorId,
				actor: users.username,
				avatarUrl: users.avatarUrl,
			})
			.from(audit)
			.leftJoin(users, eq(users.id, audit.actorId))
			.where(where)
			.orderBy(desc(audit.createdAt), desc(audit.id))
			.limit(size)
			.offset((page - 1) * size),
		db.$count(audit, where),
	]);
	return { rows, total, page, pages: Math.max(1, Math.ceil(total / size)) };
}
