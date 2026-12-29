import { and, eq, inArray } from "drizzle-orm";
import { installInfo, json, overLimit } from "../../../server/api";
import { VERSION } from "../../../server/extensions/compat";
import { db, shares, users } from "../../../server/db";
import { env } from "../../../server/env";
import { KINDS, parseShareRevisions } from "../../../server/shares/shares";
import { freshen } from "../../../server/extensions/sync";
import type { Route } from "./+types/updates";

const SLUG = /^[a-z][a-z0-9_]{1,39}$/;

export async function loader({ request }: Route.LoaderArgs) {
	// Several DashHub installs can share one public address, so this bucket is wider than the others.
	const busy = await overLimit(request, "updates", 300);
	if (busy) return busy;
	const params = new URL(request.url).searchParams;
	const v = params.get("dashhub");
	const app = v && VERSION.test(v) ? v.replace(/^v/, "") : null;
	const have = new Map(
		(params.get("have") ?? "")
			.split(",")
			.slice(0, 100)
			.flatMap((pair) => {
				const at = pair.indexOf("@");
				const [slug, tag] = [pair.slice(0, at), pair.slice(at + 1)];
				return at > 0 && SLUG.test(slug) && tag ? [[slug, tag] as const] : [];
			})
	);
	await freshen([...have.keys()]);
	const infos = await Promise.all([...have.keys()].map((slug) => installInfo(slug, app)));
	const updates = infos.flatMap((info) => {
		const to = info?.recommended;
		if (!info || info.builtin || info.blocked || !to?.download) return [];
		const installed = info.releases.findIndex((r) => r?.tag === have.get(info.slug));
		const target = info.releases.findIndex((r) => r?.tag === to.tag);
		if (installed !== -1 && installed <= target) return [];
		return [{ slug: info.slug, title: info.title, author: info.author, url: info.url, repo: info.repo, logo: info.logo, from: have.get(info.slug), to, notice: info.notice }];
	});
	const known = parseShareRevisions(params.get("shares"));
	const rows = known.size
		? await db
				.select({
					slug: shares.slug,
					kind: shares.kind,
					title: shares.title,
					revision: shares.revision,
					changes: shares.changes,
					updatedAt: shares.updatedAt,
					author: users.username,
				})
				.from(shares)
				.innerJoin(users, eq(users.id, shares.authorId))
				.where(and(inArray(shares.slug, [...known.keys()]), eq(shares.blocked, false), eq(shares.approved, true)))
		: [];
	const changed = rows
		.filter((r) => r.revision > (known.get(r.slug) ?? Infinity))
		.map((r) => ({
			slug: r.slug,
			kind: r.kind,
			title: r.title,
			author: r.author,
			url: `${env.publicUrl}${KINDS[r.kind].path}/${r.slug}`,
			from: known.get(r.slug),
			to: r.revision,
			updatedAt: r.updatedAt.toISOString(),
			changes: r.changes,
		}));
	return json({ updates, shares: changed });
}
