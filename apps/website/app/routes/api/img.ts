import { readLocal } from "../../../server/pictures/imgur";
import type { Route } from "./+types/img";

export async function loader({ params }: Route.LoaderArgs) {
	const body = await readLocal(params.file);
	if (!body) throw new Response("Not found", { status: 404 });
	return new Response(new Uint8Array(body), {
		headers: {
			"content-type": "image/webp",
			"content-security-policy": "default-src 'none'; sandbox",
			"x-content-type-options": "nosniff",
			"cache-control": "public, max-age=31536000, immutable",
		},
	});
}
