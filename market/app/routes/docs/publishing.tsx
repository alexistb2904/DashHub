import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage } from "../../components/DocPage";
import { Icon } from "../../components/Icon";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/publishing";

export const loader = () => ({ origin: env.publicUrl });

const TITLE = "Publish a DashHub extension";
const DESCRIPTION =
	"How to publish a DashHub extension: put the plugin in a public GitHub or GitLab repository, add dashhub.json, push a version tag, and submit it once for review.";

const STEPS = [
	{ name: "Put the plugin in a public repository", text: "The root of a public GitHub or GitLab repository is the plugin folder, with plugin.py at the top." },
	{ name: "Add dashhub.json", text: 'Next to plugin.py, add {"id": "<plugin id>", "dashhub": "<oldest DashHub version it runs on>"}.' },
	{ name: "Push a version tag", text: "Push a tag such as v1.0.0. Every tag that holds a valid dashhub.json becomes a version." },
	{ name: "Submit it", text: "Sign in with GitHub or Discord, fill in the submission form, and wait for a moderator to publish it." },
];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/publishing",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/publishing" }),
			howTo(TITLE, STEPS),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Publish an extension", "/publishing"],
			]),
		],
	});
}

export default function Publishing() {
	return (
		<DocPage
			crumb="Publish an extension"
			title="Publish an extension"
			lede="An extension is a folder with a Python file, and widgets if you want them. You keep the code in your own repository. This site reads its tags and lists each one as a version people can install."
			toc={[
				["write", "Write the plugin"],
				["repository", "Put it in a public repository"],
				["manifest", "Add dashhub.json"],
				["tags", "Push a tag for each version"],
				["submit", "Submit it once"],
				["review", "What the review looks at"],
				["install", "How people install it"],
			]}
			actions={
				<Link className="btn primary" to="/submit">
					Submit an extension
				</Link>
			}
		>
					<h2 id="write">1. Write the plugin</h2>
					<p>
						Start from the template in the DashHub repository and follow the{" "}
						<a href="https://github.com/alexistb2904/DashHub/blob/main/docs/PLUGINS.md">plugin guide</a>. The{" "}
						<a href="https://github.com/alexistb2904/DashHub/blob/main/docs/PLUGIN_API.md">API reference</a> lists everything a plugin can use. While you work on it,
						keep the folder in DashHub's <code>extensions</code> folder and restart DashHub after each change to the Python code.
					</p>

					<h2 id="repository">2. Put it in a public repository</h2>
					<p>Use GitHub or GitLab. The root of the repository is the plugin folder itself:</p>
					<DocCodeBlock>{`my_extension/          the repository
  plugin.py            required
  dashhub.json         required
  locales/en.json      required
  locales/fr.json
  widget.js
  widget.css
  README.md`}</DocCodeBlock>
					<p>
						The folder name on people's PCs is the name you pick here, so the plugin's <code>id</code>, the name in <code>dashhub.json</code> and the name on this site
						are the same word: lowercase letters, digits and <code>_</code>, starting with a letter.
					</p>

					<h2 id="manifest">3. Add dashhub.json</h2>
					<DocCodeBlock>{`{
  "id": "my_extension",
  "dashhub": "0.2.8"
}`}</DocCodeBlock>
					<p>
						<code>dashhub</code> is the oldest DashHub version this release runs on, usually the one you built and tested it with. People on an older DashHub are
						offered your previous release instead, both on install and as an update. So if version 1.1 uses something new in DashHub 0.2.9, set it to{" "}
						<code>0.2.9</code> and people on 0.2.8 keep version 1.0. When a later DashHub version changes the extension API, the site also uses this field to warn
						people who are about to install a version that won't run on their DashHub, and points them at the version that will.
					</p>

					<h2 id="tags">4. Push a tag for each version</h2>
					<p>Versions come from Git tags. A tag becomes a version on this site when:</p>
					<ul>
						<li>
							its name looks like a version number: <code>v1.0.0</code>, <code>1.2.3</code> or <code>v2.0.0-beta.1</code>,
						</li>
						<li>
							the tagged commit has a <code>dashhub.json</code> at the root, with the right <code>id</code> and a DashHub version in <code>dashhub</code>.
						</li>
					</ul>
					<DocCodeBlock>{`git tag v1.0.0
git push origin v1.0.0`}</DocCodeBlock>
					<p className="note">
						<Icon name="tag" size={18} />
						<span>
							<strong>A version can't change once the site has seen it.</strong> It stays on the commit its tag pointed at, so moving the tag or force-pushing
							over it does nothing. To ship a fix, a new file or new dependencies, push a new tag such as <code>v1.0.1</code>.
						</span>
					</p>
					<p>
						Release notes are optional. Create a release for the tag on GitHub or GitLab, and its text appears under that version, in Markdown. Tags that don't qualify
						are listed on your extension page with the reason, so you can fix them. Deleting a tag removes the version. Changing the repository of a published extension sends
						it back to review.
					</p>
					<p>
						The site checks every repository about every 30 minutes. Right after you push, press <strong>Check for new versions</strong> on your extension page.
					</p>

					<h2 id="submit">5. Submit it once</h2>
					<p>
						<Link to="/login?next=/submit">Sign in</Link> with GitHub or Discord, then fill in the <Link to="/submit">submission form</Link>: the name, a title, one
						sentence that says what it does, a longer description in Markdown, a logo, pictures and a YouTube video. Upload the logo and pictures from your computer or
						paste links to them. A square SVG logo, or a square picture of at least 256 pixels, looks best. SVG files are cleaned of scripts and links before the site
						shows them. If it needs another extension (a library, for example) or an app such as OBS, add them under Dependencies with a link, so people know what to
						install first. The form checks that the latest tag is valid before it lets you send.
					</p>
					<p>
						A moderator then looks at the first submission. If something needs fixing, they ask for changes and you'll find their message on the extension's edit page.
						Reply there, fix what they asked, then save to send it back for review. Once it's published, new tags appear on their own without another review. You can
						edit the text, pictures and video at any time, unless a moderator has locked the listing.
					</p>

					<h2 id="review">What the review looks at</h2>
					<ul>
						<li>The extension does what the description says.</li>
						<li>It doesn't send data anywhere the description doesn't mention.</li>
						<li>It doesn't download and run code from elsewhere at run time.</li>
						<li>
							The text and pictures follow the <Link to="/terms">terms of use</Link>.
						</li>
					</ul>
					<p>
						A review is a reasonable look at the code, not a security audit. Extensions run on people's PCs with the same rights as DashHub, so write them the way you'd
						want someone else's code to run on yours.
					</p>

					<h2 id="install">How people install it</h2>
					<p>
						The Install button on your page opens DashHub through a <code>dashhub://install/my_extension</code> link. DashHub shows what it's about to install, warns
						when the latest version doesn't fit the DashHub they run, and downloads the tag as a zip from GitHub or GitLab. People can also type the name in the editor
						under <strong>Extensions</strong>, <strong>Get from the marketplace</strong>, or download the zip from your page.
					</p>
					<p>
						The DashHub app and other tools can read the catalog as JSON at <code>/api/v1/extensions</code> and <code>/api/v1/extensions/my_extension</code>.
					</p>
		</DocPage>
	);
}
