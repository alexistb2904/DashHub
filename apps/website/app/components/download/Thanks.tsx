import { t } from "../../i18n";
import { DISCORD } from "../../seo";
import { Icon } from "../ui/Icon";

export function Thanks({ children }: { children: React.ReactNode }) {
	return (
		<div className="thanks" role="status">
			<span className="thanks-glyph" aria-hidden="true">
				<Icon name="check" size={22} />
			</span>
			<div>
				<strong>{t("download.your_download_is_on_its_way")}</strong>
				<p>{children}</p>
				<JoinDiscord />
			</div>
		</div>
	);
}

export function JoinDiscord() {
	return (
		<div className="join-discord">
			<p>{t("download.stuck_during_setup_or_want_to")}</p>
			<a className="button small discord" href={DISCORD} target="_blank" rel="noopener noreferrer" data-track="discord_click" data-track-from="download">
				<Icon name="discord" size={18} />
				{t("download.join_the_discord")}
			</a>
		</div>
	);
}
