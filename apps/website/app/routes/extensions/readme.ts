import { extensionMarkdown } from "../../../server/seo/seo";
import type { Route } from "./+types/readme";

export async function loader({ params }: Route.LoaderArgs) {
	const res = await extensionMarkdown(params.slug);
	if (!res) throw new Response("Not found", { status: 404 });
	return res;
}
