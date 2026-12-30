import { and, eq, notInArray, sql } from "drizzle-orm";
import { pruneSessions } from "./auth";
import builtin from "./extensions/builtin.json";
import { db, extensions, migrateDb } from "./db";
import { pruneFeedback } from "./feedback/feedback-store";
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

let ready: Promise<void> | null = null;

export function init() {
	ready ??= (async () => {
		await migrateDb();
		await movePictures();
		await seedBuiltin();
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
