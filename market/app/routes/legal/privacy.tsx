import { useEffect, useState } from "react";
import { Link } from "react-router";
import { env } from "../../../server/env";
import { crumbs, seo, webPage } from "../../seo";
import type { Route } from "./+types/privacy";
import { Contact, UPDATED } from "./terms";

export const loader = () => ({ origin: env.publicUrl, operator: env.operator, contact: env.contactEmail, analytics: !!(env.rybbitHost && env.rybbitSiteId) });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const name = "Privacy policy";
	const description = "What the DashHub website and app do with your data, why, for how long, and your rights under the GDPR and US state laws.";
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

const OPT_OUT = "disable-rybbit";

function AnalyticsChoice() {
	const [state, setState] = useState<"on" | "off" | "browser" | null>(null);
	useEffect(() => {
		try {
			setState(window.__RYBBIT_OPTOUT__ ? "browser" : localStorage.getItem(OPT_OUT) !== null ? "off" : "on");
		} catch {}
	}, []);
	if (!state) return null;
	if (state === "browser") return <p>Your browser asks sites not to track you, so your visits aren't measured.</p>;
	const change = () => {
		if (state === "on") localStorage.setItem(OPT_OUT, "1");
		else localStorage.removeItem(OPT_OUT);
		location.reload();
	};
	return (
		<p>
			{state === "on" ? "Your visits are measured in this browser. " : "Your visits aren't measured in this browser. "}
			<button type="button" className="btn" onClick={change}>
				{state === "on" ? "Stop measuring my visits" : "Measure my visits again"}
			</button>
		</p>
	);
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
					This policy covers this website, its store (extensions, profiles, themes and widgets) and what the DashHub apps send to it. You don't need an account to browse
					the site, download DashHub or install something from the store.
				</p>

				<h2>Who is responsible</h2>
				<p>
					The data controller is {d.operator}, in France. Contact: <Contact email={d.contact} />. There is no data protection officer, so your message goes straight to the
					person who runs the site.
				</p>

				<h2>What we store and why</h2>
				<h3>When you sign in</h3>
				<p>
					You sign in with GitHub or Discord. From that service we receive and keep your account id, your username and the link to your profile picture, plus the link to
					your GitHub profile when you use GitHub. We don't ask for or store your email address, we never see your password, and we don't keep the access token the
					service gives us. We use this to create your account and show your name and picture next to what you publish. Without it, we can't open an account for you. We
					also keep the date you joined, your role on the site and, if your account is suspended, the reason. Legal basis: the contract between us, which the{" "}
					<Link to="/terms">terms of use</Link> form (GDPR article 6(1)(b)).
				</p>
				<p>
					We note when you last used the site while signed in, updated at most every 15 minutes, so the administrators can tell active accounts from abandoned ones. Legal
					basis: our legitimate interest in looking after the accounts (article 6(1)(f)).
				</p>
				<h3>What you publish</h3>
				<p>
					We store the extensions, profiles, themes and widgets you publish (texts, code, pictures, links, and the versions or files read from your repository), your
					likes, your ratings and your comments, each with its date. What you publish and your comments are public, next to your username and picture. Your public page
					shows when you joined. Likes and ratings only show as totals. Legal basis: the contract.
				</p>
				<p>
					Pictures you upload are converted to WebP, which removes details such as the place a photo was taken, and stored on Imgur, or on our own server when Imgur isn't
					available. We keep SVG files on our own server, including copies of the SVG files you link from GitHub, GitLab or Discord. When a new extension or profile goes
					live, its title, description, pictures and your username can be announced on the DashHub Discord server.
				</p>
				<h3>Review and moderation</h3>
				<p>
					When you submit an extension, we keep the messages you and the moderators write about it, and the moderators can add notes only they see. A private Discord
					channel tells the moderators that a submission is waiting, with its title and your username. We also keep a log of moderation and account actions (who
					published, refused, hid, locked, renamed or deleted what, who suspended whom, why and when), with the usernames involved. Legal basis: our legitimate interest
					in running a fair and safe store and being able to explain our decisions (article 6(1)(f)).
				</p>
				<h3>Downloads and request limits</h3>
				<p>
					We count how many times each item is downloaded, per day for extensions. The counters say nothing about who downloaded it. To count a download once and to stop
					abuse, the server holds your IP address in memory for a short time, up to an hour for downloads and up to a day for suggestions, and doesn't write it to the
					database. Legal basis: our legitimate interest in accurate counts and a site that stays up (article 6(1)(f)).
				</p>
				<h3>Suggestions from the app</h3>
				<p>
					When you send a suggestion from DashHub or its Android companion, we receive your message, the app version, your language and a short description of the system:
					its name and version and, on a PC, the kind of package, the processor type, the web engine and, on Linux, the desktop. We don't ask for a name or an account.
					The site stores a private ticket with the conversation, so you can read replies and write back in My feedback on the installation that sent it, along with a hash
					of the key that opens it. A copy of each message you write, without the key, goes to a private Discord channel. Please don't put personal details in it. Legal basis: our legitimate interest in improving
					DashHub (article 6(1)(f)).
				</p>
				<h3>Server logs</h3>
				<p>
					Our server and the hosting around it record technical logs (IP address, date, page, browser) to keep the site running and secure. They are kept for at most 30
					days. Legal basis: our legitimate interest in running a secure service (article 6(1)(f)).
				</p>
				{d.analytics && (
					<>
						<h3>Audience measurement</h3>
						<p>
							We measure visits with Rybbit, an open source analytics tool that runs on our own server. It records the address and title of each page, including the words you
							search for, the site you came from, the links you follow to other sites, your language, your screen size, the type of device, browser and system, an approximate
							location worked out from your IP address, and errors on the page. To tell visitors apart, it turns your IP address and browser details into a code. It also counts
							a few actions: pressing Install or a download button, liking, commenting, playing a video, choosing GitHub or Discord to sign in, sending an extension, and
							searching the catalog.
						</p>
						<p>
							It uses no cookies. We never give it your username or account id, and we don't use it for advertising or combine it with other data. Legal basis: our legitimate
							interest in knowing which pages are useful (article 6(1)(f)). You can object here at any time:
						</p>
						<AnalyticsChoice />
					</>
				)}

				<h2>Cookies and browser storage</h2>
				<p>We only use what the site needs to work, so there is no consent banner.</p>
				<ul>
					<li>
						<code>sid</code>, a cookie that keeps you signed in for 30 days. We store only a hash of it.
					</li>
					<li>
						<code>oauth_state</code> and <code>oauth_next</code>, two cookies that protect the sign-in and remember the page to come back to, for at most 10 minutes.
					</li>
					<li>
						<code>ban_reason</code>, a cookie that shows why an account is suspended when you try to sign in to it, for at most 10 minutes.
					</li>
					<li>
						Your browser's storage keeps the DashHub version you pick on an extension page, the drafts of forms you haven't sent, and your scroll position. None of it is sent
						to us until you send the form.
					</li>
					{d.analytics && (
						<li>
							<code>disable-rybbit</code>, in your browser's storage, only if you turn audience measurement off above. Rybbit's script also writes a random id
							(<code>rybbit-visitor-id</code>) when it loads. We don't use it, it isn't sent, and the site erases it as soon as the page has loaded.
						</li>
					)}
				</ul>
				<p>The live demo keeps the changes you make to it in your browser. YouTube can store data in your browser when you play a video.</p>

				<h2>What the DashHub apps send</h2>
				<p>
					DashHub runs on your own PC and your screens. It has no analytics and no account, and your layouts, keys, activity history and sign-ins stay on your devices. It
					contacts this site in these cases:
				</p>
				<ul>
					<li>when you open the store in the editor or install something from it, with your DashHub version,</li>
					<li>
						at startup and every 15 minutes while it runs, if you installed something from the store: it sends the names and versions of those extensions, themes and widgets
						and your DashHub version, to find updates,
					</li>
					<li>when you send a suggestion or read the replies.</li>
				</ul>
				<p>
					We don't store those lists. DashHub also asks GitHub for new versions of itself, and the extensions you use talk to their own services. The{" "}
					<a href="https://github.com/alexistb2904/DashHub/blob/main/docs/PRIVACY.md">app's privacy page</a> lists what goes where. Extensions made by other people follow their
					author's rules.
				</p>

				<h2>Who else receives data</h2>
				<ul>
					<li>
						<strong>Cloudflare</strong> sits between you and the site to deliver and protect it. All traffic goes through it, including your IP address.
					</li>
					<li>
						<strong>CloudFive</strong>, our hosting provider in France, runs the server that holds the site and its database.
					</li>
					<li>
						<strong>GitHub and Discord</strong> handle the sign-in under their own privacy policies. Discord also receives the announcements, review notices and suggestions
						described above.
					</li>
					<li>
						<strong>Imgur</strong> hosts most of the pictures you upload. We send them without any Imgur account and keep, for each one, the key that deletes it.
					</li>
					<li>
						<strong>Picture hosts.</strong> Pictures in listings load from GitHub, GitLab, Imgur or Discord, and profile pictures from GitHub or Discord. Those services see
						your IP address when your browser loads them.
					</li>
					<li>
						<strong>YouTube</strong> (Google) videos use the privacy-enhanced mode (youtube-nocookie.com). A video loads only when you point at a card that has one or press
						Play. Its thumbnail loads from YouTube's image server.
					</li>
					<li>
						<strong>GitHub and GitLab</strong> deliver the downloads and see your IP address.
					</li>
				</ul>
				<p>
					We don't sell your data, we don't use it for advertising, and we don't give it to anyone else unless the law requires it. We don't make decisions about you by
					automated means alone that have legal or similar effects.
				</p>
				<h3>Transfers outside Europe</h3>
				<p>
					Cloudflare, GitHub, Discord, Imgur and Google are based in the United States, so your data can be processed there. These transfers rely on the EU-US Data Privacy
					Framework when the company is certified under it, and otherwise on the European Commission's standard contractual clauses or another ground the GDPR allows. Write to
					us to know which one applies to a given company.
				</p>

				<h2>How long we keep it</h2>
				<ul>
					<li>Your account, what you publish, likes, ratings and comments: until you delete them or your account.</li>
					<li>Uploaded pictures: until you remove them, delete the listing or delete your account. A picture you never use in a listing is deleted after about a day.</li>
					<li>Sessions: 30 days, or until you sign out.</li>
					<li>Review messages: as long as the extension.</li>
					<li>
						The moderation log: as long as the site runs, because it's our record of past decisions. It keeps your username after you delete your account. You can ask us to
						take it out.
					</li>
					<li>Private feedback tickets and replies: 90 days. The copies on Discord: as long as we keep the private channel they arrive in, or until you ask us to delete yours.</li>
					{d.analytics && <li>Audience measurement: as long as it's useful to compare traffic over time.</li>}
					<li>Server logs: 30 days at most.</li>
					<li>Database backups, if any: deleted data disappears from them within 30 days.</li>
				</ul>

				<h2>Your rights in Europe</h2>
				<p>Under the GDPR (and the equivalent laws of the United Kingdom and Switzerland), you can:</p>
				<ul>
					<li>
						see your data and take it elsewhere: <Link to="/account">Your account</Link>, then Download my data, gives you a JSON file,
					</li>
					<li>correct it: change your username on the same page. Your picture follows your GitHub or Discord picture,</li>
					<li>
						erase it: delete your account from the same page. That removes your account and everything you published right away, apart from the moderation log described above,
					</li>
					<li>object to what we do on the basis of our legitimate interest, or ask us to limit it,</li>
					<li>leave instructions about your data after your death, as French law allows.</li>
				</ul>
				<p>
					For anything the account page doesn't do, or if your account is suspended, write to <Contact email={d.contact} />. It's free and we answer within one month. We may
					ask you to show that the account is yours, for example by writing from it. If you think we handle your data wrongly, you can complain to your data protection
					authority. In France, that's the <a href="https://www.cnil.fr/en">CNIL</a>.
				</p>

				<h2 id="us">California and other US states</h2>
				<p>
					DashHub is a free project run by one person, and we don't believe it is a "business" under the California Consumer Privacy Act (CCPA) or meets the size limits of
					similar state laws. We offer the same rights to everyone anyway. In the last 12 months, we collected:
				</p>
				<ul>
					<li>identifiers: GitHub or Discord account id, username, IP address,</li>
					<li>internet activity: {d.analytics ? "pages viewed, searches and actions on the site, " : ""}server logs, last visit while signed in,</li>
					{d.analytics && <li>approximate location, worked out from the IP address,</li>}
					<li>what you write or upload: listings, pictures, comments, ratings, suggestions.</li>
				</ul>
				<p>
					It comes from you, your browser or app, and GitHub or Discord when you sign in. The sections above say why we use it, who receives it and how long we keep it.{" "}
					<strong>We don't sell personal information or share it for targeted advertising</strong>, and haven't in the last 12 months, including for anyone under 16. We don't use
					sensitive personal information to learn things about you.
				</p>
				<p>
					You can ask to know, get a copy of, correct or delete your personal information, from your account page or by writing to <Contact email={d.contact} />. We check that
					the account is yours, you can use an authorized agent, and we never treat you differently for using these rights. We answer within 45 days. If we refuse, you can
					ask us to look again, and you can contact your state's attorney general.
				</p>
				<p>
					California residents can also ask whether we gave their information to other companies for those companies' direct marketing. We don't.
				</p>
				<h3>Do Not Track and Global Privacy Control</h3>
				<p>
					{d.analytics
						? "When your browser sends either signal, the site turns audience measurement off for you."
						: "The site has no audience measurement, so it works the same with or without these signals."}{" "}
					We don't let advertisers or other companies track you across sites from ours. YouTube follows its own rules when you load a video.
				</p>

				<h2>Children</h2>
				<p>
					The site isn't meant for children, and you must be at least 15 to have an account. We don't knowingly collect data from children under 13. If you think a child gave us
					personal data, write to us and we'll delete it.
				</p>

				<h2>Security</h2>
				<p>
					The site is served over HTTPS only. Session cookies are HTTP-only and only their hash is stored. Text you write is cleaned before it's shown to others. Access to the
					admin pages is limited to moderators and administrators. If a breach puts you at high risk, we'll tell you, and we'll report breaches to the CNIL as the law requires.
				</p>

				<h2>Changes</h2>
				<p>
					We'll update this page when what we collect changes, and change the date at the top. For a significant change, we'll show a notice on the site. Earlier versions are in
					the <a href="https://github.com/alexistb2904/DashHub/commits/main/market/app/routes/legal/privacy.tsx">history on GitHub</a>.
				</p>
			</article>
		</main>
	);
}
