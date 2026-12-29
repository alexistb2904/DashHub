import { and, asc, eq, gt, inArray, lt, notExists, sql } from "drizzle-orm";
import type { Feedback } from "../announcements/discord-message";
import { LEGACY_REPLIES, receipt, receiptHash, MAX_REPLIES, MAX_TICKET_IMAGES } from "./feedback-content";
import { db, feedbackReplies, feedbackTickets } from "../db";

export const activeFeedback = () => gt(feedbackTickets.expiresAt, new Date());
export const openFeedback = sql<boolean>`${feedbackTickets.closesAt} > now()`;
export const pruneFeedback = () => db.delete(feedbackTickets).where(lt(feedbackTickets.expiresAt, new Date()));

export async function createFeedback(feedback: Feedback) {
	const token = receipt();
	const [ticket] = await db
		.insert(feedbackTickets)
		.values({
			receiptHash: receiptHash(token)!,
			message: feedback.text,
			info: [feedback.os, feedback.version, feedback.lang, ...feedback.details],
		})
		.returning({ id: feedbackTickets.id });
	return { id: ticket.id, token };
}

export async function feedbackInbox(hashes: string[], detail: boolean, conversation: boolean) {
	const summaries = await db
		.select({
			id: feedbackTickets.id,
			status: feedbackTickets.status,
			count: feedbackTickets.replyCount,
			open: openFeedback,
			closesAt: feedbackTickets.closesAt,
		})
		.from(feedbackTickets)
		.where(and(activeFeedback(), inArray(feedbackTickets.receiptHash, hashes)));
	const tickets = conversation ? summaries : summaries.map(({ id, status, count }) => ({ id, status, count: Math.min(count, LEGACY_REPLIES) }));
	if (!detail || !summaries.length) return { tickets };
	const replies = await getReplies(summaries[0].id);
	return { tickets, replies: conversation ? replies : replies.filter((reply) => !reply.mine).slice(-LEGACY_REPLIES) };
}

export function getReplies(id: number) {
	return db
		.select({
			id: feedbackReplies.id,
			mine: feedbackReplies.mine,
			text: feedbackReplies.message,
			links: feedbackReplies.links,
			images: feedbackReplies.images,
			createdAt: feedbackReplies.createdAt,
		})
		.from(feedbackReplies)
		.where(eq(feedbackReplies.ticketId, id))
		.orderBy(asc(feedbackReplies.id))
		.limit(MAX_REPLIES * 2);
}

const closing = (days: number) => sql`least(now() + make_interval(days => ${days}), ${feedbackTickets.expiresAt})`;

/** DashHub's answer. It also reopens a closed ticket, so the person always gets five days to write back. */
export async function addFeedbackReply(id: number, message: string, links: string[], images: string[], status: string) {
	return db.transaction(async (tx) => {
		const [ticket] = await tx
			.update(feedbackTickets)
			.set({
				replyCount: sql`${feedbackTickets.replyCount} + 1`,
				status,
				closesAt: closing(5),
			})
			.where(
				and(
					eq(feedbackTickets.id, id),
					activeFeedback(),
					lt(feedbackTickets.replyCount, MAX_REPLIES),
					images.length
						? sql`(select coalesce(sum(cardinality(${feedbackReplies.images})), 0) from ${feedbackReplies} where ${feedbackReplies.ticketId} = ${id}) + ${images.length} <= ${MAX_TICKET_IMAGES}`
						: undefined
				)
			)
			.returning({ id: feedbackTickets.id });
		if (!ticket) return false;
		await tx.insert(feedbackReplies).values({ ticketId: id, message, links, images });
		return true;
	});
}

/** Ends a ticket without an answer. False when it is gone, or when the person wrote after the message `seen`. */
export async function closeFeedback(id: number, seen: number) {
	const newer = db
		.select({ id: feedbackReplies.id })
		.from(feedbackReplies)
		.where(and(eq(feedbackReplies.ticketId, id), feedbackReplies.mine, gt(feedbackReplies.id, seen)));
	const closed = await db
		.update(feedbackTickets)
		.set({ status: "replied", closesAt: sql`now()` })
		.where(and(eq(feedbackTickets.id, id), activeFeedback(), notExists(newer)))
		.returning({ id: feedbackTickets.id });
	return closed.length > 0;
}

/** The person's message. Returns the ticket's number, or null when it is closed, gone or full. */
export async function answerFeedback(hash: string, message: string) {
	return db.transaction(async (tx) => {
		const [ticket] = await tx
			.select({ id: feedbackTickets.id })
			.from(feedbackTickets)
			.where(and(eq(feedbackTickets.receiptHash, hash), activeFeedback(), openFeedback))
			.for("update");
		if (!ticket || (await tx.$count(feedbackReplies, and(eq(feedbackReplies.ticketId, ticket.id), feedbackReplies.mine))) >= MAX_REPLIES) return null;
		await tx.insert(feedbackReplies).values({ ticketId: ticket.id, mine: true, message });
		await tx
			.update(feedbackTickets)
			.set({ status: "open", closesAt: closing(30) })
			.where(eq(feedbackTickets.id, ticket.id));
		return ticket.id;
	});
}
