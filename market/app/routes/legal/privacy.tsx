import { Link } from "react-router";
import { env } from "../../../server/env";
import { crumbs, seo, webPage } from "../../seo";
import type { Route } from "./+types/privacy";
import { Contact, UPDATED } from "./terms";

export const loader = () => ({ origin: env.publicUrl, operator: env.operator, contact: env.contactEmail, analytics: !!(env.rybbitHost && env.rybbitSiteId) });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const name = "Privacy policy";
	const description = "What the DashHub website stores about you, why, for how long, and how to download or delete it.";
	return seo({
		title: name,
		description,
		origin,
		path: "/privacy",
		jsonLd: [
			webPage(origin, { name, description, path: "/privacy" }),
			crumbs(origin, [
				["DashHub", "/"],
				[name, "/privacy"],
			]),
		],
	});
}

export default function Privacy({ loaderData: d }: Route.ComponentProps) {
	return (
		<main id="main" className="page narrow">
			<h1>Privacy policy</h1>
			<p className="hint" style={{ marginTop: 8 }}>
				Last updated {UPDATED}
			</p>
			<article className="prose" style={{ marginTop: 28 }}>
				<p>
					This policy covers this website and its extension marketplace. The DashHub app runs on your own PC. When you install an extension from the marketplace, it asks
					this site for that extension and sends your DashHub version, nothing else.
				</p>

				<h2>Who is responsible</h2>
				<p>
					The data controller is {d.operator}. Contact: <Contact email={d.contact} />.
				</p>

				<h2>What we store and why</h2>
				<h3>When you sign in</h3>
				<p>
					You sign in with GitHub or Discord. From that service we receive and keep your account id, your username and the link to your profile picture, plus the link to
					your GitHub profile when you use GitHub. We don't receive your email address or your password, and we don't keep the access token the service gives us. We use
					this to create your account and show your name and picture next to what you publish. We also note when you last used the site while signed in, rounded to 15
					minutes, so the moderators can tell active accounts from abandoned ones. Legal basis: the contract between us, which these terms of use form (GDPR article
					6(1)(b)).
				</p>
				<h3>What you publish</h3>
				<p>
					Your extensions (texts, picture links, video link, repository link, versions read from the repository), your likes, your ratings and your comments, each with its date. Your
					extensions and comments are public, your likes are counted publicly, and your ratings count toward the public average. Pictures and logos you upload through the site are converted to WebP and stored on Imgur
					(see Third parties), or on our own server when Imgur refuses them. We keep SVG files on our own server, along with SVG files linked from GitHub, GitLab or
					Discord. We delete them when you remove them, delete the
					extension or delete your account. Legal basis: the contract.
				</p>
				<h3>Review and moderation</h3>
				<p>
					When you submit an extension, we keep the messages you and the moderators write about it, and the moderators can add notes only they see. We also keep a log of
					moderation actions (who published, refused, hid, locked or deleted what, who suspended whom, and when), with the usernames involved. The log is how we stay
					accountable for those decisions. Legal basis: our legitimate interest in running a fair and safe marketplace (article 6(1)(f)).
				</p>
				<h3>Your session</h3>
				<p>
					One cookie, <code>sid</code>, keeps you signed in for 30 days. We store only a hash of it. During sign-in, two short cookies (<code>oauth_state</code> and{" "}
					<code>oauth_next</code>) protect the sign-in and remember the page to come back to, for at most 10 minutes. These cookies are needed for the site to work, so
					they don't need your consent. The site also remembers the DashHub version you pick on an extension page in your browser's local storage. That value never leaves
					your browser.
				</p>
				<h3>Downloads</h3>
				<p>We count how many times each extension is downloaded. The counter is a number per extension, with nothing about who downloaded it.</p>
				<h3>Suggestions from the app</h3>
				<p>
					When you send a suggestion from DashHub or its Android companion, the app sends your message, app version, language and a short description of the system.
					It carries no name or account. The site stores a private ticket so replies can appear in My feedback on the installation that sent it. We store a hash of the
					access key, and the private Discord notification doesn't include the key. We use your IP address for up to a day to limit submissions, and don't store it with
					the ticket. Legal basis: our legitimate interest in improving DashHub (article 6(1)(f)).
				</p>
				<h3>Server logs</h3>
				<p>
					Like any web server, ours and the hosting around it record technical logs (IP address, date, page, browser) to keep the site running and secure. They are kept
					for at most 30 days. Legal basis: our legitimate interest in running a secure service (article 6(1)(f)).
				</p>
				{d.analytics && (
					<>
						<h3>Audience measurement</h3>
						<p>
							We measure visits with Rybbit, a privacy-friendly analytics tool that runs on our own server. It uses no cookies and doesn't build a profile of you. It
							records the page, the referring site, the country, and the type of device and browser, and counts unique visitors with a value that changes every day
							and can't identify you. It also counts a few actions, so we can see which parts of the site work: pressing Install or downloading a version, liking,
							commenting, playing a video, choosing GitHub or Discord to sign in, sending an extension, and searching the catalog (with the words searched, cut to 60
							characters). None of this is tied to your account. Legal basis: our legitimate interest in knowing which pages are useful.
						</p>
					</>
				)}

				<h2>Third parties</h2>
				<ul>
					<li>
						<strong>GitHub and Discord</strong> handle the sign-in under their own privacy policies.
					</li>
					<li>
						<strong>Discord</strong> also stores the suggestions you send from the app, in a private channel only we read.
					</li>
					<li>
						<strong>Pictures</strong> in listings load from GitHub, GitLab, Imgur or Discord, and profile pictures from GitHub or Discord. Those services see your IP
						address when your browser loads them. We ask browsers not to send them the page you were on.
					</li>
					<li>
						<strong>Imgur</strong> hosts most of the pictures and logos you upload. We send them without any Imgur account and keep, for each one, the key that deletes it. When
						you remove a picture, delete the extension or delete your account, we delete the picture from Imgur too.
					</li>
					<li>
						<strong>YouTube</strong> videos use YouTube's privacy-enhanced mode (youtube-nocookie.com). A video loads only when you point at a card that has one or
						press Play, and its thumbnail loads from YouTube's image server.
					</li>
					<li>
						<strong>Downloads</strong> come straight from GitHub or GitLab, which see your IP address.
					</li>
				</ul>
				<p>We don't sell your data, we don't use it for advertising, and we don't share it with anyone else unless the law requires it.</p>

				<h2>How long we keep it</h2>
				<ul>
					<li>Your account, extensions, likes, ratings and comments: until you delete them or your account.</li>
					<li>Sessions: 30 days, or until you sign out.</li>
					<li>Review messages: as long as the extension. The moderation log: as long as the site runs.</li>
					<li>Private feedback tickets and replies: 90 days. Suggestions sent to Discord: as long as we keep the private channel they arrive in.</li>
					<li>Server logs: 30 days at most.</li>
					<li>Database backups, if any: deleted data disappears from them within 30 days.</li>
				</ul>

				<h2>Your rights</h2>
				<p>Under the GDPR and similar laws, you can:</p>
				<ul>
					<li>
						see and download your data: <Link to="/account">Your account</Link>, then Download my data,
					</li>
					<li>change your username on the same page. Your picture follows your GitHub or Discord picture,</li>
					<li>delete your account and everything attached to it, right away, from the same page,</li>
					<li>object to a processing, ask for it to be limited, or ask any question, by writing to the contact above.</li>
				</ul>
				<p>
					We answer within one month. If you think we handle your data wrongly, you can complain to your data protection authority. In France, that's the CNIL (cnil.fr).
				</p>

				<h2>Security</h2>
				<p>
					The site is served over HTTPS only. Session cookies are HTTP-only and only their hash is stored. Text you write is cleaned before it's shown to others. Access
					to the admin pages is limited to moderators.
				</p>

				<h2>Changes</h2>
				<p>We'll update this page when what we collect changes, and change the date at the top.</p>
			</article>
		</main>
	);
}
