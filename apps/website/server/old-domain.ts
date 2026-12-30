import { sql } from "drizzle-orm";
import { db, extensions, packs, shares, uploads } from "./db/index.ts";
import { env } from "./env.ts";

/** Sends a page asked on the old domain to PUBLIC_URL. Only HTML pages may be passed here: installed apps refuse redirects, so the API, the pictures and the feeds keep answering on both domains. */
export function movedPage(request: Request) {
	const { host, pathname, search } = new URL(request.url);
	if (!env.oldPublicUrl || host !== new URL(env.oldPublicUrl).host || host === new URL(env.publicUrl).host) return null;
	if (!["GET", "HEAD"].includes(request.method) || /^\/admin(\/|$)/.test(pathname)) return null;
	// Browsers keep a 301 forever unless told otherwise, which would trap visitors if the domains were swapped back.
	return new Response(null, { status: 301, headers: { location: env.publicUrl + pathname + search, "cache-control": "public, max-age=3600" } });
}

/** Pictures the site keeps are stored with their full address, and found by it. */
export async function movePictures() {
	if (!env.oldPublicUrl) return;
	const [from, to] = [`${env.oldPublicUrl}/`, `${env.publicUrl}/`];
	await db.transaction(async (tx) => {
		await tx
			.update(uploads)
			.set({ url: sql`replace(${uploads.url}, ${from}, ${to})` })
			.where(sql`starts_with(${uploads.url}, ${from})`);
		await tx
			.update(extensions)
			.set({ logo: sql`replace(${extensions.logo}, ${from}, ${to})` })
			.where(sql`starts_with(${extensions.logo}, ${from})`);
		for (const table of [extensions, packs, shares])
			await tx
				.update(table)
				.set({
					images: sql`replace(${table.images}::text, ${from}, ${to})::text[]`,
					description: sql`replace(replace(${table.description}, ${`${from}img/`}, ${`${to}img/`}), ${`${from}svg/`}, ${`${to}svg/`})`,
				})
				.where(sql`strpos(${table.images}::text, ${from}) > 0 or strpos(${table.description}, ${from}) > 0`);
	});
}
