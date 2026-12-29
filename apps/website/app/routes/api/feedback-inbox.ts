import { limited } from "../../../server/cache";
import { boundedJson, INBOX_SIZE, receiptHash, replyBody } from "../../../server/feedback/feedback-content";
import { feedbackInbox } from "../../../server/feedback/feedback-store";
import type { Route } from "./+types/feedback-inbox";

export async function action({ request }: Route.ActionArgs) {
	if (request.method !== "POST") return replyBody(405, { error: "method" });
	if (request.headers.has("origin")) return replyBody(403, { error: "forbidden" });
	if (limited(request, "feedback_inbox", 240, 3_600_000)) return replyBody(429, { error: "rate_limited" });
	const body = await boundedJson(request, 5 * 1024);
	if (!Array.isArray(body?.receipts) || !body.receipts.length || body.receipts.length > INBOX_SIZE ||
	    (body.detail === true && body.receipts.length !== 1)) return replyBody(400, { error: "invalid" });
	const hashes = body.receipts.map(receiptHash) as (string | null)[];
	if (hashes.some((hash) => hash === null)) return replyBody(400, { error: "invalid" });
	return replyBody(200, await feedbackInbox(hashes as string[], body.detail === true, body.conversation === true));
}
