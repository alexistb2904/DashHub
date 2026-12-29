import type { ComponentChildren } from "preact";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";

export function Link({ href, children }: { href: string; children: ComponentChildren }) {
	return (
		<a class="su-link" href={href} target="_blank" rel="noreferrer">
			{children}
			<Icon name="chevron-right" size={14} />
		</a>
	);
}

export function DiscordGuide() {
	return (
		<div class="su-guide">
			<p class="hint">{t("setup.discord_intro")}</p>
			<ol class="su-steps">
				<li>
					{t("setup.open_the_discord_developer_portal_and")} <Link href="https://discord.com/developers/applications">{t("setup.open_the_portal")}</Link>
				</li>
				<li>{t("setup.discord_new_application")}</li>
				<li>{t("setup.discord_open_oauth2")}</li>
				<li>{t("setup.in_oauth2_add_the_redirect_url", { url: "http://localhost" })}</li>
				<li>{t("setup.discord_public_client")}</li>
				<li>{t("setup.still_in_oauth2_copy_the_client")}</li>
				<li>{t("setup.discord_then_opens_a_window_on")}</li>
			</ol>
			<p class="hint">{t("setup.discord_later")}</p>
			<p class="hint">
				{t("setup.discord_full_guide")} <Link href="https://dashhub.alexistb.com/docs/discord">{t("setup.open_the_guide")}</Link>
			</p>
		</div>
	);
}
