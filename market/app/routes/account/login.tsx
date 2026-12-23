import { Link, redirect } from "react-router";
import { enabled, getUser, readCookie, safeNext } from "../../../server/auth";
import { env } from "../../../server/env";
import { Icon, type IconName } from "../../components/Icon";
import type { Route } from "./+types/login";

const ERRORS: Record<string, string> = {
	state: "The sign-in took too long or was opened in another tab. Try again.",
	failed: "The sign-in didn't go through. Try again, or use the other service.",
	banned: "This account has been suspended.",
};

const KEYS: IconName[] = ["broadcast", "music", "chatsmile", "house", "robot", "gamepad", "computer", "sparkle", "heart"];

export async function loader({ request }: Route.LoaderArgs) {
	const sp = new URL(request.url).searchParams;
	const next = safeNext(sp.get("next"));
	if (await getUser(request)) throw redirect(next);
	const banned = sp.get("error") === "banned" ? { reason: readCookie(request, "ban_reason"), contact: env.contactEmail } : null;
	return { next, banned, error: ERRORS[sp.get("error") ?? ""] ?? null, github: enabled("github"), discord: enabled("discord") };
}

export const meta = () => [{ title: "Sign in to DashHub" }, { name: "robots", content: "noindex" }];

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
					<h1>Welcome in</h1>
					<p className="lede">Like the extensions you love, talk with their makers and publish your own. Your GitHub or Discord account is all it takes.</p>
					{d.error && (
						<div className="banner warn" role="alert">
							<Icon name="alert" />
							<div>
								{d.error}
								{d.banned && (
									<>
										{d.banned.reason && <p>Reason: {d.banned.reason}</p>}
										<p>
											If you think this is a mistake, write to <a href={`mailto:${d.banned.contact}`}>{d.banned.contact}</a>.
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
								Continue with GitHub
							</a>
						)}
						{d.discord && (
							<a className="button provider discord" href={`/auth/discord${q}`} data-track="sign_in_click" data-track-provider="discord">
								<Icon name="discord" />
								Continue with Discord
							</a>
						)}
						{!d.github && !d.discord && <p className="hint">Sign-in isn't set up on this server yet.</p>}
					</div>
					<p className="hint">
						We keep your user id, name, profile picture and, for GitHub, the link to your profile. We don't get your email address. Read the <Link to="/privacy">privacy policy</Link> and the{" "}
						<Link to="/terms">terms of use</Link>.
					</p>
					<p className="hint">You don't need an account to download DashHub or install extensions.</p>
				</div>
			</div>
		</main>
	);
}
