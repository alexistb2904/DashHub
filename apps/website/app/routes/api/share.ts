import { json, overLimit } from "../../../server/api";
import { shareResponse } from "../../../server/shares/share-store";
import type { Route } from "./+types/share";

export async function loader({ params, request }: Route.LoaderArgs) {
	const busy = await overLimit(request, "shares", 120);
	if (busy) return busy;
	return (await shareResponse(request, params.slug, false)) ?? json({ error: "not_found" }, { status: 404 });
}
