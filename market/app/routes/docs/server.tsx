import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage } from "../../components/DocPage";
import { Icon } from "../../components/Icon";
import { SERVER_PAGES, ServerLinks } from "../../components/ServerDocs";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/server";

const PATH = "/docs/server";
const TITLE = "DashHub Server: keep your screens on day and night";
const DESCRIPTION =
	"Run DashHub on a Raspberry Pi, a NAS or a small Linux box with Docker. It keeps your profiles, serves your screens, drives Cast and runs your automations while every PC is off.";

const START = `mkdir dashhub && cd dashhub
curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/packaging/docker/compose.yaml
docker compose up -d
docker compose logs dashhub`;

const TZ = `environment:
  TZ: America/Montreal`;

const LOG = `DashHub server is running.
  Version:          0.1.0
  Screens and Cast: http://192.168.1.20:8770/
  Editor:           https://192.168.1.20:8771/edit
  Root certificate (DashHub server CA) fingerprint, SHA-256: 5c9f2e…
  First time: open the editor and enter this setup code: FAM8-2W2N-4QAS
  (also saved in /data/server/setup-code.txt)`;

const BUILD = `git clone https://github.com/alexistb2904/DashHub
cd DashHub
docker compose up -d --build
docker compose logs dashhub`;

const BACKUP = `docker run --rm --volumes-from dashhub -v "$PWD":/backup alpine \\
  tar czf /backup/dashhub-data.tar.gz -C /data .`;

const STEPS = [
	{ name: "Start the container", text: "Download compose.yaml from the DashHub repository and run docker compose up -d." },
	{ name: "Read the log", text: "docker compose logs dashhub prints the editor address and a one-time setup code." },
	{ name: "Open the editor", text: "Open the editor address in a browser, check the certificate fingerprint, enter the setup code and choose a password." },
	{ name: "Follow the first steps", text: "In Settings, Server, link a PC, add a screen and check the time zone." },
];

const CONTENTS: [string, string][] = [
	["what", "What the server does"],
	["need", "What you need"],
	["start", "Start in 10 minutes"],
	["first", "First steps in the editor"],
	["build", "Build the image yourself"],
	["data", "Your data and backups"],
	["next", "Next steps"],
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData }: Route.MetaArgs) {
	const origin = loaderData?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: PATH,
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: PATH }),
			howTo("Start a DashHub server with Docker", STEPS, "PT10M"),
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["DashHub Server", PATH],
			]),
		],
	});
}

export default function ServerGuide() {
	return (
		<DocPage crumb="DashHub Server" title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="what">What the server does</h2>
			<p>
				DashHub Server is the DashHub you know, running without a screen on a machine that stays on. The editor, profiles, automations, screen pairing and Cast all work the
				same way. On a PC nothing changes: <strong>This computer</strong> stays the default.
			</p>
			<p>You make two separate choices:</p>
			<ul>
				<li>
					<strong>Where DashHub runs.</strong> On this computer, so it runs while the PC is on, or on a DashHub server, so it runs day and night.
				</li>
				<li>
					<strong>Where your pages show.</strong> A TV or a Nest Hub through Cast, the Android app, any browser, or a Stream Deck. Each screen is paired either to the
					server or to a linked PC.
				</li>
			</ul>
			<p>
				A screen paired to the server stays on. A screen paired to a PC turns off with that PC, and the editor tells you which is which (<em>Stays on</em>,{" "}
				<em>Turns off with Office PC</em>).
			</p>
			<p>
				The server runs everything that needs no desktop session: profiles, pages, widgets, Cast, timers, feeds, sound, Home Assistant, network extensions, webhooks,
				schedules and automations. Media keys, volume, the clipboard, notifications, Discord, Voicemeeter, Steam, sleep and shutdown need Windows, macOS or a signed-in
				desktop, so they stay on a PC. Once you <Link to="/docs/server/link-pc">link that PC</Link>, its actions show up in the server's library under its name, for example{" "}
				<em>Office PC · Shut down</em>.
			</p>

			<h2 id="need">What you need</h2>
			<ul>
				<li>
					A Linux machine on your home network with <a href="https://docs.docker.com/engine/install/">Docker</a> and Docker Compose. The image runs on amd64 and arm64, so
					a Raspberry Pi 4 or 5 works.
				</li>
				<li>A phone, tablet or computer with a browser, to open the editor.</li>
				<li>
					A PC with <Link to="/download">DashHub</Link> if you want to bring its pages over or run its actions from the server. You can add it later.
				</li>
			</ul>
			<p>
				No Docker on the machine, Docker Desktop on Windows or macOS, or a remote VPS? See <Link to="/docs/server/hosting">Other setups</Link>.
			</p>

			<h2 id="start">Start in 10 minutes</h2>
			<ol>
				<li>
					<p>Download the Compose file and start the container:</p>
					<DocCodeBlock>{START}</DocCodeBlock>
					<p>
						Before <code>docker compose up</code>, open <code>compose.yaml</code> and set <code>TZ</code> to your time zone. Schedules and automations follow it. It
						reads <code>Europe/Paris</code> by default.
					</p>
					<DocCodeBlock>{TZ}</DocCodeBlock>
				</li>
				<li>
					<p>The log shows the two addresses of the server and a setup code:</p>
					<DocCodeBlock>{LOG}</DocCodeBlock>
					<p>
						The first address is for screens and Cast, over plain HTTP. The second one is the editor, over HTTPS. If you lose the code, it stays in{" "}
						<code>setup-code.txt</code> until you use it.
					</p>
				</li>
				<li>
					<p>
						Open the editor address from any device on your network. The browser warns about the certificate the first time, because the server signs it with its own
						authority. In the certificate details, pick the top certificate of the chain, named <strong>DashHub server CA</strong>, and check that its SHA-256
						fingerprint matches the one in the log. Then continue to the page.
					</p>
				</li>
				<li>
					<p>Enter the setup code and choose a password of at least 10 characters. The editor opens in your browser's language.</p>
				</li>
			</ol>
			<p className="note">
				<Icon name="info" size={18} />
				<span>
					If <code>curl</code> returns a 404 or Docker can't pull <code>ghcr.io/alexistb2904/dashhub-server</code>, no server release is out yet.{" "}
					<a href="#build">Build the image yourself</a> and continue at step 2.
				</span>
			</p>

			<h2 id="first">First steps in the editor</h2>
			<p>
				Open <strong>Settings</strong>, then <strong>Server</strong>. Three first steps wait there. Each one ticks itself once done, and the list goes away when all three
				are done or when you hide it.
			</p>
			<ol>
				<li>
					<strong>Link a PC and copy its pages.</strong> Your existing pages come over in one click. <Link to="/docs/server/link-pc">Link a PC</Link> explains it.
				</li>
				<li>
					<strong>Add a screen.</strong> On a phone, a tablet or a TV browser, scan the QR code or open the screens address (port 8770). Then allow it in{" "}
					<strong>Settings</strong>, <strong>Devices</strong>. A new screen starts as <em>Display only</em>. Choose <em>Display and control</em> if it should press
					buttons.
				</li>
				<li>
					<strong>Check the time zone.</strong> The server shows the zone it runs in. Press <strong>It's right</strong> if it is. If not, change <code>TZ</code> in{" "}
					<code>compose.yaml</code> and run <code>docker compose up -d</code> again.
				</li>
			</ol>
			<p>
				The Compose file uses host networking, which Cast needs to find your TVs. Where host networking isn't available, read{" "}
				<Link to="/docs/server/hosting#bridge">Bridge networking</Link>.
			</p>

			<h2 id="build">Build the image yourself</h2>
			<p>To build from the source instead of pulling the image, for example to try a branch:</p>
			<DocCodeBlock>{BUILD}</DocCodeBlock>
			<p>
				The <code>docker-compose.yaml</code> at the root of the repository builds from your checkout, with host networking. After a <code>git pull</code>, run{" "}
				<code>docker compose up -d --build</code> again. Your data volume is kept.
			</p>

			<h2 id="data">Your data and backups</h2>
			<p>
				Everything lives in the <code>dashhub-data</code> volume, mounted at <code>/data</code> in the container: settings, profiles, the admin password hash, the server's
				certificate authority and the linked PCs. Back up that volume and you keep everything. With the published Compose file, the container is named <code>dashhub</code>,
				so this command saves the volume to the current folder:
			</p>
			<DocCodeBlock>{BACKUP}</DocCodeBlock>
			<p>The archive holds the private key of the server's authority. Store it where only you can read it.</p>

			<h2 id="next">Next steps</h2>
			<ul className="docs-rows" style={{ paddingLeft: 0 }}>
				{SERVER_PAGES.slice(1).map((p) => (
					<li key={p.to}>
						<Link to={p.to}>
							<Icon name={p.icon} size={22} />
							<span>
								<strong>{p.title}</strong>
								<span>{p.text}</span>
							</span>
							<Icon name="arrow" size={18} />
						</Link>
					</li>
				))}
			</ul>
		</DocPage>
	);
}
