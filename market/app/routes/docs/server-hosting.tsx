import { Link } from "react-router";
import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/DocCodeBlock";
import { DocPage, DocTable } from "../../components/DocPage";
import { Icon } from "../../components/Icon";
import { ServerCrumb, ServerLinks } from "../../components/ServerDocs";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/server-hosting";

const PATH = "/docs/server/hosting";
const TITLE = "Other ways to host DashHub Server";
const DESCRIPTION = "Run DashHub Server on a Docker bridge network, on a VPS or with Coolify, with a Stream Deck plugged in, or as a systemd service without Docker.";

const BRIDGE = `mkdir dashhub && cd dashhub
curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/packaging/docker/compose.bridge.yaml
# Set DASHHUB_ADDRESS and TZ in compose.bridge.yaml first
docker compose -f compose.bridge.yaml up -d
docker compose -f compose.bridge.yaml logs dashhub`;

const BRIDGE_ENV = `    ports:
      - "8770:8770"
      - "8771:8771"
    environment:
      TZ: Europe/Paris
      DASHHUB_ADDRESS: 192.168.1.20`;

const VPS = `git clone https://github.com/alexistb2904/DashHub
cd DashHub
echo "DASHHUB_ADDRESS=100.64.0.5" > .env
docker compose -f docker-compose-coolify.yaml up -d --build`;

const USB = `    devices:
      - /dev/bus/usb:/dev/bus/usb
    group_add:
      - plugdev`;

const UDEV = `sudo cp packaging/linux/70-dashhub.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger`;

const SYSTEMD = `sudo useradd --system --home /var/lib/dashhub dashhub
sudo git clone https://github.com/alexistb2904/DashHub /opt/dashhub
cd /opt/dashhub
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r server/requirements.txt
cd web && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build && cd ..
sudo cp packaging/linux/dashhub-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dashhub-server
journalctl -u dashhub-server -f`;

const CONTENTS: [string, string][] = [
	["choose", "Pick a setup"],
	["cast", "Docker networking and Cast"],
	["bridge", "Bridge networking"],
	["vps", "VPS and Coolify"],
	["streamdeck", "Stream Deck on the server"],
	["systemd", "Without Docker"],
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
				["Other setups", PATH],
			]),
		],
	});
}

export default function ServerHostingGuide() {
	return (
		<DocPage crumb={<ServerCrumb page="Other setups" />} title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="choose">Pick a setup</h2>
			<DocTable label="Hosting setups">
				<thead>
					<tr>
						<th>Your machine</th>
						<th>File to use</th>
						<th>Cast</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>Linux at home with Docker (Pi, NAS, home lab)</td>
						<td>
							<code>packaging/docker/compose.yaml</code>, see <Link to="/docs/server#start">Start in 10 minutes</Link>
						</td>
						<td>Yes</td>
					</tr>
					<tr>
						<td>Docker Desktop on Windows or macOS, or a NAS without host networking</td>
						<td>
							<code>packaging/docker/compose.bridge.yaml</code>
						</td>
						<td>Yes, on the network of <code>DASHHUB_ADDRESS</code></td>
					</tr>
					<tr>
						<td>A VPS, Coolify or any remote Docker host</td>
						<td>
							<code>docker-compose-coolify.yaml</code>
						</td>
						<td>Through a linked PC at home, or directly over a VPN</td>
					</tr>
					<tr>
						<td>Linux without Docker</td>
						<td>
							<code>packaging/linux/dashhub-server.service</code>
						</td>
						<td>Yes</td>
					</tr>
				</tbody>
			</DocTable>

			<h2 id="cast">Docker networking and Cast</h2>
			<p>Cast needs two things from the network:</p>
			<ol>
				<li>
					<strong>Discovery.</strong> Chromecasts and Nest Hubs announce themselves with mDNS, multicast on 224.0.0.251, UDP port 5353. A container on Docker's default
					bridge network doesn't see that traffic, so it finds no TV.
				</li>
				<li>
					<strong>An address the TV can reach.</strong> The TV opens the dashboard at the server's address. That has to be the host's address on your network, not the
					container's internal 172.17.x.x one.
				</li>
			</ol>
			<p>
				With <code>network_mode: host</code>, both work with nothing to set. Host networking also opens both ports on every interface of the host, so keep them private with
				your firewall.
			</p>

			<h2 id="bridge">Bridge networking</h2>
			<p>Use this when host networking isn't available. Download the bridge file, set your address, then start it:</p>
			<DocCodeBlock>{BRIDGE}</DocCodeBlock>
			<p>
				In the file, publish both ports with the same number on both sides, and set <code>DASHHUB_ADDRESS</code> to the Docker host's address on your network. Screens, PCs
				and the certificate all use it.
			</p>
			<DocCodeBlock>{BRIDGE_ENV}</DocCodeBlock>
			<p>
				Browsers, phones, the Android app, the editor and linked PCs all work. Cast discovery by mDNS doesn't work. The editor also looks for Cast devices at every
				address in the /24 around <code>DASHHUB_ADDRESS</code>, so it still finds the TVs on that network. A macvlan network gives the container its own address on
				your LAN and brings mDNS back.
			</p>
			<p>
				A device on your LAN usually keeps its own address as DashHub sees it. Requests from the Docker host itself appear to come from the bridge gateway. If every device
				shows up at the same address, read the next section.
			</p>

			<h2 id="vps">VPS and Coolify</h2>
			<p className="note">
				<Icon name="info" size={18} />
				<span>
					<strong>On a remote server, your screens at home go through a linked PC.</strong> A VPS can't see your home network, so it finds no TV to cast to. Behind
					Docker's bridge it also sees every device at the same address and can't tell your screens apart. Pair the screens to a{" "}
					<Link to="/docs/server/link-pc">linked PC</Link> at home and set them to the server's pages: the PC shows them and passes the presses on. The server's editor
					says this at the top of <strong>Settings</strong>, <strong>Server</strong> when it detects such a setup.
				</span>
			</p>
			<p>
				A VPS that reaches your home network through a VPN such as WireGuard can cast directly. Set <code>DASHHUB_SECOND_ADDRESS</code> to its address on that network,
				for example <code>192.168.1.200</code>. The server then publishes both ports on it, gives it to the devices at home and searches that network for TVs.
			</p>
			<p>
				Use <code>docker-compose-coolify.yaml</code>. It builds from source, uses bridge networking and publishes both ports only on the private IPv4 address in{" "}
				<code>DASHHUB_ADDRESS</code>, such as the host's Tailscale address, and on <code>DASHHUB_SECOND_ADDRESS</code> if set. Each variable holds one address. The file refuses to start without the first.
			</p>
			<h3>With Coolify</h3>
			<ol>
				<li>
					Create a resource from the DashHub repository and choose <strong>Docker Compose</strong>.
				</li>
				<li>
					Set the base directory to <code>/</code> and the Compose location to <code>/docker-compose-coolify.yaml</code>.
				</li>
				<li>
					Add the variable <code>DASHHUB_ADDRESS</code> with the host's private address, and <code>DASHHUB_SECOND_ADDRESS</code> if needed, then deploy.
				</li>
			</ol>
			<h3>On any other Docker host</h3>
			<DocCodeBlock>{VPS}</DocCodeBlock>
			<p>Replace 100.64.0.5 with the host's private address.</p>
			<p className="note">
				<Icon name="alert" size={18} />
				<span>
					<strong>Don't put a public reverse proxy or a generated domain in front of it.</strong> The editor and the linked PCs use DashHub's own TLS, and a request that
					went through a proxy never opens the editor. Clients must reach the private address directly. Keep both ports private and check the host's firewall and VPN
					rules.
				</span>
			</p>
			<p>
				On such a host, <strong>Settings</strong>, <strong>Devices</strong> marks the shared address (for example <code>10.0.13.1</code>). Allowing it would allow every
				device that reaches the server, so per-device rights would mean nothing. Linked PCs aren't affected, because they prove who they are with their certificate.
			</p>

			<h2 id="streamdeck">Stream Deck on the server</h2>
			<p>
				A Stream Deck plugged into the server stays on day and night and works as it does on a PC, once the Stream Deck extension is on. In Docker, pass the USB bus to the
				container and let its user open it. Add this to the <code>dashhub</code> service in your Compose file:
			</p>
			<DocCodeBlock>{USB}</DocCodeBlock>
			<p>Then install DashHub's udev rules on the host, from a checkout of the repository:</p>
			<DocCodeBlock>{UDEV}</DocCodeBlock>

			<h2 id="systemd">Without Docker</h2>
			<p>
				On a Linux machine with Python 3.11 or newer and Node 22, install DashHub in <code>/opt/dashhub</code> and run it as a systemd service:
			</p>
			<DocCodeBlock>{SYSTEMD}</DocCodeBlock>
			<p>
				The service runs as the <code>dashhub</code> user, keeps its data in <code>/var/lib/dashhub</code>, restarts after a crash and stops cleanly on shutdown. The setup
				code shows in <code>journalctl</code>. Set the <Link to="/docs/server/reference#settings">environment variables</Link> with{" "}
				<code>sudo systemctl edit dashhub-server</code>.
			</p>
		</DocPage>
	);
}
