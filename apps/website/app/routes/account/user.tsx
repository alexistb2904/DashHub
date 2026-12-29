import { eq } from "drizzle-orm";
import { listCards } from "../../../server/extensions/catalog";
import { db, users } from "../../../server/db";
import { env } from "../../../server/env";
import { ExtensionCard } from "../../components/store/ExtensionCard";
import { Icon } from "../../components/ui/Icon";
import { date, seo } from "../../seo";
import type { Route } from "./+types/user";
import { t } from "../../i18n";

export async function loader({ params }: Route.LoaderArgs) {
	const user = await db.query.users.findFirst({ where: eq(users.username, params.username) });
	if (!user || user.banned) throw new Response("Not found", { status: 404 });
	const { items } = await listCards({ author: user.id, size: 100, sort: "updated" });
	return { user: { username: user.username, avatarUrl: user.avatarUrl, createdAt: user.createdAt, verified: user.verified }, items, origin: env.publicUrl };
}

export function meta({ loaderData: data }: Route.MetaArgs) {
	if (!data) return [];
	const n = data.items.length;
	return seo({
		title: t("account.name_on_dashhub", data.user.username),
		description: t(n === 1 ? "account.name_has_published_one" : "account.name_has_published_n", data.user.username, n),
		origin: data.origin,
		path: `/u/${data.user.username}`,
		type: "profile",
		noindex: n === 0,
	});
}

export default function Profile({ loaderData: d }: Route.ComponentProps) {
	return (
		<main id="main" className="page">
			<div className="profile-head">
				{d.user.avatarUrl && <img className="avatar" src={d.user.avatarUrl} width="72" height="72" alt="" referrerPolicy="no-referrer" />}
				<div>
					<h1>
						{d.user.username}
						{d.user.verified && (
							<span className="verified">
								<Icon name="verified" size={22} label={t("account.verified")} />
							</span>
						)}
					</h1>
					<p className="hint">{t("account.member_since", date(d.user.createdAt))}</p>
				</div>
			</div>
			<section className="shelf" aria-labelledby="published">
				<h2 id="published" style={{ marginBottom: 16 }}>
					{t("common.extensions")}
				</h2>
				{d.items.length ? (
					<div className="grid">
						{d.items.map((e) => (
							<ExtensionCard key={e.id} ext={e} />
						))}
					</div>
				) : (
					<div className="empty">
						<strong>{t("account.nothing_published_yet")}</strong>
					</div>
				)}
			</section>
		</main>
	);
}
