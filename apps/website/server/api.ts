import { getUser, canModerate } from "./accounts/auth";
import { cached, limited, tooMany } from "./cache";
import { advise } from "./extensions/compat";
import { getExtension, listReleases } from "./extensions/catalog";
import { dashhub } from "./releases/dashhub";
import { and, eq, inArray } from "drizzle-orm";
import { db, extensions } from "./db";
import { env } from "./env";

export const json = (data: unknown, init: ResponseInit = {}) =>
	new Response(JSON.stringify(data), {
		...init,
		headers: { "content-type": "application/json; charset=utf-8", "access-control-allow-origin": "*", "cache-control": "public, max-age=60", ...init.headers },
	});

export const LIST_CACHE = "public, max-age=60, s-maxage=300, stale-while-revalidate=600";
export const PRIVATE = "private, no-store";

/** A 429 once an address goes past its share of the bucket. Moderators pass, and the session is only read once the limit is hit. */
export async function overLimit(request: Request, bucket: string, max: number) {
	if (!limited(request, bucket, max)) return null;
	return canModerate(await getUser(request)) ? null : tooMany();
}

export const installInfo = (slug: string, app: string | null) => cached(`info:${slug}:${app}`, 60_000, () => loadInstallInfo(slug, app));

async function loadInstallInfo(slug: string, app: string | null) {
	const row = await getExtension(slug);
	if (!row || row.ext.status !== "published") return null;
	const { ext } = row;
	const needed = ext.dependencies.flatMap((x) => (x.kind === "extension" ? [x.slug] : []));
	const [rels, info, found] = await Promise.all([
		listReleases(ext.id),
		dashhub(),
		needed.length
			? db
					.select({ slug: extensions.slug, title: extensions.title })
					.from(extensions)
					.where(and(inArray(extensions.slug, needed), eq(extensions.status, "published")))
			: [],
	]);
	const version = app ?? info.versions[0] ?? rels[0]?.dashhub ?? "0.0.0";
	const advice = advise(rels, version, info.breaks);
	const out = (r: (typeof rels)[number] | null) =>
		r && {
			tag: r.tag,
			version: r.version,
			dashhub: r.dashhub,
			published_at: r.publishedAt.toISOString(),
			notes: r.notes,
			download: ext.blocked ? null : `${env.publicUrl}/api/v1/extensions/${ext.slug}/download/${encodeURIComponent(r.tag)}`,
		};
	let warning: string | null = null;
	if (advice.latest && !advice.compatible) {
		const changes = advice.between.map((b) => `${b.version}: ${b.summary}`).join(" ");
		warning = advice.needsUpdate
			? `The latest release (${advice.latest.version}) needs DashHub ${advice.latest.dashhub} or later. ${advice.recommended ? `Release ${advice.recommended.version} works with DashHub ${version}.` : "Update DashHub to install it."} ${changes}`.trim()
			: advice.recommended
			? `The latest release (${advice.latest.version}) was built for DashHub ${advice.latest.dashhub}, and the extension API changed since then. Release ${advice.recommended.version} works with DashHub ${version}. ${changes}`.trim()
			: `No release of this extension was built for an API that matches DashHub ${version}. ${changes}`.trim();
	}
	return {
		slug: ext.slug,
		title: ext.title,
		summary: ext.summary,
		builtin: ext.builtin,
		author: { name: row.author?.username ?? "DashHub" },
		url: `${env.publicUrl}/extensions/${ext.slug}`,
		repo: ext.repoUrl,
		logo: ext.logo,
		blocked: ext.blocked ? { reason: ext.blockReason ?? "" } : null,
		notice: ext.notice ? { level: ext.noticeLevel, text: ext.notice } : null,
		dependencies: ext.dependencies.map((x) =>
			x.kind === "extension"
				? {
						kind: "extension",
						slug: x.slug,
						title: found.find((f) => f.slug === x.slug)?.title ?? x.slug,
						url: `${env.publicUrl}/extensions/${x.slug}`,
						available: found.some((f) => f.slug === x.slug),
					}
				: x
		),
		dashhub: version,
		latest: out(advice.latest),
		recommended: out(advice.recommended),
		compatible: advice.compatible,
		needs_update: advice.needsUpdate,
		warning,
		releases: rels.map(out),
	};
}
