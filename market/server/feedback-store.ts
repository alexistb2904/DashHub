import { and, asc, eq, gt, inArray, lt, sql } from "drizzle-orm";
import type { Feedback } from "./discord-message";
import { receipt, receiptHash, MAX_REPLIES } from "./feedback-content";
import { db, feedbackReplies, feedbackTickets } from "./db";

export const activeFeedback = () => gt(feedbackTickets.expiresAt, new Date());
export const pruneFeedback = () => db.delete(feedbackTickets).where(lt(feedbackTickets.expiresAt, new Date()));

export async function createFeedback(feedback: Feedback) {
	const token = receipt();
	const [ticket] = await db.insert(feedbackTickets).values({
		receiptHash: receiptHash(token)!, message: feedback.text,
		info: [feedback.os, feedback.version, feedback.lang, ...feedback.details],
	}).returning({ id: feedbackTickets.id });
	return { id: ticket.id, token };
}

export async function feedbackInbox(hashes: string[], detail: boolean) {
	const summaries = await db.select({
		id: feedbackTickets.id, status: feedbackTickets.status, count: feedbackTickets.replyCount,
	}).from(feedbackTickets).where(and(activeFeedback(), inArray(feedbackTickets.receiptHash, hashes)));
	if (!detail || !summaries.length) return { tickets: summaries };
	const ticket = summaries[0];
	return { tickets: summaries, replies: await getReplies(ticket.id) };
}

export function getReplies(id: number) {
	return db.select({ id: feedbackReplies.id, text: feedbackReplies.message, links: feedbackReplies.links,
		images: feedbackReplies.images, createdAt: feedbackReplies.createdAt })
		.from(feedbackReplies).where(eq(feedbackReplies.ticketId, id)).orderBy(asc(feedbackReplies.id)).limit(MAX_REPLIES);
}

export async function addFeedbackReply(id: number, message: string, links: string[], images: string[], status: string) {
	return db.transaction(async (tx) => {
		const [ticket] = await tx.update(feedbackTickets).set({
			replyCount: sql`${feedbackTickets.replyCount} + 1`, status,
		}).where(and(eq(feedbackTickets.id, id), activeFeedback(), lt(feedbackTickets.replyCount, MAX_REPLIES))).returning({ id: feedbackTickets.id });
		if (!ticket) return false;
		await tx.insert(feedbackReplies).values({ ticketId: id, message, links, images });
		return true;
	});
}
