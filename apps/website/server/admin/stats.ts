import { and, count, desc, eq, gte, isNotNull, lt, sql, sum } from "drizzle-orm";
import { comments, db, downloadsDaily, extensions, likes, shares, users } from "../db";

const DAY = 86_400_000;
const iso = (d: Date) => d.toISOString().slice(0, 10);

/** Every day of the window, oldest first, so a quiet day is a zero and not a gap. */
export function days(range: number) {
	const today = new Date();
	return Array.from({ length: range }, (_, i) => iso(new Date(today.getTime() - (range - 1 - i) * DAY)));
}

const fill = (range: number, rows: { day: string; value: number }[]) => {
	const map = new Map(rows.map((r) => [r.day, Number(r.value)]));
	return days(range).map((day) => ({ day, value: map.get(day) ?? 0 }));
};

export async function downloadsSeries(range: number, extensionId?: number) {
	const from = days(range)[0];
	const rows = await db
		.select({ day: downloadsDaily.day, value: sum(downloadsDaily.count).mapWith(Number) })
		.from(downloadsDaily)
		.where(and(gte(downloadsDaily.day, from), extensionId ? eq(downloadsDaily.extensionId, extensionId) : undefined))
		.groupBy(downloadsDaily.day);
	return fill(
		range,
		rows.map((r) => ({ day: r.day, value: r.value ?? 0 }))
	);
}

async function signupSeries(range: number) {
	const from = new Date(`${days(range)[0]}T00:00:00Z`);
	const day = sql<string>`to_char(${users.createdAt} at time zone 'UTC', 'YYYY-MM-DD')`;
	const rows = await db.select({ day, value: count() }).from(users).where(gte(users.createdAt, from)).groupBy(day);
	return fill(range, rows);
}

export async function marketStats(range: number) {
	const start = new Date(`${days(range)[0]}T00:00:00Z`);
	const before = new Date(start.getTime() - range * DAY);
	const since = (col: typeof users.createdAt, from: Date, to?: Date) => and(gte(col, from), to ? lt(col, to) : undefined);
	const downloadsIn = (from: string, to?: string) =>
		db
			.select({ n: sum(downloadsDaily.count).mapWith(Number) })
			.from(downloadsDaily)
			.where(and(gte(downloadsDaily.day, from), to ? lt(downloadsDaily.day, to) : undefined))
			.then((r) => r[0]?.n ?? 0);

	const [statuses, [userTotals], newUsers, prevUsers, dlNow, dlBefore, [allTime], [likeCount], newLikes, [commentCount], newComments, downloads, signups, top, attention] =
		await Promise.all([
			db.select({ status: extensions.status, n: count() }).from(extensions).where(eq(extensions.builtin, false)).groupBy(extensions.status),
			db
				.select({
					n: count(),
					banned: sql<number>`count(*) filter (where ${users.banned})`.mapWith(Number),
					staff: sql<number>`count(*) filter (where ${users.role} <> 'user')`.mapWith(Number),
				})
				.from(users),
			db.$count(users, since(users.createdAt, start)),
			db.$count(users, since(users.createdAt, before, start)),
			downloadsIn(iso(start)),
			downloadsIn(iso(before), iso(start)),
			db.select({ n: sum(extensions.downloads).mapWith(Number) }).from(extensions),
			db.select({ n: count() }).from(likes),
			db.$count(likes, gte(likes.createdAt, start)),
			db.select({ n: count() }).from(comments),
			db.$count(comments, gte(comments.createdAt, start)),
			downloadsSeries(range),
			signupSeries(range),
			db
				.select({ slug: extensions.slug, title: extensions.title, logo: extensions.logo, n: sum(downloadsDaily.count).mapWith(Number) })
				.from(downloadsDaily)
				.innerJoin(extensions, eq(extensions.id, downloadsDaily.extensionId))
				.where(gte(downloadsDaily.day, iso(start)))
				.groupBy(extensions.id)
				.orderBy(desc(sum(downloadsDaily.count)))
				.limit(6),
			attentionStats(),
		]);
	const byStatus = Object.fromEntries(statuses.map((s) => [s.status, s.n])) as Partial<Record<string, number>>;
	return {
		extensions: byStatus,
		users: { total: userTotals.n, banned: userTotals.banned, staff: userTotals.staff, fresh: newUsers, before: prevUsers },
		downloads: { now: dlNow, before: dlBefore, allTime: allTime?.n ?? 0 },
		likes: { total: likeCount.n, fresh: newLikes },
		comments: { total: commentCount.n, fresh: newComments },
		series: { downloads, signups },
		top,
		attention,
	};
}

export async function attentionStats() {
	const [[waiting], [widgets]] = await Promise.all([
		db
			.select({ n: count(), oldest: sql<string | null>`min(${extensions.createdAt})` })
			.from(extensions)
			.where(eq(extensions.status, "pending")),
		db
			.select({ n: count(), oldest: sql<string | null>`min(${shares.updatedAt})` })
			.from(shares)
			.where(eq(shares.review, "waiting")),
	]);
	const oldest = [waiting.oldest, widgets.oldest].flatMap((d) => (d ? [+new Date(d)] : []));
	const [changes, failing, blocked, locked] = await Promise.all([
		db.$count(extensions, eq(extensions.status, "changes")),
		db.$count(extensions, and(eq(extensions.builtin, false), eq(extensions.status, "published"), isNotNull(extensions.syncError))),
		db.$count(extensions, eq(extensions.blocked, true)),
		db.$count(extensions, eq(extensions.locked, true)),
	]);
	return { waiting: waiting.n + widgets.n, oldest: oldest.length ? new Date(Math.min(...oldest)) : null, changes, failing, blocked, locked };
}
