import { and, eq, notInArray, sql } from "drizzle-orm";
import { pruneSessions } from "./auth";
import builtin from "./builtin.json";
import { db, extensions, migrateDb } from "./db";
import { pruneFeedback } from "./feedback-store";
import { startSync } from "./sync";

async function seedBuiltin() {
	for (const b of builtin) {
		const logo = "logo" in b ? b.logo : null;
		await db
			.insert(extensions)
			.values({
				slug: b.slug,
				title: b.title,
				summary: b.summary,
				category: b.category,
				tags: b.tags,
				images: b.images,
				logo,
				repoUrl: b.repoUrl,
				builtin: true,
				status: "published",
				publishedAt: new Date(),
			})
			.onConflictDoUpdate({
				target: extensions.slug,
				set: { title: b.title, summary: b.summary, tags: b.tags, images: b.images, logo, repoUrl: b.repoUrl, status: "published" },
				setWhere: sql`${extensions.builtin} = true`,
			});
	}
	await db
		.update(extensions)
		.set({ status: "hidden" })
		.where(and(eq(extensions.builtin, true), notInArray(extensions.slug, builtin.map((b) => b.slug))));
}

let ready: Promise<void> | null = null;

export function init() {
	ready ??= (async () => {
		await migrateDb();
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
