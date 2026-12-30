import { and, eq, isNull, like, notInArray, sql } from "drizzle-orm";
import { pruneSessions } from "./auth";
import builtin from "./extensions/builtin.json";
import { db, extensions, migrateDb, shares } from "./db";
import { pruneFeedback } from "./feedback/feedback-store";
import { standIns } from "./listing";
import { startSync } from "./extensions/sync";
import { movePictures } from "./old-domain";

async function seedBuiltin() {
	const publishedAt = new Date();
	const incoming = (column: string) => sql.raw(`excluded.${column}`);
	await db
		.insert(extensions)
		.values(
			builtin.map((b) => ({
				slug: b.slug,
				title: b.title,
				summary: b.summary,
				description: b.description,
				category: b.category,
				tags: b.tags,
				images: b.images,
				logo: "logo" in b ? b.logo : null,
				repoUrl: b.repoUrl,
				builtin: true,
				status: "published" as const,
				publishedAt,
			}))
		)
		.onConflictDoUpdate({
			target: extensions.slug,
			set: {
				title: incoming("title"),
				summary: incoming("summary"),
				description: incoming("description"),
				tags: incoming("tags"),
				images: incoming("images"),
				logo: incoming("logo"),
				repoUrl: incoming("repo_url"),
				status: "published",
			},
			setWhere: sql`${extensions.builtin} = true`,
		});
	await db
		.update(extensions)
		.set({ status: "hidden" })
		.where(
			and(
				eq(extensions.builtin, true),
				notInArray(
					extensions.slug,
					builtin.map((b) => b.slug)
				)
			)
		);
}

/** Listings with no picture or video take the ones of their description when they are saved. This does it for those saved before. */
async function fillPictures() {
	for (const [table, max] of [[extensions, 8] as const, [shares, 6] as const]) {
		const bare = and(sql`cardinality(${table.images}) = 0`, like(table.description, "%![%"), table === extensions ? isNull(extensions.youtubeId) : undefined);
		for (const row of await db.select({ id: table.id, description: table.description }).from(table).where(bare)) {
			const images = standIns(row.description ?? "", max);
			if (images.length) await db.update(table).set({ images }).where(eq(table.id, row.id));
		}
	}
}

let ready: Promise<void> | null = null;

export function init() {
	ready ??= (async () => {
		await migrateDb();
		await movePictures();
		await seedBuiltin();
		await fillPictures();
		const clearExpired = () => {
			void pruneFeedback().catch(() => console.error("Could not purge expired feedback."));
			void pruneSessions().catch(() => console.error("Could not purge expired sessions."));
		};
		clearExpired();
		setInterval(clearExpired, 86_400_000).unref();
		startSync();
	})();
	return ready;
}
