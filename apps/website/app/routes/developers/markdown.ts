import { developerMarkdown } from "../../../server/seo/developers";
import { text } from "../../../server/seo/seo";
import type { Route } from "./+types/markdown";

export function loader({ request }: Route.LoaderArgs) {
	const markdown = developerMarkdown(new URL(request.url).pathname.replace(/\.md$/, ""));
	if (!markdown) throw new Response("Not found", { status: 404 });
	return text(markdown, "text/markdown");
}
