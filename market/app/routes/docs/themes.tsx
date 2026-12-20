import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/themes";

const TITLE = "Themes in DashHub";
const DESCRIPTION = "Change the colors, font and corners of your DashHub screens and editor with a theme. Pick one, make your own, import one, and share it with others.";

const STEPS = [
	{ name: "Open the theme picker", text: "In the editor top bar, click the Theme button, the one with a palette icon." },
	{ name: "Pick a theme", text: "Click a theme in the list. Your screens and the editor change right away." },
	{ name: "Go back if you don't like it", text: "Click Back to followed by the name of your previous theme." },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/themes",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/themes" }),
			howTo("Change the theme of your DashHub screens", STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Themes", "/docs/themes"],
			]),
		],
	});
}

export default function ThemesGuide() {
	return (
		<DocPage
			crumb="Themes"
			title="Change the look with a theme"
			lede="A theme sets the colors, the font and the shape of the corners of your whole dashboard. Switch to a ready-made one in two clicks, make your own, or share yours with other people."
			toc={[
				["what", "What a theme changes"],
				["pick", "Pick a theme"],
				["make", "Make or edit your own"],
				["fonts", "Fonts"],
				["share", "Share a theme"],
				["install", "Get a theme from the community"],
				["auto", "Let DashHub choose for you"],
				["widget", "Change one widget only"],
				["css", "Custom CSS"],
				["limits", "Limits"],
			]}
		>
			<h2 id="what">What a theme changes</h2>
			<p>A theme holds:</p>
			<ul>
				<li>the colors for dark mode and for light mode</li>
				<li>the accent color, which buttons use when they are on</li>
				<li>the font</li>
				<li>the roundness of the corners</li>
				<li>the opacity and the blur of the tiles</li>
				<li>an accent for the editor, if you want it to differ from your screens</li>
				<li>custom CSS for your screens, if the author wrote some</li>
			</ul>
			<p>It changes your screens and the editor too. DashHub comes with six themes: DashHub, Ink, Moss, Paper, Terminal and Glass.</p>

			<h2 id="pick">Pick a theme</h2>
			<ol>
				<li>
					In the editor top bar, click the <strong>Theme</strong> button, the one with a palette icon.
				</li>
				<li>Click a theme in the list. Your screens change right away.</li>
				<li>
					To undo, click <strong>Back to</strong> followed by the name of the previous theme, at the top of the list.
				</li>
			</ol>
			<p>
				You can also go to <strong>Settings</strong>, then <strong>Appearance</strong>, then <strong>Theme</strong>. It has the same list, plus the buttons to edit,
				create, import and open the store.
			</p>
			<p>
				Every theme has a dark and a light version. Under <strong>Light or dark</strong>, choose the one your screens show, or let it follow the computer or the time of
				day.
			</p>

			<h2 id="make">Make or edit your own</h2>
			<ol>
				<li>
					Click the <strong>Theme</strong> button, then <strong>Customize</strong>. In <strong>Settings</strong>, use <strong>Create a theme</strong> instead.
				</li>
				<li>
					Change the colors, the font, the <strong>Corners</strong>, the <strong>Tile opacity</strong> and the <strong>Blur</strong>. Your screens update as you go.
				</li>
				<li>
					Click <strong>Done</strong>.
				</li>
			</ol>
			<p>
				The six included themes can't be changed. Customizing one makes a copy that is yours. To act on a theme of your own, right-click it and choose{" "}
				<strong>Edit</strong>, <strong>Export</strong> or <strong>Remove</strong>.
			</p>
			<p>
				Tile opacity and blur only show over a background photo. Blur can slow down small devices such as a Nest Hub, so leave it off there.
			</p>

			<h2 id="fonts">Fonts</h2>
			<p>
				Under <strong>Font</strong>, pick one from the list, one that is installed on this PC, or click <strong>Upload a font file</strong> to use a WOFF2, WOFF, TTF or
				OTF file of 5 MB at most.
			</p>
			<p>
				An exported theme only names its font. It never contains the font file, because most fonts have a licence that doesn't allow giving them away. If you import a
				theme and your PC lacks its font, DashHub says so and asks you to cancel or to continue with the standard font. To get the real look, install the font, then
				import the theme again.
			</p>

			<h2 id="share">Share a theme</h2>
			<ol>
				<li>
					In <strong>Settings</strong>, <strong>Appearance</strong>, right-click your theme and choose <strong>Export</strong>. You get a .json file.
				</li>
				<li>
					Go to <Link to="/share?kind=theme">the sharing page</Link> and sign in.
				</li>
				<li>Paste the code or pick the file, add a title and a one-line summary, then click Share it.</li>
			</ol>
			<p>
				The theme is public right away, with no review. You can edit or delete your listing at any time, and people who already installed it keep their copy. The
				moderators can turn off a listing that breaks the rules. You can share 10 themes and widgets per day.
			</p>
			<p>To send a theme to a friend without the site, send them the .json file. They click <strong>Import a theme</strong> in the same place.</p>

			<h2 id="install">Get a theme from the community</h2>
			<ol>
				<li>
					Click the <strong>Theme</strong> button, then <strong>More themes</strong>. You can also open <strong>Extensions</strong> in the editor and switch from{" "}
					<strong>Extensions</strong> to <strong>Themes</strong>.
				</li>
				<li>
					The list has <strong>Included</strong>, <strong>Your themes</strong> and <strong>From the community</strong>. The last one shows the themes shared on{" "}
					<Link to="/themes">this website</Link>.
				</li>
				<li>Click a community theme. It installs and applies in one step.</li>
			</ol>
			<p>The community list needs an internet connection.</p>

			<h2 id="auto">Let DashHub choose for you</h2>
			<ul>
				<li>
					<strong>Accent follows</strong> in <strong>Settings</strong>, <strong>Appearance</strong> takes the accent from your background photo or from the cover of the
					music playing.
				</li>
				<li>
					An automation can run the <strong>Switch theme</strong> action. For example, use a game theme while a game runs, then go back when it closes.
				</li>
			</ul>

			<h2 id="widget">Change one widget only</h2>
			<p>
				Each widget has an <strong>Appearance</strong> section with its own color, opacity and corners. Click <strong>Use the theme's style</strong> to drop your changes
				and follow the theme again.
			</p>

			<h2 id="css">Custom CSS</h2>
			<p>
				For people who write CSS. Under <strong>Advanced</strong> in <strong>Appearance</strong>, turn on <strong>Use this CSS on my screens</strong> and write your
				rules. It applies to your screens only, never to the editor.
			</p>
			<p>
				The names you can style are in <a href="https://github.com/alexistb2904/DashHub/blob/main/web/src/styles/deck.css">the screens' stylesheet</a>. If a rule breaks
				a screen, add <code>?safe</code> to the end of the screen's address to load it without your CSS, then fix or turn off the switch.
			</p>
			<p>
				A theme can carry its own CSS too, and it travels with the theme when you share it. Links to other websites are removed from it. When you apply a theme with CSS
				and you already wrote yours, DashHub asks first: <strong>Keep mine</strong> applies the theme without its CSS, <strong>Use the theme's CSS</strong> replaces
				yours. Theme CSS changes the screens only, so a broken rule can't lock you out of the editor.
			</p>

			<h2 id="limits">Limits</h2>
			<ul>
				<li>A theme file is 64 KB at most in the app. The site accepts code up to 256 KB.</li>
				<li>A theme holds colors, a font name, corners, opacity, blur and CSS. It can't hold images or font files.</li>
				<li>Colors are written like #4f7fe0. A theme with a different color format is refused.</li>
				<li>A theme needs a name and an accent color.</li>
				<li>A theme made for a newer DashHub asks you to update the app first.</li>
				<li>You can share 10 themes and widgets per day.</li>
			</ul>
			<p>
				Still stuck? Look at the <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>.
			</p>
		</DocPage>
	);
}
