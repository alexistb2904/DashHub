import { installInfo, json, overLimit } from "../../../server/api";
import { VERSION } from "../../../server/extensions/compat";
import type { Route } from "./+types/extension";

export async function loader({ params, request }: Route.LoaderArgs) {
	const busy = await overLimit(request, "extension", 120);
	if (busy) return busy;
	const v = new URL(request.url).searchParams.get("dashhub");
	const info = await installInfo(params.slug, v && VERSION.test(v) ? v.replace(/^v/, "") : null);
	return info ? json(info) : json({ error: "not_found" }, { status: 404 });
}
