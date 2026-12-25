import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage, DocTable } from "../../components/DocPage";
import { ServerCrumb, ServerLinks } from "../../components/ServerDocs";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/server-reference";

const PATH = "/docs/server/reference";
const TITLE = "DashHub Server reference";
const DESCRIPTION = "Environment variables, security model, screen rights, password reset, updates and troubleshooting for DashHub Server.";

const RESET = "docker compose exec dashhub python -m dashhub --server admin reset";
const RESET_SYSTEMD = "sudo -u dashhub DASHHUB_DATA=/var/lib/dashhub /opt/dashhub/.venv/bin/python -m dashhub --server admin reset";
const SESSIONS = "docker compose exec dashhub python -m dashhub --server admin sessions";

const UPDATE_IMAGE = `docker compose pull
docker compose up -d`;

const UPDATE_SOURCE = `git fetch --tags
git checkout server-v0.1.10
docker compose up -d --build`;

const UPDATE_SYSTEMD = `cd /opt/dashhub
sudo git fetch --tags
sudo git checkout server-v0.1.10
sudo .venv/bin/pip install -r server/requirements.txt
cd web && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build && cd ..
sudo systemctl restart dashhub-server`;

const SETTINGS: [name: string, value: string, text: string][] = [
	["DASHHUB_MODE", "server in the image", "Turns on the server mode. The --server flag does the same."],
	["DASHHUB_DATA", "/data in the image", "Where everything is stored."],
	["DASHHUB_PORT", "8770", "Port for screens and Cast, over HTTP."],
	["DASHHUB_TLS_PORT", "port + 1", "Port for the editor and linked PCs, over HTTPS."],
	["DASHHUB_ADDRESS", "detected", "The address screens and PCs use. Set it on a bridge network or when the server has several addresses. List several with commas: each device gets the one closest to its own address, and the first is the default."],
	[
		"DASHHUB_HOSTS",
		"none",
		"Other names that reach the server, comma separated, such as dashhub.home.arpa or a Tailscale name. They go into its certificate and its list of accepted hosts.",
	],
	["DASHHUB_ADMIN_FROM", "lan", "Where the editor can be opened: lan (private networks and Tailscale), local (this machine only) or any."],
	["DASHHUB_BIND", "0.0.0.0", "The address the server listens on."],
	["TZ", "Europe/Paris in the Compose files, UTC otherwise", "Time zone of schedules and automations. Set it to yours."],
];

const CONTENTS: [string, string][] = [
	["settings", "Environment variables"],
	["security", "Security"],
	["devices", "Screens and their rights"],
	["password", "Forgot the password"],
	["update", "Update"],
	["troubleshoot", "Troubleshooting"],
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
			crumbs(origin, [
				["DashHub", "/"],
				["Docs", "/docs"],
				["DashHub Server", "/docs/server"],
				["Reference", PATH],
			]),
		],
	});
}

export default function ServerReference() {
	return (
		<DocPage crumb={<ServerCrumb page="Reference" />} title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="settings">Environment variables</h2>
			<p>
				Set them under <code>environment:</code> in your Compose file, then run <code>docker compose up -d</code> again.
			</p>
			<DocTable label="Environment variables">
				<thead>
					<tr>
						<th>Variable</th>
						<th>Default</th>
						<th>What it does</th>
					</tr>
				</thead>
				<tbody>
					{SETTINGS.map(([name, value, text]) => (
						<tr key={name}>
							<td>
								<code>{name}</code>
							</td>
							<td>{value}</td>
							<td>{text}</td>
						</tr>
					))}
				</tbody>
			</DocTable>

			<h2 id="security">Security</h2>
			<ul>
				<li>
					<strong>The editor is HTTPS only</strong>, behind an admin password. Screens use plain HTTP on the first port and can't edit anything. Opening{" "}
					<code>/edit</code> over HTTP redirects to the HTTPS sign-in.
				</li>
				<li>
					<strong>The first password needs a setup code</strong>, printed in the server's log and kept in <code>data/server/setup-code.txt</code> until it's used. Whoever
					can read the log or the data folder can claim the server, so keep both private.
				</li>
				<li>
					<strong>Administration is allowed from private networks and Tailscale only</strong> (<code>DASHHUB_ADMIN_FROM=lan</code>). Loopback isn't trusted on its own. A
					request that went through an HTTP reverse proxy, which carries <code>Forwarded</code>, <code>X-Forwarded-For</code> or <code>X-Real-IP</code>, never opens the
					editor. Only <code>DASHHUB_ADMIN_FROM=any</code> lifts this, and behind a proxy every visitor then shares its address and its limit of failed sign-ins.
				</li>
				<li>
					<strong>PCs pair on purpose</strong>, with a link that holds a single-use code valid 10 minutes and the fingerprint of the server's certificate. The PC refuses
					a server whose certificate doesn't match.
				</li>
				<li>
					<strong>The link uses TLS with mutual authentication.</strong> The server runs its own small certificate authority. At pairing it signs a certificate for the
					PC, and from then on both sides prove who they are with standard TLS client certificates.
				</li>
				<li>
					<strong>Each PC decides.</strong> It keeps its own rights and checks every request. Removing a PC on the server revokes its certificate. The server can never
					send a command line, only ask for a command the PC approved by name.
				</li>
			</ul>

			<h2 id="devices">Screens and their rights</h2>
			<p>
				<strong>Settings</strong>, <strong>Server</strong> on the server, and <strong>Settings</strong>, <strong>Linked server</strong> on each PC, list every screen of the
				setup, grouped by where it's paired. Each row shows the screen's name, what it may do, whether it stays on, and which PCs it may control.
			</p>
			<ul>
				<li>
					A new screen of the server, such as a browser or a Cast device, starts as <em>Display only</em>, because it could reach every linked PC. Choose{" "}
					<em>Display and control</em> when you allow it.
				</li>
				<li>
					A screen of the server is renamed there. A screen of a PC is renamed in that PC's <strong>Devices</strong> tab. DashHub proposes a name from what it knows, such
					as the TV's Cast name or the phone's model.
				</li>
				<li>
					A screen may control every linked PC until you say otherwise. Select a PC under a screen to refuse or allow it. A refused press fails with{" "}
					<em>Tablet may not control Office PC.</em> and the server's history shows <em>Device not allowed</em>.
				</li>
				<li>
					A PC always decides which PCs its own screens may control. The server's editor shows those rules read-only (<em>May control, set by Office PC</em>).
				</li>
				<li>
					On a PC, the list needs the <em>See every device</em> right, and changing the server's screens needs <em>Manage the devices</em>. See{" "}
					<Link to="/docs/server/link-pc#server-rights">What the server lets a PC do</Link>.
				</li>
			</ul>
			<p>Automations run without a screen, so no screen rule stops them.</p>

			<h2 id="password">Forgot the password</h2>
			<p>Run this next to your Compose file:</p>
			<DocCodeBlock>{RESET}</DocCodeBlock>
			<p>Without Docker:</p>
			<DocCodeBlock>{RESET_SYSTEMD}</DocCodeBlock>
			<p>
				It erases the password and every session, then prints a new setup code. The running server picks it up at once: open the editor and enter the code. The code
				survives a restart until you use it.
			</p>
			<p>To sign out every browser without touching the password:</p>
			<DocCodeBlock>{SESSIONS}</DocCodeBlock>

			<h2 id="update">Update</h2>
			<p>
				The server has its own version, released apart from the desktop apps. Its editor shows it in <strong>Settings</strong>, <strong>Updates</strong>, checks for a new
				one at start and then daily, and shows the release notes. It never updates itself, so you update the host. Your data stays where it is in every case.
			</p>
			<p>With the published image:</p>
			<DocCodeBlock>{UPDATE_IMAGE}</DocCodeBlock>
			<p>
				Built from a checkout (the root <code>docker-compose.yaml</code> or Coolify), check out the new version tag and build again:
			</p>
			<DocCodeBlock>{UPDATE_SOURCE}</DocCodeBlock>
			<p>Without Docker:</p>
			<DocCodeBlock>{UPDATE_SYSTEMD}</DocCodeBlock>
			<p>
				Replace <code>server-v0.1.10</code> with the version shown in <strong>Settings</strong>, <strong>Updates</strong>.
			</p>

			<h2 id="troubleshoot">Troubleshooting</h2>
			<ul>
				<li>
					<strong>
						<code>curl</code> returns a 404, or the image won't pull.
					</strong>{" "}
					No server release is out yet. <Link to="/docs/server#build">Build the image yourself</Link>.
				</li>
				<li>
					<strong>The editor never opens.</strong> Open it from a device on your network or over Tailscale, at the HTTPS address with port 8771. Remove any reverse proxy
					in front of it.
				</li>
				<li>
					<strong>The browser warns about the certificate.</strong> That's expected the first time. Check that the fingerprint of <em>DashHub server CA</em> matches the
					one in the log, then continue. To reach the server by a name, add it to <code>DASHHUB_HOSTS</code> so it goes into the certificate.
				</li>
				<li>
					<strong>The server finds no TV.</strong> Cast discovery needs host networking. See <Link to="/docs/server/hosting#cast">Docker networking and Cast</Link>.
				</li>
				<li>
					<strong>Every device shows up at the same address.</strong> The server sits behind a bridge or on a remote host. Pair your screens through a linked PC, see{" "}
					<Link to="/docs/server/hosting#vps">VPS and Coolify</Link>.
				</li>
				<li>
					<strong>Schedules run at the wrong hour.</strong> Set <code>TZ</code> to your time zone and run <code>docker compose up -d</code> again.
				</li>
				<li>
					<strong>An action fails with "Office PC is offline".</strong> The PC is off or lost the link. The action isn't queued. Start the PC and press again.
				</li>
			</ul>
		</DocPage>
	);
}
