import { Link } from "react-router";
import { env } from "../../../server/env";
import { crumbs, seo, webPage } from "../../seo";
import type { Route } from "./+types/terms";

export const UPDATED = "25 December 2026";

export const loader = () => ({ origin: env.publicUrl, operator: env.operator, contact: env.contactEmail, hosting: env.hosting });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const name = "Terms of use";
	const description = "The rules for using the DashHub website and its store, how moderation works and how to report content.";
	return seo({
		title: name,
		description,
		origin,
		path: "/terms",
		jsonLd: [
			webPage(origin, { name, description, path: "/terms" }),
			crumbs(origin, [
				["DashHub", "/"],
				[name, "/terms"],
			]),
		],
	});
}

export function Contact({ email }: { email: string }) {
	return <a href={`mailto:${email}`}>{email}</a>;
}

export default function Terms({ loaderData: d }: Route.ComponentProps) {
	return (
		<main id="main" className="page narrow">
			<h1>Terms of use</h1>
			<p className="hint" style={{ marginTop: 8 }}>
				Last updated {UPDATED}
			</p>
			<article className="prose" style={{ marginTop: 28 }}>
				<p>
					These terms cover this website and its store of extensions, profiles, themes and widgets (the "site"), run by {d.operator} ("we"). By using the site you accept them. If you
					don't accept them, don't use the site. The DashHub apps are open source software under the{" "}
					<a href="https://github.com/alexistb2904/DashHub/blob/main/LICENSE">MIT License</a>, which these terms don't change.
				</p>

				<h2>Who runs the site</h2>
				<p>
					Publisher and publication director: {d.operator}, France. Contact for everyone, including authorities: <Contact email={d.contact} />, in English or French.
				</p>
				{d.hosting && <p>Hosting provider: {d.hosting}</p>}

				<h2>The service</h2>
				<p>
					The site lists extensions, profiles, themes and widgets for DashHub, lets people sign in, like, rate and comment on them, and lets authors publish their own. It's a
					free service run on a best-effort basis. We can change it, pause it or shut it down at any time.
				</p>

				<h2>Your account</h2>
				<ul>
					<li>
						You sign in with a GitHub or Discord account. You must be allowed to use that account and must meet the minimum age to use it in your country, and at least 15. If
						you're under 18, ask a parent or guardian to read these terms with you.
					</li>
					<li>You're responsible for what you do through your account. Tell us if you think someone else is using it.</li>
					<li>Pick a username that doesn't impersonate someone else or a project you don't run.</li>
					<li>You can delete your account at any time from your account page.</li>
					<li>
						We can suspend or delete an account that breaks these terms or the law, or that puts the site or other people at risk. Deleting an account also deletes everything
						it published, its likes, ratings and comments.
					</li>
				</ul>

				<h2>Publishing in the store</h2>
				<ul>
					<li>You can only publish code and content you have the right to publish, under a license that lets people install and use it.</li>
					<li>The description, pictures and video must describe what you publish honestly, including any data it sends outside the PC it runs on.</li>
					<li>
						Nothing you publish may be malicious: no malware, no hidden data collection, no mining, no code that downloads and runs other code without saying so, nothing that
						harms the person who installs it or anyone else.
					</li>
					<li>If what you publish collects personal data, you're responsible for it and must tell people what you do with it.</li>
					<li>
						The first submission of every extension is reviewed before it's published. Later versions, which come from your repository's tags, are published without a new
						review. The HTML code of a widget is reviewed before it is published, and again each time it changes. Profiles, themes and other widgets are published without a review.
					</li>
					<li>We don't have to publish a submission, and we can correct the listing of anything in the store.</li>
					<li>
						You keep all your rights to your code and content. You give us a free, worldwide, non-exclusive license to host, copy, resize, display and distribute the listing,
						the pictures and the files on the site, in the DashHub apps and in announcements about the store, for as long as they're listed, and for a reasonable time after you
						remove them.
					</li>
					<li>
						When you paste a theme or a widget on the site, you also let anyone use, change and share it with DashHub for free, unless its description names another license.
						People who already added it keep their copy.
					</li>
				</ul>

				<h2>Comments, likes and ratings</h2>
				<p>Comments are public. Don't post anything illegal, hateful, harassing, sexual, spam, advertising, or other people's personal data.</p>

				<h2>Moderation</h2>
				<ul>
					<li>
						We can refuse, hide or remove content, pause its downloads, add a notice to it, or suspend an account when it breaks these terms or the law, or puts people at risk.
						We look at the facts, how serious they are and whether it happened before.
					</li>
					<li>
						People make these decisions. The only automatic one pauses an extension's downloads when a different repository appears at its address, until a moderator checks it.
						The site also refuses files it can't read or that are too large.
					</li>
					<li>
						We don't have your email address, so the reason shows on the listing or in its review messages when there is one. If your account is suspended, it shows when you try to
						sign in. If you don't see a reason, for a deleted comment for example, ask us and we'll give it to you, with the rule or the law it's based on.
					</li>
					<li>
						If you disagree, write to <Contact email={d.contact} /> and explain why. A person will look at it again. You can also go to court at any time.
					</li>
				</ul>

				<h2>Installing from the store</h2>
				<p>
					What's in the store is made by its authors, not by us, apart from the extensions included with DashHub. Extensions run on your PC with the same rights as DashHub.
					Profiles and widgets can run actions and code too. A review is a reasonable look at an extension, not a security audit, and it doesn't cover later versions. Read what
					something does before you install it, and install only what you trust. You install it at your own risk.
				</p>

				<h2>Other companies' services</h2>
				<p>
					DashHub and its extensions can connect to services such as Discord, Spotify, Twitch or Steam. Their own terms apply when you use them. DashHub isn't affiliated with these
					companies unless we say so, and their names and logos belong to them. Some features fetch sounds, lyrics or pictures that belong to other people. Keep them for personal
					use unless you have the right to do more, on a stream for example.
				</p>

				<h2>Things you must not do</h2>
				<ul>
					<li>Break the law, or help someone else break it, through the site.</li>
					<li>Try to get into accounts, data or parts of the site you're not allowed to reach, or test the site's security without our written agreement.</li>
					<li>Overload the site, scrape it in a way that slows it down, or inflate downloads, likes, ratings or comments with scripts or fake accounts.</li>
					<li>Use the site to spread malware or to deceive people.</li>
				</ul>

				<h2 id="report">Reporting illegal content</h2>
				<p>
					Anyone can report an extension, a profile, a theme, a widget or a comment by writing to <Contact email={d.contact} />. Give us:
				</p>
				<ul>
					<li>the link to the content,</li>
					<li>why you think it's illegal or breaks these terms,</li>
					<li>your name and email address, unless the report is about child sexual abuse,</li>
					<li>a statement that you believe in good faith that your report is accurate and complete.</li>
				</ul>
				<p>We'll confirm that we got it, look at it promptly, and tell you what we decided and how to contest it.</p>
				<h3>Copyright</h3>
				<p>
					For a copyright report, including under the US Digital Millennium Copyright Act (DMCA), also name the work, give your postal address and phone number, say that you own the
					rights or act for the owner, under penalty of perjury, that you believe in good faith that the use isn't authorized, and sign it (typing your name is enough). We may pass
					your report on to the person who published the content. If your content was removed by mistake, write to the same address with the link and the reason. We suspend accounts
					that infringe repeatedly. Please don't send false reports: you can be held liable for them.
				</p>

				<h2>No warranty</h2>
				<p>
					As far as the law allows, the site, the listings and what's in the store are provided "as is" and "as available", without any warranty of any kind, express or implied, including fitness for a
					particular purpose, availability, accuracy, security or absence of errors. We don't guarantee that something in the store works, is safe, or stays available. If you're a consumer, the guarantees the law
					gives you still apply.
				</p>

				<h2>Liability</h2>
				<p>
					As far as the law allows, we are not liable for any damage that comes from using the site or from installing or using something from the store, including data loss, damage
					to your PC or devices, lost profits or service interruptions. Each author is responsible for what they publish. Nothing in these terms limits liability that can't
					be limited by law, such as for gross negligence or willful misconduct, or your rights as a consumer under the law of the country you live in.
				</p>

				<h2>Changes to these terms</h2>
				<p>
					We can change these terms. The date at the top shows the last change, and the{" "}
					<a href="https://github.com/alexistb2904/DashHub/commits/main/market/app/routes/legal/terms.tsx">history on GitHub</a> shows what changed. For a significant change, we'll
					show a notice on the site before it applies. If you don't agree with the new terms, stop using the site and delete your account.
				</p>

				<h2>Law and disputes</h2>
				<p>
					These terms are governed by French law. If a dispute can't be settled between us, the courts of France have jurisdiction. If you're a consumer, you keep the protection of the
					mandatory laws of the country you live in, and you can go to your local courts when the law gives you that right. If part of these terms isn't valid, the rest still
					applies.
				</p>

				<h2>Contact</h2>
				<p>
					Questions about these terms: <Contact email={d.contact} />. How we handle personal data is described in the <Link to="/privacy">privacy policy</Link>.
				</p>
			</article>
		</main>
	);
}
