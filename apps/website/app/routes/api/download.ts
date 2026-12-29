import { and, eq } from "drizzle-orm";
import { overLimit } from "../../../server/api";
import { cached, limited } from "../../../server/cache";
import { db, extensions, releases } from "../../../server/db";
import { extensionDownloads } from "../../../server/downloads/downloads";
import { archiveUrl, parseRepo } from "../../../server/repositories/repos";
import type { Route } from "./+types/download";

const find = (slug: string, tag: string) =>
	cached(`dl:${slug}:${tag}`, 60_000, async () => {
		const ext = await db.query.extensions.findFirst({ where: and(eq(extensions.slug, slug), eq(extensions.status, "published")) });
		const rel = ext && (await db.query.releases.findFirst({ where: and(eq(releases.extensionId, ext.id), eq(releases.tag, tag)) }));
		return ext && rel ? { ext, rel } : null;
	});

export async function loader({ params, request }: Route.LoaderArgs) {
	const busy = await overLimit(request, "download", 120);
	if (busy) return busy;
	const found = await find(params.slug, params.tag);
	const repo = found && parseRepo(found.ext.repoUrl);
	if (!found || !repo) throw new Response("Not found", { status: 404 });
	const { ext, rel } = found;
	if (ext.blocked)
		return new Response(`Downloads of ${ext.slug} are paused by the moderators.${ext.blockReason ? ` ${ext.blockReason}` : ""}`, {
			status: 403,
			headers: { "content-type": "text/plain; charset=utf-8" },
		});
	// One address counts once an hour for an extension, so a loop can't push it up the catalog.
	if (!limited(request, `download:${ext.id}`, 1, 60 * 60_000)) extensionDownloads.add(ext.id);
	return new Response(null, { status: 302, headers: { location: archiveUrl(repo, rel.tag, rel.sha), "cache-control": "no-store" } });
}
