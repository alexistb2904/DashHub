import { cleanUploads } from "../pictures/imgur";
import { and, eq, inArray, max, notInArray } from "drizzle-orm";
import { cached, forget } from "../cache";
import { type Extension, db, extensions, packs, releases } from "../db";
import { syncPack } from "../profiles/packs";
import { env } from "../env";
import { describe, listTags, parseRepo, readManifest, tagDate } from "../repositories/repos";
import { announceReview, later } from "../announcements/webhooks";

async function setError(ext: Extension, message: string) {
	await db.update(extensions).set({ syncedAt: new Date(), syncError: message }).where(eq(extensions.id, ext.id));
}

const REPLACED = "The repository at this address is not the one that was reviewed: it was deleted or renamed, and another one took its place.";

/** Reads the repository's tags and records every new one that carries a valid dashhub.json as a release.
 * A release keeps the commit its tag pointed at when it was first seen, and the listing keeps the repository it was reviewed with.
 * With `trust`, a moderator accepts the repository that is at the address now. */
export async function syncExtension(ext: Extension, { trust = false, notifyReview = true } = {}) {
	if (ext.builtin) return;
	const repo = parseRepo(ext.repoUrl);
	if (!repo) return setError(ext, "The repository link is not a GitHub or GitLab link.");
	const problems: string[] = [];
	try {
		const { id } = await describe(repo);
		if (ext.repoId && ext.repoId !== id && !trust) {
			await db
				.update(extensions)
				.set({
					syncedAt: new Date(),
					syncError: `${REPLACED} Downloads are paused until a moderator checks it.`,
					...(ext.blocked ? {} : { blocked: true, blockReason: REPLACED }),
				})
				.where(eq(extensions.id, ext.id));
			return;
		}
		if (ext.repoId !== id) {
			await db.update(extensions).set({ repoId: id }).where(eq(extensions.id, ext.id));
			if (ext.repoId) await db.delete(releases).where(eq(releases.extensionId, ext.id));
		}
		const tags = await listTags(repo);
		const known = await db.select({ tag: releases.tag, sha: releases.sha }).from(releases).where(eq(releases.extensionId, ext.id));
		const have = new Map(known.map((k) => [k.tag, k.sha]));
		const added: string[] = [];
		for (const tag of tags) {
			if (have.has(tag.name)) {
				const sha = have.get(tag.name);
				if (!sha && tag.sha)
					await db
						.update(releases)
						.set({ sha: tag.sha })
						.where(and(eq(releases.extensionId, ext.id), eq(releases.tag, tag.name)));
				else if (sha && tag.sha && sha !== tag.sha)
					problems.push(`${tag.name}: this tag was moved to another commit. DashHub keeps installing the commit it first saw. Push a new tag to publish a change.`);
				continue;
			}
			const manifest = await readManifest(repo, tag.name, ext.slug, tag.sha);
			if (typeof manifest === "string") {
				problems.push(manifest);
				continue;
			}
			const inserted = await db
				.insert(releases)
				.values({
					extensionId: ext.id,
					tag: tag.name,
					sha: tag.sha ?? null,
					version: tag.name.replace(/^v/, ""),
					dashhub: manifest.dashhub,
					notes: (tag.notes ?? "").slice(0, 20_000),
					publishedAt: await tagDate(repo, tag),
				})
				.onConflictDoNothing()
				.returning({ tag: releases.tag });
			if (inserted.length) added.push(tag.name);
		}
		const live = tags.map((t) => t.name);
		await db.delete(releases).where(and(eq(releases.extensionId, ext.id), live.length ? notInArray(releases.tag, live) : undefined));
		const [{ last }] = await db
			.select({ last: max(releases.publishedAt) })
			.from(releases)
			.where(eq(releases.extensionId, ext.id));
		await db
			.update(extensions)
			.set({ releasedAt: last, syncedAt: new Date(), syncError: problems.length ? problems.slice(0, 10).join("\n") : null })
			.where(eq(extensions.id, ext.id));
		if (notifyReview && ext.status === "pending" && added.length) later(announceReview(ext.id, "versions", added));
	} catch (e) {
		await setError(ext, (e as Error).message);
	} finally {
		forget(`info:${ext.slug}:`);
	}
}

const FRESH = 5 * 60_000;

async function syncStale(slug: string) {
	const ext = await db.query.extensions.findFirst({ where: and(eq(extensions.slug, slug), eq(extensions.builtin, false), eq(extensions.status, "published")) });
	if (ext && Date.now() - (ext.syncedAt?.getTime() ?? 0) > FRESH) await syncExtension(ext);
}

/** Reads again the repositories last read over 5 minutes ago, so an app that checks for updates sees a tag pushed since the last pass.
 * DashHub gives up after 8 seconds: past 4, the answer uses what is known and the sync ends on its own.
 * Without a GitHub token the hourly quota is too small for this, and only the regular pass runs. */
export async function freshen(slugs: string[]) {
	if (!env.githubToken) return;
	const synced = Promise.all(slugs.map((slug) => cached(`sync:${slug}`, 60_000, () => syncStale(slug)))).catch(console.error);
	await Promise.race([synced, new Promise((done) => setTimeout(done, 4000))]);
}

let running = false;

export async function syncAll() {
	if (running) return;
	running = true;
	try {
		const list = await db
			.select()
			.from(extensions)
			.where(and(eq(extensions.builtin, false), inArray(extensions.status, ["pending", "changes", "published"])));
		for (const ext of list) await syncExtension(ext);
		for (const pack of await db.select({ id: packs.id, repoUrl: packs.repoUrl }).from(packs)) await syncPack(pack);
		await cleanUploads();
	} finally {
		running = false;
	}
}

export function startSync() {
	const every = env.syncMinutes * 60_000;
	setTimeout(() => void syncAll().catch(console.error), 15_000);
	setInterval(() => void syncAll().catch(console.error), every).unref();
}
