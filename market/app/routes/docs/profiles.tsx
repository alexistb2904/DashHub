import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/profiles";

const TITLE = "Profiles in DashHub";
const DESCRIPTION = "Export a DashHub setup, import one from a friend or the website, and share yours. What a profile holds, what the app reviews on import, and the limits.";

const STEPS = [
	{ name: "Download a profile", text: "Open a profile on the website and download its .json file." },
	{ name: "Open Profiles", text: "In the DashHub editor, open Profiles." },
	{ name: "Import it", text: "Click Import and pick the file." },
	{ name: "Check the review", text: "Read the list of what stays switched off, then click Import as a new profile." },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/profiles",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/profiles" }),
			howTo("Import a DashHub profile", STEPS, "PT3M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Profiles", "/docs/profiles"],
			]),
		],
	});
}

export default function ProfilesGuide() {
	return (
		<DocPage
			crumb="Profiles"
			title="Import, export and share profiles"
			lede="A profile is a whole setup: a group of pages with their keys and widgets. Import one made by someone else to start fast, or export yours to back it up or share it."
			toc={[
				["what", "What a profile is"],
				["import", "Import a profile"],
				["review", "What the app reviews"],
				["export", "Export a profile"],
				["share", "Share it on this website"],
				["update", "Update a shared profile"],
				["limits", "Limits"],
			]}
		>
			<h2 id="what">What a profile is</h2>
			<p>
				Every screen shows every page by default. A profile groups some pages, so each screen can show its own set, by hand or when a certain app is in front. An
				exported profile holds those pages with their keys and widgets, and the settings of the profile. It can also carry the sequences and automations the pages use.
			</p>

			<h2 id="import">Import a profile</h2>
			<ol>
				<li>
					Get the file. On the website, open a <Link to="/profiles">profile</Link> and download it. A friend can also send you a .json file.
				</li>
				<li>
					In the editor, open <strong>Profiles</strong>.
				</li>
				<li>
					Click <strong>Import</strong> and pick the file.
				</li>
				<li>Read the review window, then click <strong>Import as a new profile</strong>.</li>
			</ol>
			<p>Your own pages stay as they are. The imported pages are added as a new profile.</p>

			<h2 id="review">What the app reviews</h2>
			<p>
				The review window shows how many pages and items the file has. It also lists <strong>Missing extensions</strong>, the ones the profile needs and you don't have.
				Their items show as unavailable until you add or turn on the extension.
			</p>
			<p>
				Items that can control your PC, your home or your accounts are listed under <strong>Switched off until you check them</strong>. That covers running commands,
				opening apps, typing text, reaching the network, and items that need an extension you don't have. They stay off until you approve them in the profile settings,
				where a notice says <strong>Turned off until you approve them</strong>. Click <strong>Turn them on</strong> once you have looked.
			</p>
			<p>
				Nothing runs during the import. Automations arrive paused. Custom HTML widgets in the file are real code, so look at them before you use the profile, the same way
				you would read a script before running it.
			</p>

			<h2 id="export">Export a profile</h2>
			<ol>
				<li>
					In the editor, open <strong>Profiles</strong> and pick the profile.
				</li>
				<li>
					Click <strong>Export</strong>. You get a .json file.
				</li>
			</ol>
			<p>
				To export all your pages without making a profile first, use <strong>Export every page</strong>. Passwords, tokens and typed texts are left out of the file. Still,
				look through it before you share it, for names or addresses you want to keep private.
			</p>

			<h2 id="share">Share it on this website</h2>
			<p>
				A profile on this website lives in a public GitHub or GitLab repository, and the site lists the files in it. That way you update it by pushing, with no form to
				fill again.
			</p>
			<ol>
				<li>Export your profile, or several, and push the .json files to a public repository.</li>
				<li>
					Go to <Link to="/profiles/submit">the sharing page</Link> and sign in.
				</li>
				<li>Paste the repository link, add a title, a one-line summary and at least one picture. A screenshot of DashHub showing the profile works best.</li>
				<li>Click Share it.</li>
			</ol>
			<p>
				It goes public right away, with no review. The site only checks that the repository is public and holds at least one DashHub profile. Put several files in one
				repository to share a whole setup as one listing. You can add a description, tags and the extensions the profile needs.
			</p>

			<h2 id="update">Update a shared profile</h2>
			<p>
				Push the new files to the repository. The site reads it again about every 30 minutes. A tag such as <code>v1.0.0</code> gives the listing a version number.
				Without a tag, the site reads the default branch. You can edit or delete the listing from your account, and the moderators can remove a listing that breaks the
				rules.
			</p>

			<h2 id="limits">Limits</h2>
			<ul>
				<li>You can share 3 profiles per day. Put the next ones in the same repository.</li>
				<li>The repository must be public, on GitHub or GitLab.</li>
				<li>A title is 2 to 60 characters, a summary 10 to 200, and a description 20,000 at most.</li>
				<li>Up to 8 pictures and 8 tags.</li>
				<li>Pictures must come from GitHub, GitLab, Imgur or Discord, or be uploaded on the form.</li>
				<li>Sharing needs an account. Importing doesn't.</li>
			</ul>
			<p>
				Looking for a single widget or a color theme instead? See the guides for <Link to="/docs/widgets">widgets</Link> and <Link to="/docs/themes">themes</Link>.
			</p>
		</DocPage>
	);
}
