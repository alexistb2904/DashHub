import { eq } from "drizzle-orm";
import { db, uploads } from "../../../server/db";
import { env } from "../../../server/env";
import type { Route } from "./+types/svg";

export async function loader({ params }: Route.LoaderArgs) {
	const row = /^[\w-]+\.svg$/.test(params.file)
		? await db.query.uploads.findFirst({ where: eq(uploads.url, `${env.publicUrl}/svg/${params.file}`), columns: { body: true } })
		: null;
	if (!row?.body) throw new Response("Not found", { status: 404 });
	return new Response(row.body, {
		headers: {
			"content-type": "image/svg+xml; charset=utf-8",
			"content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
			"x-content-type-options": "nosniff",
			"cache-control": "public, max-age=31536000, immutable",
		},
	});
}
