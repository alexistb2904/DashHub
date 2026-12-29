import { json } from "../../../server/api";
import { dashhub } from "../../../server/releases/dashhub";

/** The updater manifest of the latest release. Without it, the apps read it on GitHub. */
export async function loader() {
	const { manifest } = await dashhub();
	if (!manifest) return json({ error: "unavailable" }, { status: 503, headers: { "cache-control": "no-store" } });
	return new Response(manifest.body, {
		headers: { "content-type": "application/json; charset=utf-8", "access-control-allow-origin": "*", "cache-control": "public, max-age=60" },
	});
}
