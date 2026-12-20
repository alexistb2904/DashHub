import { installInfo, json, overLimit } from "../../../server/api";
import { VERSION } from "../../../server/compat";
import type { Route } from "./+types/updates";

const SLUG = /^[a-z][a-z0-9_]{1,39}$/;

export async function loader({ request }: Route.LoaderArgs) {
	// Several DashHub installs can share one public address, so this bucket is wider than the others.
	const busy = await overLimit(request, "updates", 300);
	if (busy) return busy;
	const params = new URL(request.url).searchParams;
	const v = params.get("dashhub");
	const app = v && VERSION.test(v) ? v.replace(/^v/, "") : null;
	const have = new Map(
		(params.get("have") ?? "")
			.split(",")
			.slice(0, 100)
			.flatMap((pair) => {
				const at = pair.indexOf("@");
				const [slug, tag] = [pair.slice(0, at), pair.slice(at + 1)];
				return at > 0 && SLUG.test(slug) && tag ? [[slug, tag] as const] : [];
			})
	);
	const infos = await Promise.all([...have.keys()].map((slug) => installInfo(slug, app)));
	const updates = infos.flatMap((info) => {
		const to = info?.recommended;
		if (!info || info.builtin || info.blocked || !to?.download) return [];
		const installed = info.releases.findIndex((r) => r?.tag === have.get(info.slug));
		const target = info.releases.findIndex((r) => r?.tag === to.tag);
		if (installed !== -1 && installed <= target) return [];
		return [{ slug: info.slug, title: info.title, author: info.author, url: info.url, repo: info.repo, from: have.get(info.slug), to, notice: info.notice }];
	});
	return json({ updates });
}
