import type { needsOf } from "../../../server/extensions/catalog";
import { t } from "../../i18n";
import { Link } from "../../link";
import { Icon } from "../ui/Icon";

export type Need = Awaited<ReturnType<typeof needsOf>>[number];

export function Needs({ needs }: { needs: Need[] }) {
	return (
		<ul className="deps">
			{needs.map((x) =>
				x.kind === "extension" ? (
					<li key={x.slug}>
						<Icon name="puzzle" size={18} />
						{x.title ? (
							<Link className="what" to={`/extensions/${x.slug}`}>
								<strong>{x.title}</strong>
								<small>{t("store.extension_on_the_marketplace")}</small>
							</Link>
						) : (
							<span className="what">
								<strong>{x.slug}</strong>
								<small>{t("store.no_longer_on_the_marketplace")}</small>
							</span>
						)}
					</li>
				) : (
					<li key={x.url}>
						<Icon name="external" size={18} />
						<a className="what" href={x.url} target="_blank" rel="noopener noreferrer nofollow">
							<strong>{x.name}</strong>
							<small>{t("store.app", new URL(x.url).hostname)}</small>
						</a>
					</li>
				)
			)}
		</ul>
	);
}
