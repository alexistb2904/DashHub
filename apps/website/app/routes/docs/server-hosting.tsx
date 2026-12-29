import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage, DocTable } from "../../components/docs/DocPage";
import { Icon } from "../../components/ui/Icon";
import { ServerCrumb, ServerLinks } from "../../components/docs/ServerDocs";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/server-hosting";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/server/hosting";
const TITLE = "docs-server-hosting.other_ways_to_host_dashhub_server";
const DESCRIPTION = "docs-server-hosting.run_dashhub_server_on_a_docker";

const bridge = () => `mkdir dashhub && cd dashhub
curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/deploy/docker/compose.bridge.yaml
# ${t("docs-server-hosting.set_address_and_tz_first")}
docker compose -f compose.bridge.yaml up -d
docker compose -f compose.bridge.yaml logs dashhub`;

const BRIDGE_ENV = `    ports:
      - "8770:8770"
      - "8771:8771"
    environment:
      TZ: Europe/Paris
      DASHHUB_ADDRESS: 192.168.1.20`;

const VPS = 'git clone https://github.com/alexistb2904/DashHub\ncd DashHub\necho "DASHHUB_ADDRESS=100.64.0.5" > .env\ndocker compose -f docker-compose-coolify.yaml up -d --build';

const USB = `    devices:
      - /dev/bus/usb:/dev/bus/usb
    group_add:
      - plugdev`;

const UDEV = `sudo cp deploy/linux/70-dashhub.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger`;

const SYSTEMD = `sudo useradd --system --home /var/lib/dashhub dashhub
sudo git clone https://github.com/alexistb2904/DashHub /opt/dashhub
cd /opt/dashhub
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r apps/server/requirements.txt
cd web && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build && cd ..
sudo cp deploy/linux/dashhub-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dashhub-server
journalctl -u dashhub-server -f`;

const CONTENTS: [string, string][] = [
	["choose", "docs-server-hosting.pick_a_setup"],
	["cast", "docs-server-hosting.docker_networking_and_cast"],
	["bridge", "docs-server-hosting.bridge_networking"],
	["vps", "docs-server-hosting.vps_and_coolify"],
	["streamdeck", "docs-server-hosting.stream_deck_on_the_server"],
	["systemd", "docs-server-hosting.without_docker"],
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
				[t("common.docs"), "/docs"],
				[t("docs-server-hosting.dashhub_server"), "/docs/server"],
				[t("docs-server-hosting.other_setups"), PATH],
			]),
		],
	});
}

export default function ServerHostingGuide() {
	return (
		<DocPage crumb={<ServerCrumb page={t("docs-server-hosting.other_setups")} />} title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="choose">{t("docs-server-hosting.pick_a_setup")}</h2>
			<DocTable label={t("docs-server-hosting.hosting_setups")}>
				<thead>
					<tr>
						<th>{t("docs-server-hosting.your_machine")}</th>
						<th>{t("docs-server-hosting.file_to_use")}</th>
						<th>{t("docs-server-hosting.cast")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-server-hosting.linux_at_home_with_docker_pi")}</td>
						<td>{rich("docs-server-hosting.packaging_docker_compose_yaml_see_start", [<code key={0} />, <Link key={1} to="/docs/server#start" />])}</td>
						<td>{t("docs-server-hosting.yes")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-hosting.docker_desktop_on_windows_or_macos")}</td>
						<td>
							<code>deploy/docker/compose.bridge.yaml</code>
						</td>
						<td>{rich("docs-server-hosting.yes_on_the_network_of_dashhub", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>{t("docs-server-hosting.a_vps_coolify_or_any_remote")}</td>
						<td>
							<code>docker-compose-coolify.yaml</code>
						</td>
						<td>{t("docs-server-hosting.through_a_linked_pc_at_home")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-hosting.linux_without_docker")}</td>
						<td>
							<code>deploy/linux/dashhub-server.service</code>
						</td>
						<td>{t("docs-server-hosting.yes")}</td>
					</tr>
				</tbody>
			</DocTable>

			<h2 id="cast">{t("docs-server-hosting.docker_networking_and_cast")}</h2>
			<p>{t("docs-server-hosting.cast_needs_two_things_from_the")}</p>
			<ol>
				<li>{rich("docs-server-hosting.discovery_chromecasts_and_nest_hubs_announce", [<strong key={0} />])}</li>
				<li>{rich("docs-server-hosting.an_address_the_tv_can_reach", [<strong key={0} />])}</li>
			</ol>
			<p>{rich("docs-server-hosting.with_network_mode_host_both_work", [<code key={0} />])}</p>

			<h2 id="bridge">{t("docs-server-hosting.bridge_networking")}</h2>
			<p>{t("docs-server-hosting.use_this_when_host_networking_isnt")}</p>
			<DocCodeBlock>{bridge()}</DocCodeBlock>
			<p>{rich("docs-server-hosting.in_the_file_publish_both_ports", [<code key={0} />])}</p>
			<DocCodeBlock>{BRIDGE_ENV}</DocCodeBlock>
			<p>{rich("docs-server-hosting.browsers_phones_the_android_app_the", [<code key={0} />])}</p>
			<p>{t("docs-server-hosting.a_device_on_your_lan_usually")}</p>

			<h2 id="vps">{t("docs-server-hosting.vps_and_coolify")}</h2>
			<p className="note">
				<Icon name="info" size={18} />
				<span>
					{rich("docs-server-hosting.on_a_remote_server_your_screens", [
						<strong key={0} />,
						<Link key={1} to="/docs/server/link-pc" />,
						<strong key={2} />,
						<strong key={3} />,
					])}
				</span>
			</p>
			<p>{rich("docs-server-hosting.a_vps_that_reaches_your_home", [<code key={0} />, <code key={1} />])}</p>
			<p>{rich("docs-server-hosting.use_docker_compose_coolify_yaml_it", [<code key={0} />, <code key={1} />, <code key={2} />])}</p>
			<h3 id="with-coolify">{t("docs-server-hosting.with_coolify")}</h3>
			<ol>
				<li>{rich("docs-server-hosting.create_a_resource_from_the_dashhub", [<strong key={0} />])}.</li>
				<li>{rich("docs-server-hosting.set_the_base_directory_to_and", [<code key={0} />, <code key={1} />])}.</li>
				<li>{rich("docs-server-hosting.add_the_variable_dashhub_address_with", [<code key={0} />, <code key={1} />])}</li>
			</ol>
			<h3 id="on-any-other-docker-host">{t("docs-server-hosting.on_any_other_docker_host")}</h3>
			<DocCodeBlock>{VPS}</DocCodeBlock>
			<p>{t("docs-server-hosting.replace_100_64_0_5_with")}</p>
			<p className="note">
				<Icon name="alert" size={18} />
				<span>{rich("docs-server-hosting.dont_put_a_public_reverse_proxy", [<strong key={0} />])}</span>
			</p>
			<p>{rich("docs-server-hosting.on_such_a_host_settings_devices", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</p>

			<h2 id="streamdeck">{t("docs-server-hosting.stream_deck_on_the_server")}</h2>
			<p>{rich("docs-server-hosting.a_stream_deck_plugged_into_the", [<code key={0} />])}</p>
			<DocCodeBlock>{USB}</DocCodeBlock>
			<p>{t("docs-server-hosting.then_install_dashhubs_udev_rules_on")}</p>
			<DocCodeBlock>{UDEV}</DocCodeBlock>

			<h2 id="systemd">{t("docs-server-hosting.without_docker")}</h2>
			<p>{rich("docs-server-hosting.on_a_linux_machine_with_python", [<code key={0} />])}</p>
			<DocCodeBlock>{SYSTEMD}</DocCodeBlock>
			<p>
				{rich("docs-server-hosting.the_service_runs_as_the_dashhub", [
					<code key={0} />,
					<code key={1} />,
					<code key={2} />,
					<Link key={3} to="/docs/server/reference#settings" />,
					<code key={4} />,
				])}
				.
			</p>
		</DocPage>
	);
}
