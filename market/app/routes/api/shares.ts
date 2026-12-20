import { LIST_CACHE, json, overLimit } from "../../../server/api";
import { apiItem, listShares } from "../../../server/share-store";
import { readSort } from "../../../server/shares";
import type { Route } from "./+types/shares";

export async function loader({ request }: Route.LoaderArgs) {
	const busy = await overLimit(request, "shares", 120);
	if (busy) return busy;
	const sp = new URL(request.url).searchParams;
	const kind = sp.get("kind");
	if (kind !== "theme" && kind !== "widget") return json({ error: "kind must be theme or widget" }, { status: 400 });
	const rows = await listShares(kind, sp.get("q")?.trim().slice(0, 80) ?? "", readSort(sp.get("sort")));
	return json({ items: rows.map(apiItem) }, { headers: { "cache-control": LIST_CACHE } });
}
