import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/widgets";

const TITLE = "Copy, paste and share widgets in DashHub";
const DESCRIPTION = "Copy a DashHub widget as code, paste one into another page or another PC, and share it on the website. What the app checks when you paste, and the limits.";

const STEPS = [
	{ name: "Copy the widget", text: "In the editor, right-click the widget and choose Copy widget code." },
	{ name: "Open the page that gets it", text: "Go to the page where you want the widget, on this PC or another." },
	{ name: "Paste it", text: "Right-click an empty spot and choose Paste widget code, then check the summary." },
	{ name: "Add it", text: "Click Add to the page." },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/widgets",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/widgets" }),
			howTo("Copy and paste a widget in DashHub", STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Widgets", "/docs/widgets"],
			]),
		],
	});
}

export default function WidgetsGuide() {
	return (
		<DocPage
			crumb="Widgets"
			title="Copy, paste and share widgets"
			lede="Any widget you built can become a short piece of code. Paste it on another page, send it to a friend, or share it on this website so others can add it in a few clicks."
			toc={[
				["what", "What widget code is"],
				["copy", "Copy a widget"],
				["paste", "Paste a widget"],
				["check", "What DashHub checks"],
				["html", "Custom HTML in shared code"],
				["share", "Share a widget"],
				["install", "Use a widget from the site"],
				["limits", "Limits"],
			]}
		>
			<h2 id="what">What widget code is</h2>
			<p>
				Widget code is a short text that describes one widget: its type and every setting, including its <strong>Conditional display</strong> and its{" "}
				<strong>Conditional appearance</strong> rules. It starts with <code>{'{ "dashhub_widget": 1'}</code>. Nothing private is meant to be in it: passwords, tokens
				and typed texts are left out when you copy.
			</p>

			<h2 id="copy">Copy a widget</h2>
			<ol>
				<li>In the editor, right-click the widget.</li>
				<li>
					Choose <strong>Copy widget code</strong>.
				</li>
			</ol>
			<p>
				The code is now in your clipboard. If your browser refuses the clipboard, the widget is still copied inside the editor, and you can paste it on any page with{" "}
				<kbd>Ctrl</kbd>+<kbd>V</kbd>.
			</p>

			<h2 id="paste">Paste a widget</h2>
			<p>Use any of these:</p>
			<ul>
				<li>
					Right-click an empty spot of the page and choose <strong>Paste widget code…</strong>. The widget lands where you clicked.
				</li>
				<li>
					Open the library, go to <strong>Essentials</strong> and click <strong>Widget from code</strong>.
				</li>
				<li>
					Press <kbd>Ctrl</kbd>+<kbd>V</kbd> to paste a widget you copied in the editor.
				</li>
			</ul>
			<p>
				The paste window fills itself if your clipboard holds widget code. Otherwise paste it in the box. When the summary looks right, click{" "}
				<strong>Add to the page</strong>.
			</p>

			<h2 id="check">What DashHub checks</h2>
			<p>Pasting never runs anything. DashHub reads the code first and shows you a summary:</p>
			<ul>
				<li>
					<strong>What it runs</strong> lists the actions the widget can trigger.
				</li>
				<li>
					<strong>Switched off until you check them</strong> lists actions that can change your PC, such as running a command, opening an app, typing text, waking a
					device, controlling your home or calling an API. They are added switched off. Open the widget's actions, look at them, then click <strong>Allow</strong>.
				</li>
				<li>
					<strong>Missing extensions</strong> lists the extensions the widget needs and you don't have, with a button to open the store.
				</li>
			</ul>
			<p>
				Colors are cleaned too. A color that tries to load something from the internet is dropped. Sizes are kept between 1 and 24 cells. The position and the
				original ids are dropped, so the widget never replaces one that is already there.
			</p>

			<h2 id="html">Custom HTML in shared code</h2>
			<p>
				A <Link to="/docs/custom-html">Custom HTML widget</Link> is real code, so one that comes from shared code gets extra care. Before you add it, DashHub runs it
				for a few seconds in a hidden frame with no network at all and notes every address it tries to reach, even one hidden in its code. The window lists those
				addresses with the ones written in plain sight. The guide also shows how the code can <Link to="/docs/custom-html#manifest">declare its actions and settings</Link>.
			</p>
			<ul>
				<li>No address: the widget is added with no address approved.</li>
				<li>
					Some addresses: they belong to whoever made the widget, not to DashHub. Click <strong>Trust and add</strong> only if you trust them. The browser then
					lets it make requests to those sites only, so a request to another address is still blocked. WebRTC stays off too, unless the widget{" "}
					<Link to="/docs/custom-html#permissions">asks for it</Link> and you allow it in the editor. Check the variables it reads as well.
				</li>
				<li>
					If the widget tries a new address once it is on your screen, select it in the editor: the side panel lists what was blocked, and{" "}
					<strong>Allow them</strong> adds those sites after you confirm.
				</li>
			</ul>

			<h2 id="share">Share a widget</h2>
			<ol>
				<li>
					Copy the widget code as above, or save it in a .json file.
				</li>
				<li>
					Go to <Link to="/share?kind=widget">the sharing page</Link> and sign in.
				</li>
				<li>Paste the code or pick the file, add a title and a one-line summary, then click Share it. Add a screenshot if you can, it becomes the cover.</li>
			</ol>
			<p>
				It goes public right away, unless it runs its own HTML code: a moderator checks that code first, and again each time you change it. You can edit or delete it at any time, and people who already added it keep their copy. The moderators can turn
				off a listing that breaks the rules. Before sharing, read the code and remove any private text, such as an address or a name.
			</p>

			<h2 id="install">Use a widget from the site</h2>
			<ol>
				<li>
					Open the <Link to="/widgets">widget catalog</Link> and click a widget.
				</li>
				<li>
					The page shows a preview, and <strong>What it runs</strong> lists its HTML and its actions. Read that list first.
				</li>
				<li>Click <strong>Copy code</strong>, or <strong>Download .json</strong>.</li>
				<li>Paste it in the editor as described above.</li>
			</ol>

			<h2 id="limits">Limits</h2>
			<ul>
				<li>Widget code is 256 KB at most. Link big pictures instead of putting them in the code.</li>
				<li>A dial can't be copied as code.</li>
				<li>A code made for a newer DashHub asks you to update the app first.</li>
				<li>A widget from an extension needs that extension installed. The code lists it.</li>
				<li>You can share 10 themes and widgets per day.</li>
				<li>Sharing needs an account. Pasting in the app doesn't.</li>
			</ul>
			<p>
				Still stuck? Look at the <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>.
			</p>
		</DocPage>
	);
}
