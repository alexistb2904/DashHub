import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocPage } from "../../components/DocPage";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/discord";

const PORTAL = "https://discord.com/developers/applications";

const TITLE = "Link Discord to DashHub, step by step";
const DESCRIPTION = "Create the small Discord app DashHub needs to show your voice channel, mute your mic and read channels. Free, about two minutes, no code.";

const STEPS = [
	{ name: "Open the Discord developer portal", text: "Go to discord.com/developers/applications and sign in with your usual Discord account." },
	{ name: "Create the app", text: "Click New Application, name it DashHub, tick the box to accept the terms and click Create." },
	{ name: "Add the redirect", text: "Click OAuth2 in the menu on the left. Under Redirects, click Add Redirect, type http://localhost and click Save Changes." },
	{ name: "Turn on Public Client", text: "Still in OAuth2, turn on Public Client and click Save Changes, so Discord doesn't ask you to approve DashHub again every week. DashHub doesn't need the Client Secret." },
	{ name: "Copy the Client ID", text: "On the same page, under Client ID, click Copy and paste it in DashHub." },
	{ name: "Authorize DashHub", text: "Save in DashHub. Discord opens a window on your PC and asks whether DashHub can connect. Click Authorize." },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/discord",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/discord" }),
			howTo("Link Discord to DashHub", STEPS, "PT2M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["Link Discord", "/docs/discord"],
			]),
		],
	});
}

export default function DiscordGuide() {
	return (
		<DocPage
			crumb="Link Discord"
			title="Link Discord"
			lede="Discord wants you to create a small app of your own before DashHub can connect. It sounds technical, but you only click and paste. There is no code, nothing to pay, and you do it once, in about two minutes."
			toc={[
				["before", "Before you start"],
				["steps", "The steps"],
				["can", "What you can do"],
				["again", "When Discord asks again"],
				["trouble", "If something goes wrong"],
				["privacy", "What stays on your PC"],
			]}
			actions={
				<a className="btn primary" href={PORTAL}>
					Open the developer portal
				</a>
			}
		>
					<h2 id="before">Before you start</h2>
					<ul>
						<li>Open the Discord app on the PC that runs DashHub, and make sure you're signed in. The browser version of Discord won't do.</li>
						<li>
							The developer portal is only in English, so the buttons below keep their English names. You'll paste one code into DashHub: in the setup assistant, or
							later in the editor under <strong>Extensions → Discord</strong>.
						</li>
					</ul>

					<h2 id="steps">The steps</h2>
					<ol>
						<li>
							Open the <a href={PORTAL}>Discord developer portal</a> and sign in with your usual Discord account.
						</li>
						<li>
							Click <strong>New Application</strong> in the top right. Type <code>DashHub</code> as the name, tick the box to accept the terms, then click{" "}
							<strong>Create</strong>.
						</li>
						<li>
							In the menu on the left, click <strong>OAuth2</strong>.
						</li>
						<li>
							Scroll to <strong>Redirects</strong> and click <strong>Add Redirect</strong>. Type <code>http://localhost</code> in the box, then click{" "}
							<strong>Save Changes</strong> in the bar that shows up at the bottom of the page.
						</li>
						<li>
							Still in <strong>OAuth2</strong>, turn on <strong>Public Client</strong> and click <strong>Save Changes</strong>. Without it, Discord asks you to approve
							DashHub again about once a week. Leave the <strong>Client Secret</strong> as it is, DashHub doesn't need it.
						</li>
						<li>
							Back at the top of the same page, under <strong>Client ID</strong>, click <strong>Copy</strong>. Paste it in DashHub, in the{" "}
							<em>Application ID (Client ID)</em> field.
						</li>
						<li>
							Click <strong>Save</strong> in DashHub. A Discord window opens on your PC and asks whether DashHub can connect. Click <strong>Authorize</strong>.
						</li>
					</ol>
					<p>
						That's it. You can ignore everything else on the Discord page: there are no permission boxes to tick.
					</p>

					<h2 id="can">What you can do</h2>
					<p>
						In the editor, add a ready-made page such as <strong>Discord voice</strong> or <strong>Discord call</strong>, or pick the widgets and buttons you want:
					</p>
					<ul>
						<li>
							<strong>See your call</strong>: who is in your voice channel, who is talking, and a volume for each person.
						</li>
						<li>
							<strong>Control your mic</strong>: mute, deafen, noise suppression, push to talk, and which mic or headset Discord uses.
						</li>
						<li>
							<strong>Share your screen or turn on your camera</strong>: one button each, lit while it is on. If Discord detects no game, it opens its own window on the PC so you can pick what to share.
						</li>
						<li>
							<strong>Play sounds</strong>: Discord's soundboard, or your own files with DashHub's Soundboard.
						</li>
						<li>
							<strong>Read and be notified</strong>: the text channels you pick, and Discord's notifications.
						</li>
						<li>
							<strong>Move around</strong>: see who is in a server's voice channels, join one, leave, or create an invite to your call.
						</li>
						<li>
							<strong>Show a status</strong>: a short text on your Discord profile.
						</li>
					</ul>
					<p>DashHub can't show what other people share in the call, because Discord doesn't give it to other apps.</p>

					<h2 id="again">When Discord asks again</h2>
					<p>
						Discord shows its window again when you add something new, such as the soundboard, a screen share button, a camera button or a channel to read. That's normal: it
						asks before allowing it. Click <strong>Authorize</strong>. If you click <strong>Cancel</strong>, everything else keeps working, and pressing the button or the
						sound once more brings the window back. You can also click <strong>Ask Discord again</strong> next to the Application ID, under{" "}
						<strong>Extensions → Discord</strong>. That is the quickest way after an update.
					</p>

					<h2 id="trouble">If something goes wrong</h2>
					<h3>Nothing happens after I click Save</h3>
					<p>
						Check that the Discord app is open on this PC, not only in a browser. DashHub tries again every few seconds and the window shows up once Discord is running.
						The authorization window can open behind other windows: look at the taskbar.
					</p>
					<h3>Discord says the redirect is invalid</h3>
					<p>
						The redirect is missing or mistyped. Go back to <strong>OAuth2</strong>, check that <code>http://localhost</code> is listed under Redirects (no{" "}
						<code>s</code> after http, no slash at the end), and click <strong>Save Changes</strong>.
					</p>
					<h3>Discord asks me to approve DashHub about once a week</h3>
					<p>
						<strong>Public Client</strong> is off in your application. The Discord status in DashHub has a link straight to the right page: open it, turn on{" "}
						<strong>Public Client</strong> and click <strong>Save Changes</strong>.
					</p>
					<h3>I set up Discord with an older DashHub</h3>
					<p>
						Older versions also asked for the Client Secret. DashHub now deletes it by itself and keeps you connected, with nothing to change. If{" "}
						<strong>Public Client</strong> is off, Discord asks you to approve DashHub again about once a week, and the Discord status in DashHub links to the page
						where you turn it on.
					</p>
					<h3>A sound answers "Not authenticated or invalid scope"</h3>
					<p>
						Older versions of DashHub didn't ask for the permission to play sounds. Update DashHub, click <strong>Ask Discord again</strong> under{" "}
						<strong>Extensions → Discord</strong>, then <strong>Authorize</strong> in the window Discord opens. You have nothing to tick in the developer portal.
					</p>
					<h3>I clicked Cancel instead of Authorize</h3>
					<p>
						Click <strong>Ask Discord again</strong> under <strong>Extensions → Discord</strong>. Discord shows the window a second time.
					</p>
					<h3>Still stuck?</h3>
					<p>
						Look at the other <Link to="/docs/faq">questions and answers</Link>, or <a href="https://github.com/alexistb2904/DashHub/issues">open an issue on GitHub</a>{" "}
						with what DashHub shows under Discord in the editor.
					</p>

					<h2 id="privacy">What stays on your PC</h2>
					<p>
						Your Client ID and your Discord login are saved on your PC only. DashHub asks only for the permissions of the features you use. You approve once, and DashHub stays connected after a restart. DashHub talks to the
						Discord app on the same PC and never sends any of this to this site.
					</p>
		</DocPage>
	);
}
