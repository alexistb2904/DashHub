import { eq } from "drizzle-orm";
import { overLimit } from "../../../server/api";
import { limited } from "../../../server/cache";
import { db, packs } from "../../../server/db";
import { packDownloads } from "../../../server/downloads/downloads";
import type { Route } from "./+types/download";

export async function loader({ params, request }: Route.LoaderArgs) {
	const busy = await overLimit(request, "download", 120);
	if (busy) return busy;
	const pack = await db.query.packs.findFirst({ where: eq(packs.slug, params.slug) });
	const path = new URL(request.url).searchParams.get("file");
	const file = pack?.files.find((f) => f.path === path);
	if (!pack || pack.blocked || !file) throw new Response("Not found", { status: 404 });
	if (!limited(request, `pack:${pack.id}`, 1, 60 * 60_000)) packDownloads.add(pack.id);
	const name = (file.path.split("/").pop() ?? "profile.json").replace(/[^\w.-]+/g, "-");
	return new Response(JSON.stringify(file.data, null, 2), {
		headers: { "content-type": "application/json; charset=utf-8", "content-disposition": `attachment; filename="${name}"`, "cache-control": "no-store" },
	});
}
