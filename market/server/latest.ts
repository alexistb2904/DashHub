import { and, desc, eq, sql } from "drizzle-orm";
import { cached } from "./cache";
import { listCards } from "./catalog";
import { db, packs, users } from "./db";
import { listShares } from "./share-store";
import type { Kind, Preview } from "./shares";

export type Latest = {
	kind: "extension" | "profile" | Kind;
	path: string;
	title: string;
	summary: string;
	author: string | null;
	at: Date | null;
	image: string | null;
	logo: string | null;
	preview: Preview | null;
};

const newestPacks = (size: number) =>
	db
		.select({ slug: packs.slug, title: packs.title, summary: packs.summary, image: sql<string | null>`${packs.images}[1]`, author: users.username, at: packs.createdAt })
		.from(packs)
		.leftJoin(users, eq(users.id, packs.authorId))
		.where(and(eq(packs.blocked, false), sql`jsonb_array_length(${packs.files}) > 0`))
		.orderBy(desc(packs.createdAt))
		.limit(size);

/** The newest things people published in the store, whatever their kind. */
export const latest = (size: number) =>
	cached(`share:latest:${size}`, 60_000, async (): Promise<Latest[]> => {
		const [{ items }, themes, widgets, profiles] = await Promise.all([
			listCards({ source: "community", sort: "new", size }),
			listShares("theme", "", "new"),
			listShares("widget", "", "new"),
			newestPacks(size),
		]);
		return [
			...items.map((e) => ({ kind: "extension" as const, path: `/extensions/${e.slug}`, title: e.title, summary: e.summary, author: e.author, at: e.publishedAt, image: e.images[0] ?? null, logo: e.logo, preview: null })),
			...[...themes, ...widgets].map((s) => ({ kind: s.kind, path: `/${s.kind}s/${s.slug}`, title: s.title, summary: s.summary, author: s.author, at: s.createdAt, image: s.image, logo: null, preview: s.preview })),
			...profiles.map((p) => ({ kind: "profile" as const, path: `/profiles/${p.slug}`, title: p.title, summary: p.summary, author: p.author, at: p.at, image: p.image, logo: null, preview: null })),
		]
			.sort((a, b) => Number(b.at) - Number(a.at))
			.slice(0, size);
	});
