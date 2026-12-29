import { and, desc, eq, ilike, or, sql } from "drizzle-orm";
import { type Pack, type PackFile, db, packs, users } from "../db";
import { SKIP, asProfile } from "./profile-file";
import { checkPublic, listFiles, listTags, parseRepo, readText } from "../repositories/repos";
import { t } from "../../app/i18n.ts";

const MAX_FILES = 20;
const MAX_BYTES = 2 * 1024 * 1024;

export async function listPacks(q: string, sort: "downloads" | "new") {
	const like = `%${q.replace(/[%_\\]/g, "\\$&")}%`;
	return db
		.select({
			id: packs.id,
			slug: packs.slug,
			title: packs.title,
			summary: packs.summary,
			images: packs.images,
			downloads: packs.downloads,
			version: packs.version,
			profiles: sql<number>`jsonb_array_length(${packs.files})`,
			author: users.username,
		})
		.from(packs)
		.leftJoin(users, eq(users.id, packs.authorId))
		.where(
			and(
				eq(packs.blocked, false),
				sql`jsonb_array_length(${packs.files}) > 0`,
				q ? or(ilike(packs.title, like), ilike(packs.summary, like), sql`${q.toLowerCase()} = any(${packs.tags})`) : undefined
			)
		)
		.orderBy(sort === "new" ? desc(packs.createdAt) : desc(packs.downloads), desc(packs.id))
		.limit(96);
}

/** Reads the profiles of a public repository: at its newest version tag, or on its default branch when it has none. Throws a sentence when nothing usable is there. */
export async function readPack(repoUrl: string) {
	const repo = parseRepo(repoUrl);
	if (!repo) throw new Error(t("store.paste_the_link_of_a_public"));
	const branch = await checkPublic(repo);
	const tags = await listTags(repo);
	const ref = tags[0]?.name ?? branch;
	const paths = (await listFiles(repo, ref)).filter((p) => /\.json$/i.test(p) && !SKIP.test(p)).slice(0, 60);
	const files: PackFile[] = [];
	for (const path of paths) {
		if (files.length >= MAX_FILES) break;
		const text = await readText(repo, ref, path, MAX_BYTES);
		const file = text && asProfile(path, text);
		if (file) files.push(file);
	}
	if (!files.length) throw new Error(`${ref}: no DashHub profile in this repository. In DashHub, open Profiles, choose Export, and push the .json file it gives you.`);
	return { url: repo.url, version: tags[0]?.name.replace(/^v/, "") ?? null, ref, files };
}

/** Refreshes the profiles of one listing. A failed read keeps the last good copy and records the problem. */
export async function syncPack(pack: Pack) {
	try {
		const { version, ref, files } = await readPack(pack.repoUrl);
		await db.update(packs).set({ version, ref, files, syncedAt: new Date(), syncError: null }).where(eq(packs.id, pack.id));
	} catch (e) {
		await db
			.update(packs)
			.set({ syncedAt: new Date(), syncError: (e as Error).message })
			.where(eq(packs.id, pack.id));
	}
}

export async function freeSlug(title: string) {
	const base =
		title
			.toLowerCase()
			.normalize("NFKD")
			.replace(/[^a-z0-9]+/g, "-")
			.replace(/^-|-$/g, "")
			.slice(0, 48) || "profile";
	for (let i = 1; ; i++) {
		const slug = i === 1 ? base : `${base}-${i}`;
		if (!(await db.query.packs.findFirst({ where: eq(packs.slug, slug), columns: { id: true } }))) return slug;
	}
}
