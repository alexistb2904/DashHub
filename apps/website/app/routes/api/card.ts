import { and, eq } from "drizzle-orm";
import { redirect } from "react-router";
import { cached, limited, tooMany } from "../../../server/cache";
import { db, extensions, packs, shares } from "../../../server/db";
import { inLocale } from "../../../server/locale";
import { cardPath, listingCard } from "../../../server/pictures/card";
import { t } from "../../i18n";
import type { Route } from "./+types/card";

const FIND = {
	extensions: (slug: string) => db.query.extensions.findFirst({ where: and(eq(extensions.slug, slug), eq(extensions.status, "published"), eq(extensions.blocked, false)) }),
	profiles: (slug: string) => db.query.packs.findFirst({ where: and(eq(packs.slug, slug), eq(packs.blocked, false)) }),
	themes: (slug: string) => findShare("theme", slug),
	widgets: (slug: string) => findShare("widget", slug),
};
const findShare = (kind: "theme" | "widget", slug: string) =>
	db.query.shares.findFirst({ where: and(eq(shares.kind, kind), eq(shares.slug, slug), eq(shares.approved, true), eq(shares.blocked, false)) });

/** The picture of a listing in link previews. Only what is public has one. */
export const loader = ({ request, params }: Route.LoaderArgs) =>
	inLocale(`/${params.lang}`, async () => {
		if (limited(request, "card", 120)) return tooMany();
		const kind = params.kind as keyof typeof FIND;
		const listing = Object.hasOwn(FIND, kind) ? await FIND[kind](params.slug) : null;
		if (!listing) throw redirect("/og.png");
		// An address with an old version, or one made up, leads to the current card and draws nothing.
		const path = cardPath(kind, listing);
		if (new URL(request.url).pathname !== path) throw redirect(path);
		const { whole, body } = await cached(path, 10 * 60_000, () => listingCard(listing, t(`store.card_${kind}`)));
		return new Response(new Uint8Array(body), {
			headers: {
				"content-type": "image/jpeg",
				"x-content-type-options": "nosniff",
				"cache-control": whole ? "public, max-age=31536000, immutable" : "public, max-age=600",
			},
		});
	});
