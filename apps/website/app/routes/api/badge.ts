import { dashhub } from "../../../server/releases/dashhub";

export async function loader() {
	const { downloads } = await dashhub();
	const message = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(downloads).toLowerCase();
	return Response.json({ schemaVersion: 1, label: "downloads", message, color: "brightgreen" }, { headers: { "cache-control": "public, max-age=3600" } });
}
