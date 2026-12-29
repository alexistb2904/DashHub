import { and, asc, eq, ne } from "drizzle-orm";
import { MAX_DEPENDENCIES, type Dependency } from "../../app/dependencies";
import { db, extensions } from "../db";
import { t } from "../../app/i18n.ts";

export const dependencyOptions = (self?: string) =>
	db
		.select({ slug: extensions.slug, title: extensions.title, logo: extensions.logo, summary: extensions.summary })
		.from(extensions)
		.where(and(eq(extensions.status, "published"), self ? ne(extensions.slug, self) : undefined))
		.orderBy(asc(extensions.title));

const BROKEN = "store.the_dependencies_didnt_come_through";

export async function readDependencies(raw: string, self?: string): Promise<Dependency[] | string> {
	let parsed: unknown;
	try {
		parsed = JSON.parse(raw || "[]");
	} catch {
		return t(BROKEN);
	}
	if (!Array.isArray(parsed)) return t(BROKEN);
	if (parsed.length > MAX_DEPENDENCIES) return t("store.up_to_dependencies", MAX_DEPENDENCIES);
	const known = new Set((await dependencyOptions(self)).map((o) => o.slug));
	const out: Dependency[] = [];
	for (const d of parsed as Record<string, unknown>[]) {
		if (d?.kind === "extension" && typeof d.slug === "string") {
			if (!known.has(d.slug)) return t("store.isnt_a_published_extension", d.slug);
			if (!out.some((x) => x.kind === "extension" && x.slug === d.slug)) out.push({ kind: "extension", slug: d.slug });
		} else if (d?.kind === "app" && typeof d.name === "string" && typeof d.url === "string") {
			const name = d.name.trim().replace(/\s+/g, " ");
			let url: URL | null = null;
			try {
				url = new URL(d.url.trim());
			} catch {}
			if (name.length < 2 || name.length > 60) return t("store.each_app_needs_a_name");
			if (!url || url.protocol !== "https:" || url.href.length > 300) return t("store.the_link_for_must_be_https", name);
			out.push({ kind: "app", name, url: url.href });
		} else return t(BROKEN);
	}
	return out;
}
