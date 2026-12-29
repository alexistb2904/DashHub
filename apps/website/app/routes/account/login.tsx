import { enabled, getUser, readCookie, safeNext } from "../../../server/accounts/auth";
import { env } from "../../../server/env";
import { Icon, type IconName } from "../../components/ui/Icon";
import type { Route } from "./+types/login";
import { rich, t } from "../../i18n";
import { Link, redirect } from "../../link";

const ERRORS: Record<string, string> = {
	state: "account.the_sign_in_took_too_long",
	failed: "account.the_sign_in_didnt_go_through",
	banned: "account.this_account_has_been_suspended",
};

const KEYS: IconName[] = ["broadcast", "music", "chatsmile", "house", "robot", "gamepad", "computer", "sparkle", "heart"];

export async function loader({ request }: Route.LoaderArgs) {
	const sp = new URL(request.url).searchParams;
	const next = safeNext(sp.get("next"));
	if (await getUser(request)) throw redirect(next);
	const banned = sp.get("error") === "banned" ? { reason: readCookie(request, "ban_reason"), contact: env.contactEmail } : null;
	return { next, banned, error: ERRORS[sp.get("error") ?? ""] ?? null, github: enabled("github"), discord: enabled("discord") };
}

export const meta = () => [{ title: t("account.sign_in_to_dashhub") }, { name: "robots", content: "noindex" }];

export default function Login({ loaderData: d }: Route.ComponentProps) {
	const q = `?next=${encodeURIComponent(d.next)}`;
	return (
		<main id="main" className="login-page">
			<div className="login-card">
				<div className="login-deck" aria-hidden="true">
					{KEYS.map((k, i) => (
						<span key={k} style={{ "--i": i } as React.CSSProperties}>
							<Icon name={k} size={26} />
						</span>
					))}
				</div>
				<div className="login-body">
					<h1>{t("account.welcome_in")}</h1>
					<p className="lede">{t("account.like_the_extensions_you_love_talk")}</p>
					{d.error && (
						<div className="banner warn" role="alert">
							<Icon name="alert" />
							<div>
								{t(d.error)}
								{d.banned && (
									<>
										{d.banned.reason && <p>{t("account.reason", d.banned.reason)}</p>}
										<p>
											{rich("account.if_you_think_this_is_a", [
												<a key={0} href={`mailto:${d.banned.contact}`}>
													{d.banned.contact}
												</a>,
											])}
											.
										</p>
									</>
								)}
							</div>
						</div>
					)}
					<div className="login">
						{d.github && (
							<a className="button provider github" href={`/auth/github${q}`} data-track="sign_in_click" data-track-provider="github">
								<Icon name="github" />
								{t("account.continue_with_github")}
							</a>
						)}
						{d.discord && (
							<a className="button provider discord" href={`/auth/discord${q}`} data-track="sign_in_click" data-track-provider="discord">
								<Icon name="discord" />
								{t("account.continue_with_discord")}
							</a>
						)}
						{!d.github && !d.discord && <p className="hint">{t("account.sign_in_isnt_set_up_on")}</p>}
					</div>
					<p className="hint">{rich("account.we_keep_your_user_id_name", [<Link key={0} to="/privacy" />, <Link key={1} to="/terms" />])}.</p>
					<p className="hint">{t("account.you_dont_need_an_account_to")}</p>
				</div>
			</div>
		</main>
	);
}
