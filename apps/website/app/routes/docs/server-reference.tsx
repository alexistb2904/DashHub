import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage, DocTable } from "../../components/docs/DocPage";
import { ServerCrumb, ServerLinks } from "../../components/docs/ServerDocs";
import { article, crumbs, seo } from "../../seo";
import type { Route } from "./+types/server-reference";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/server/reference";
const TITLE = "docs-server-reference.dashhub_server_reference";
const DESCRIPTION = "docs-server-reference.environment_variables_security_model_screen_righ";

const RESET = "docker compose exec dashhub python -m dashhub --server admin reset";
const RESET_SYSTEMD = `cd /opt/dashhub/apps/server
sudo -u dashhub DASHHUB_DATA=/var/lib/dashhub /opt/dashhub/.venv/bin/python -m dashhub --server admin reset`;
const SESSIONS = "docker compose exec dashhub python -m dashhub --server admin sessions";

const UPDATE_IMAGE = `docker compose pull
docker compose up -d`;

const UPDATE_SOURCE = `git fetch --tags
git checkout server-v0.1.17
docker compose up -d --build`;

const UPDATE_SYSTEMD = `cd /opt/dashhub
sudo git fetch --tags
sudo git checkout server-v0.1.17
sudo python3 tools/migrate.py --apply
sudo systemctl daemon-reload
sudo .venv/bin/pip install -r apps/server/requirements.txt
(cd apps/ui && sudo corepack pnpm install --frozen-lockfile && sudo corepack pnpm build)
sudo systemctl restart dashhub-server`;

const SETTINGS: [name: string, value: string, text: string][] = [
	["DASHHUB_MODE", "docs-server-reference.server_in_the_image", "docs-server-reference.turns_on_the_server_mode_the"],
	["DASHHUB_DATA", "docs-server-reference.data_in_the_image", "docs-server-reference.where_everything_is_stored"],
	["DASHHUB_PORT", "8770", "docs-server-reference.port_for_screens_and_cast_over"],
	["DASHHUB_TLS_PORT", "docs-server-reference.port_1", "docs-server-reference.port_for_the_editor_and_linked"],
	["DASHHUB_ADDRESS", "docs-server-reference.detected", "docs-server-reference.the_address_screens_and_pcs_use"],
	["DASHHUB_HOSTS", "docs-server-reference.none", "docs-server-reference.other_names_that_reach_the_server"],
	["DASHHUB_ADMIN_FROM", "lan", "docs-server-reference.where_the_editor_can_be_opened"],
	["DASHHUB_BIND", "0.0.0.0", "docs-server-reference.the_address_the_server_listens_on"],
	["TZ", "docs-server-reference.europe_paris_in_the_compose_files", "docs-server-reference.time_zone_of_schedules_and_automations"],
];

const CONTENTS: [string, string][] = [
	["settings", "docs-server-reference.environment_variables"],
	["security", "docs-server-reference.security"],
	["devices", "docs-server-reference.screens_and_their_rights"],
	["password", "docs-server-reference.forgot_the_password"],
	["update", "docs-server-reference.update"],
	["troubleshoot", "docs-server-reference.troubleshooting"],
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
				[t("docs-server-reference.dashhub_server"), "/docs/server"],
				[t("docs-server-reference.reference"), PATH],
			]),
		],
	});
}

export default function ServerReference() {
	return (
		<DocPage crumb={<ServerCrumb page={t("docs-server-reference.reference")} />} title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="settings">{t("docs-server-reference.environment_variables")}</h2>
			<p>{rich("docs-server-reference.set_them_under_environment_in_your", [<code key={0} />, <code key={1} />])}</p>
			<DocTable label={t("docs-server-reference.environment_variables")}>
				<thead>
					<tr>
						<th>{t("docs-server-reference.variable")}</th>
						<th>{t("docs-server-reference.default")}</th>
						<th>{t("docs-server-reference.what_it_does")}</th>
					</tr>
				</thead>
				<tbody>
					{SETTINGS.map(([name, value, text]) => (
						<tr key={name}>
							<td>
								<code>{name}</code>
							</td>
							<td>{t(value)}</td>
							<td>{t(text)}</td>
						</tr>
					))}
				</tbody>
			</DocTable>

			<h2 id="security">{t("docs-server-reference.security")}</h2>
			<ul>
				<li>{rich("docs-server-reference.the_editor_is_https_only_behind", [<strong key={0} />, <code key={1} />])}</li>
				<li>{rich("docs-server-reference.the_first_password_needs_a_setup", [<strong key={0} />, <code key={1} />])}</li>
				<li>
					<strong>{t("docs-server-reference.administration_is_allowed_from_private_networks")}</strong> (
					{rich("docs-server-reference.dashhub_admin_from_lan_loopback_isnt", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />, <code key={4} />])}
				</li>
				<li>{rich("docs-server-reference.pcs_pair_on_purpose_with_a", [<strong key={0} />])}</li>
				<li>{rich("docs-server-reference.the_link_uses_tls_with_mutual", [<strong key={0} />])}</li>
				<li>{rich("docs-server-reference.each_pc_decides_it_keeps_its", [<strong key={0} />])}</li>
			</ul>

			<h2 id="devices">{t("docs-server-reference.screens_and_their_rights")}</h2>
			<p>
				<strong>{t("docs-server-reference.settings")}</strong>,{" "}
				{rich("docs-server-reference.server_on_the_server_and_settings", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}
			</p>
			<ul>
				<li>{rich("docs-server-reference.a_new_screen_of_the_server", [<em key={0} />, <em key={1} />])}</li>
				<li>{rich("docs-server-reference.a_screen_of_the_server_is", [<strong key={0} />])}</li>
				<li>{rich("docs-server-reference.a_screen_may_control_every_linked", [<em key={0} />, <em key={1} />])}.</li>
				<li>{rich("docs-server-reference.a_pc_always_decides_which_pcs", [<em key={0} />])}).</li>
				<li>{rich("docs-server-reference.on_a_pc_the_list_needs", [<em key={0} />, <em key={1} />, <Link key={2} to="/docs/server/link-pc#server-rights" />])}.</li>
			</ul>
			<p>{t("docs-server-reference.automations_run_without_a_screen_so")}</p>

			<h2 id="password">{t("docs-server-reference.forgot_the_password")}</h2>
			<p>{t("docs-server-reference.run_this_next_to_your_compose")}</p>
			<DocCodeBlock>{RESET}</DocCodeBlock>
			<p>{t("docs-server-reference.without_docker")}</p>
			<DocCodeBlock>{RESET_SYSTEMD}</DocCodeBlock>
			<p>{t("docs-server-reference.it_erases_the_password_and_every")}</p>
			<p>{t("docs-server-reference.to_sign_out_every_browser_without")}</p>
			<DocCodeBlock>{SESSIONS}</DocCodeBlock>

			<h2 id="update">{t("docs-server-reference.update")}</h2>
			<p>{rich("docs-server-reference.the_server_has_its_own_version", [<strong key={0} />, <strong key={1} />])}</p>
			<p>{t("docs-server-reference.with_the_published_image")}</p>
			<DocCodeBlock>{UPDATE_IMAGE}</DocCodeBlock>
			<p>{rich("docs-server-reference.built_from_a_checkout_the_root", [<code key={0} />])}</p>
			<DocCodeBlock>{UPDATE_SOURCE}</DocCodeBlock>
			<p>{t("docs-server-reference.without_docker")}</p>
			<DocCodeBlock>{UPDATE_SYSTEMD}</DocCodeBlock>
			<p>
				{rich("docs-server-reference.replace_server_v0_1_11_with", [<code key={0} />, <strong key={1} />])}, <strong>{t("docs-server-reference.updates")}</strong>.
			</p>

			<h2 id="troubleshoot">{t("docs-server-reference.troubleshooting")}</h2>
			<ul>
				<li>{rich("docs-server-reference.curl_returns_a_404_or_the", [<strong key={0} />, <code key={1} />, <Link key={2} to="/docs/server#build" />])}.</li>
				<li>{rich("docs-server-reference.the_editor_never_opens_open_it", [<strong key={0} />])}</li>
				<li>{rich("docs-server-reference.the_browser_warns_about_the_certificate", [<strong key={0} />, <em key={1} />, <code key={2} />])}</li>
				<li>{rich("docs-server-reference.the_server_finds_no_tv_cast", [<strong key={0} />, <Link key={1} to="/docs/server/hosting#cast" />])}.</li>
				<li>{rich("docs-server-reference.every_device_shows_up_at_the", [<strong key={0} />, <Link key={1} to="/docs/server/hosting#vps" />])}.</li>
				<li>{rich("docs-server-reference.schedules_run_at_the_wrong_hour", [<strong key={0} />, <code key={1} />, <code key={2} />])}</li>
				<li>{rich("docs-server-reference.an_action_fails_with_office_pc", [<strong key={0} />])}</li>
			</ul>
		</DocPage>
	);
}
