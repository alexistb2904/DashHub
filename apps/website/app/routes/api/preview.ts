import { getUser } from "../../../server/auth";
import { limitedKey, tooMany } from "../../../server/cache";
import { boundedForm } from "../../../server/feedback/feedback-content";
import { renderMarkdown } from "../../../server/markdown";
import type { Route } from "./+types/preview";

/** The description being written, rendered as its listing will show it. */
export async function action({ request }: Route.ActionArgs) {
	const user = await getUser(request);
	if (!user) return Response.json({ error: "Sign in again, your session ended." }, { status: 401 });
	if (limitedKey(`preview:${user.id}`, 120)) return tooMany();
	const text = String((await boundedForm(request)).get("text") ?? "").slice(0, 20_000);
	return Response.json({ html: renderMarkdown(text) }, { headers: { "cache-control": "no-store" } });
}
