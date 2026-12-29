import { LIST_CACHE, json, overLimit } from "../../../server/api";
import { listCards } from "../../../server/extensions/catalog";
import { env } from "../../../server/env";
import type { Route } from "./+types/list";

export async function loader({ request }: Route.LoaderArgs) {
	const busy = await overLimit(request, "list", 120);
	if (busy) return busy;
	const q = new URL(request.url).searchParams.get("q")?.slice(0, 80) || undefined;
	const { items } = await listCards({ q, size: 500 });
	return json(
		{
			extensions: items.map((e) => ({
				slug: e.slug,
				title: e.title,
				summary: e.summary,
				logo: e.logo,
				author: e.author ?? "DashHub",
				category: e.category,
				tags: e.tags,
				builtin: e.builtin,
				version: e.version,
				downloads: e.downloads,
				likes: e.likes,
				updated_at: (e.releasedAt ?? e.publishedAt)?.toISOString() ?? null,
				url: `${env.publicUrl}/extensions/${e.slug}`,
			})),
		},
		{ headers: { "cache-control": LIST_CACHE } }
	);
}
