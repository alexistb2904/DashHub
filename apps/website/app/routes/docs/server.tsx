import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage } from "../../components/docs/DocPage";
import { Icon } from "../../components/ui/Icon";
import { SERVER_PAGES, ServerLinks } from "../../components/docs/ServerDocs";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/server";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/server";
const TITLE = "docs-server.dashhub_server_keep_your_screens_on";
const DESCRIPTION = "docs-server.run_dashhub_on_a_raspberry_pi";

const START = `mkdir dashhub && cd dashhub
curl -O https://raw.githubusercontent.com/alexistb2904/DashHub/main/deploy/docker/compose.yaml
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

const BUILD = "git clone https://github.com/alexistb2904/DashHub\ncd DashHub\ndocker compose up -d --build\ndocker compose logs dashhub";

const BACKUP = `docker run --rm --volumes-from dashhub -v "$PWD":/backup alpine \\
  tar czf /backup/dashhub-data.tar.gz -C /data .`;

const STEPS = [
	{ name: "docs-server.start_the_container", text: "docs-server.download_compose_yaml_from_the_dashhub" },
	{ name: "docs-server.read_the_log", text: "docs-server.the_log_prints_the_address_and_code" },
	{ name: "docs-server.open_the_editor", text: "docs-server.open_the_editor_address_in_a" },
	{ name: "docs-server.follow_the_first_steps", text: "docs-server.in_settings_server_link_a_pc" },
];

const CONTENTS: [string, string][] = [
	["what", "docs-server.what_the_server_does"],
	["need", "docs-server.what_you_need"],
	["start", "docs-server.start_in_10_minutes"],
	["first", "docs-server.first_steps_in_the_editor"],
	["build", "docs-server.build_the_image_yourself"],
	["data", "docs-server.your_data_and_backups"],
	["next", "docs-server.next_steps"],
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
			howTo(t("docs-server.start_a_dashhub_server_with_docker"), STEPS, "PT10M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-server.dashhub_server"), PATH],
			]),
		],
	});
}

export default function ServerGuide() {
	return (
		<DocPage crumb={t("docs-server.dashhub_server")} title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="what">{t("docs-server.what_the_server_does")}</h2>
			<p>{rich("docs-server.dashhub_server_is_the_dashhub_you", [<strong key={0} />])}</p>
			<p>{t("docs-server.you_make_two_separate_choices")}</p>
			<ul>
				<li>{rich("docs-server.where_dashhub_runs_on_this_computer", [<strong key={0} />])}</li>
				<li>{rich("docs-server.where_your_pages_show_a_tv", [<strong key={0} />])}</li>
			</ul>
			<p>
				{rich("docs-server.a_screen_paired_to_the_server", [<em key={0} />])}, <em>{t("docs-server.turns_off_with_office_pc")}</em>).
			</p>
			<p>{rich("docs-server.the_server_runs_everything_that_needs", [<Link key={0} to="/docs/server/link-pc" />, <em key={1} />])}.</p>

			<h2 id="need">{t("docs-server.what_you_need")}</h2>
			<ul>
				<li>{rich("docs-server.a_linux_machine_on_your_home", [<a key={0} href="https://docs.docker.com/engine/install/" />])}</li>
				<li>{t("docs-server.a_phone_tablet_or_computer_with")}</li>
				<li>{rich("docs-server.a_pc_with_dashhub_if_you", [<Link key={0} to="/download" />])}</li>
			</ul>
			<p>{rich("docs-server.no_docker_on_the_machine_docker", [<Link key={0} to="/docs/server/hosting" />])}.</p>

			<h2 id="start">{t("docs-server.start_in_10_minutes")}</h2>
			<ol>
				<li>
					<p>{t("docs-server.download_the_compose_file_and_start")}</p>
					<DocCodeBlock>{START}</DocCodeBlock>
					<p>{rich("docs-server.before_docker_compose_up_open_compose", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />])}</p>
					<DocCodeBlock>{TZ}</DocCodeBlock>
				</li>
				<li>
					<p>{t("docs-server.the_log_shows_the_two_addresses")}</p>
					<DocCodeBlock>{LOG}</DocCodeBlock>
					<p>{rich("docs-server.the_first_address_is_for_screens", [<code key={0} />])}</p>
				</li>
				<li>
					<p>{rich("docs-server.open_the_editor_address_from_any", [<strong key={0} />])}</p>
				</li>
				<li>
					<p>{t("docs-server.enter_the_setup_code_and_choose")}</p>
				</li>
			</ol>
			<p className="note">
				<Icon name="info" size={18} />
				<span>{rich("docs-server.if_curl_returns_a_404_or", [<code key={0} />, <code key={1} />, <a key={2} href="#build" />])}</span>
			</p>

			<h2 id="first">{t("docs-server.first_steps_in_the_editor")}</h2>
			<p>{rich("docs-server.open_settings_then_server_three_first", [<strong key={0} />, <strong key={1} />])}</p>
			<ol>
				<li>{rich("docs-server.link_a_pc_and_copy_its", [<strong key={0} />, <Link key={1} to="/docs/server/link-pc" />])}</li>
				<li>{rich("docs-server.add_a_screen_on_a_phone", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <em key={3} />, <em key={4} />])}</li>
				<li>{rich("docs-server.check_the_time_zone_the_server", [<strong key={0} />, <strong key={1} />, <code key={2} />, <code key={3} />, <code key={4} />])}</li>
			</ol>
			<p>{rich("docs-server.the_compose_file_uses_host_networking", [<Link key={0} to="/docs/server/hosting#bridge" />])}.</p>

			<h2 id="build">{t("docs-server.build_the_image_yourself")}</h2>
			<p>{t("docs-server.to_build_from_the_source_instead")}</p>
			<DocCodeBlock>{BUILD}</DocCodeBlock>
			<p>{rich("docs-server.the_docker_compose_yaml_at_the", [<code key={0} />, <code key={1} />, <code key={2} />])}</p>

			<h2 id="data">{t("docs-server.your_data_and_backups")}</h2>
			<p>{rich("docs-server.everything_lives_in_the_dashhub_data", [<code key={0} />, <code key={1} />, <code key={2} />])}</p>
			<DocCodeBlock>{BACKUP}</DocCodeBlock>
			<p>{t("docs-server.the_archive_holds_the_private_key")}</p>

			<h2 id="next">{t("docs-server.next_steps")}</h2>
			<ul className="docs-rows" style={{ paddingLeft: 0 }}>
				{SERVER_PAGES.slice(1).map((p) => (
					<li key={p.to}>
						<Link to={p.to}>
							<Icon name={p.icon} size={22} />
							<span>
								<strong>{t(p.title)}</strong>
								<span>{t(p.text)}</span>
							</span>
							<Icon name="arrow" size={18} />
						</Link>
					</li>
				))}
			</ul>
		</DocPage>
	);
}
