import { limited } from "../../../server/cache";
import { FEEDBACK_ROLE, feedbackReplyMessage, MAX_FEEDBACK } from "../../../server/announcements/discord-message";
import { env } from "../../../server/env";
import { boundedJson, receiptHash, replyBody } from "../../../server/feedback/feedback-content";
import { answerFeedback } from "../../../server/feedback/feedback-store";
import { getHooks, later, post } from "../../../server/announcements/webhooks";
import type { Route } from "./+types/feedback-reply";

export async function action({ request }: Route.ActionArgs) {
	if (request.method !== "POST") return replyBody(405, { error: "method" });
	if (request.headers.has("origin")) return replyBody(403, { error: "forbidden" });
	if (limited(request, "feedback_reply", 20, 3_600_000)) return replyBody(429, { error: "rate_limited" });
	const body = await boundedJson(request, 16 * 1024);
	const hash = receiptHash(body?.receipt);
	const text = typeof body?.text === "string" ? body.text.trim() : "";
	if (!hash || !text || text.length > MAX_FEEDBACK) return replyBody(400, { error: "invalid" });
	const id = await answerFeedback(hash, text);
	if (!id) return replyBody(409, { error: "closed" });
	later(getHooks().then(({ feedback }) => (feedback ? post(feedback, feedbackReplyMessage(env.publicUrl, id, text), [FEEDBACK_ROLE]) : undefined)));
	return replyBody(200, { ok: true });
}
