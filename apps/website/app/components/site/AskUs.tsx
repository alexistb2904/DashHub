import { t } from "../../i18n";
import { DISCORD } from "../../seo";
import { Icon } from "../ui/Icon";

/** The way out when a page did not answer: people who can. */
export function AskUs() {
	return (
		<aside className="ask-us">
			<div>
				<h2>{t("common.ask_title")}</h2>
				<p>{t("common.ask_text")}</p>
			</div>
			<a className="button primary" href={DISCORD} target="_blank" rel="noopener" data-track="discord_click">
				<Icon name="discord" size={20} />
				{t("common.ask_on_discord")}
			</a>
		</aside>
	);
}
