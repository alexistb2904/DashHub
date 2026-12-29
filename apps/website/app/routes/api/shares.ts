import { LIST_CACHE, json, overLimit } from "../../../server/api";
import { SHARE_PAGE, apiItem, listShares } from "../../../server/shares/share-store";
import { readSort } from "../../../server/shares/shares";
import type { Route } from "./+types/shares";

export async function loader({ request }: Route.LoaderArgs) {
	const busy = await overLimit(request, "shares", 120);
	if (busy) return busy;
	const sp = new URL(request.url).searchParams;
	const kind = sp.get("kind");
	if (kind !== "theme" && kind !== "widget") return json({ error: "kind must be theme or widget" }, { status: 400 });
	const page = /^[1-9]\d{0,5}$/.test(sp.get("page") ?? "") ? Number(sp.get("page")) : 0;
	const rows = await listShares(kind, sp.get("q")?.trim().slice(0, 80) ?? "", readSort(sp.get("sort")), page);
	const more = page > 0 && rows.length > SHARE_PAGE;
	return json({ items: (more ? rows.slice(0, SHARE_PAGE) : rows).map(apiItem), next: more ? page + 1 : null }, { headers: { "cache-control": LIST_CACHE } });
}
