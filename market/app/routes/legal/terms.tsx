import { Link } from "react-router";
import { env } from "../../../server/env";
import { crumbs, seo, webPage } from "../../seo";
import type { Route } from "./+types/terms";

export const UPDATED = "20 December 2026";

export const loader = () => ({ origin: env.publicUrl, operator: env.operator, contact: env.contactEmail });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const name = "Terms of use";
	const description = "The rules for using the DashHub website and its extension marketplace.";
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
	return email ? <a href={`mailto:${email}`}>{email}</a> : <a href="https://github.com/alexistb2904/DashHub/issues">an issue on GitHub</a>;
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
					These terms cover this website and its extension marketplace (the "site"), run by {d.operator} ("we"). By using the site you accept them. If you don't accept
					them, don't use the site. The DashHub app itself is open source software under its own license, which these terms don't change.
				</p>

				<h2>The service</h2>
				<p>
					The site lists extensions for DashHub, lets people sign in, like and comment on them, and lets authors publish their own. It's a free service run on a
					best-effort basis. We can change it, pause it or shut it down at any time, without notice.
				</p>

				<h2>Your account</h2>
				<ul>
					<li>
						You sign in with a GitHub or Discord account. You must be allowed to use that account and must meet the minimum age to use it in your country, and at least
						15.
					</li>
					<li>You're responsible for what happens through your account. Tell us if you think someone else is using it.</li>
					<li>Pick a username that doesn't impersonate someone else or a project you don't run.</li>
					<li>You can delete your account at any time from your account page.</li>
					<li>
						We can suspend or delete any account, at any time, without notice and without giving a reason, in particular when these terms are broken. Deleting an
						account also deletes its extensions, likes, ratings and comments.
					</li>
				</ul>

				<h2>Publishing an extension</h2>
				<ul>
					<li>You can only publish code and content you have the right to publish, under a license that lets people install and use it.</li>
					<li>The description, pictures and video must describe the extension honestly, including any data it sends outside the PC it runs on.</li>
					<li>
						An extension must not be malicious: no malware, no hidden data collection, no mining, no code that downloads and runs other code without saying so, nothing
						that harms the person who installs it or anyone else.
					</li>
					<li>
						The first submission of every extension is reviewed before it's published. Later versions, which come from your repository's tags, are published without a
						new review.
					</li>
					<li>
						We can refuse, hide, edit the listing of, or remove any extension, its versions or its pictures, at any time, without notice and without giving a reason. We
						don't have to publish anything.
					</li>
					<li>
						You keep all your rights to your code and content. You give us a free, worldwide, non-exclusive license to host, copy, display and distribute the listing,
						the pictures and the files of your extension on the site and in the DashHub app, for as long as it's listed, and for a reasonable time after you remove it.
					</li>
				</ul>

				<h2>Comments and likes</h2>
				<p>
					Comments are public. Don't post anything illegal, hateful, harassing, sexual, spam, advertising, or other people's personal data. We can delete any comment at
					any time, without notice.
				</p>

				<h2>Installing extensions</h2>
				<p>
					Extensions are written by their authors, not by us. They run on your PC with the same rights as DashHub. A review is a reasonable look at an extension, not a
					security audit, and it doesn't cover later versions. Read what an extension does before you install it, and install only what you trust. You install extensions
					at your own risk.
				</p>

				<h2>Things you must not do</h2>
				<ul>
					<li>Break the law, or help someone else break it, through the site.</li>
					<li>Try to get into accounts, data or parts of the site you're not allowed to reach, or test the site's security without our written agreement.</li>
					<li>Overload the site, scrape it in a way that slows it down, or inflate downloads, likes, ratings or comments with scripts or fake accounts.</li>
					<li>Use the site to spread malware or to deceive people.</li>
				</ul>

				<h2>Reporting content</h2>
				<p>
					To report an extension, a comment, or content that infringes your rights, write to <Contact email={d.contact} /> with a link to it and the reason. We'll look at
					it and may remove it.
				</p>

				<h2>No warranty</h2>
				<p>
					The site, the listings and the extensions are provided "as is" and "as available", without any warranty of any kind, express or implied, including fitness for a
					particular purpose, availability, accuracy, security or absence of errors. We don't guarantee that an extension works, is safe, or stays available.
				</p>

				<h2>Liability</h2>
				<p>
					As far as the law allows, we are not liable for any damage that comes from using the site or from installing or using an extension, including data loss, damage
					to your PC or devices, lost profits or service interruptions. Each author is responsible for their extension. Nothing in these terms limits liability that can't
					be limited by law, such as for gross negligence or willful misconduct, or your rights as a consumer under the law of the country you live in.
				</p>

				<h2>Changes to these terms</h2>
				<p>
					We can change these terms. The date at the top shows the last change. If you keep using the site after a change, the new terms apply. For a significant change,
					we'll show a notice on the site.
				</p>

				<h2>Law and disputes</h2>
				<p>
					These terms are governed by French law. If a dispute can't be settled between us, the courts of France have jurisdiction, unless the law of your country gives
					you the right to go to your local courts.
				</p>

				<h2>Contact</h2>
				<p>
					Questions about these terms: <Contact email={d.contact} />. How we handle personal data is described in the <Link to="/privacy">privacy policy</Link>.
				</p>
			</article>
		</main>
	);
}
