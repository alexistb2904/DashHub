import { env } from "../../../server/env";
import { DocPage, DocTable } from "../../components/docs/DocPage";
import { Icon } from "../../components/ui/Icon";
import { ServerCrumb, ServerLinks } from "../../components/docs/ServerDocs";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/server-link-pc";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const PATH = "/docs/server/link-pc";
const TITLE = "docs-server-link-pc.link_a_pc_to_your_dashhub";
const DESCRIPTION = "docs-server-link-pc.link_a_windows_macos_or_linux";

const STEPS = [
	{ name: "docs-server-link-pc.create_a_link_on_the_server", text: "docs-server-link-pc.in_the_servers_editor_open_settings" },
	{ name: "docs-server-link-pc.paste_it_on_the_pc", text: "docs-server-link-pc.in_dashhub_on_the_pc_open" },
	{ name: "docs-server-link-pc.name_the_pc_and_choose_its", text: "docs-server-link-pc.give_the_pc_a_name_keep" },
	{ name: "docs-server-link-pc.choose_what_its_screens_show", text: "docs-server-link-pc.keep_the_pcs_pages_or_show" },
];

const CONTENTS: [string, string][] = [
	["why", "docs-server-link-pc.why_link_a_pc"],
	["link", "docs-server-link-pc.link_a_pc"],
	["pages", "docs-server-link-pc.send_your_pages_to_the_server"],
	["screens", "docs-server-link-pc.what_a_pcs_screens_show"],
	["edit", "docs-server-link-pc.edit_the_servers_pages_from_a"],
	["acts", "docs-server-link-pc.which_computer_a_page_acts_on"],
	["profiles", "docs-server-link-pc.profiles_across_machines"],
	["automations", "docs-server-link-pc.automations"],
	["offline", "docs-server-link-pc.when_a_pc_is_offline"],
	["server-rights", "docs-server-link-pc.what_the_server_lets_a_pc"],
	["pc-rights", "docs-server-link-pc.what_a_pc_lets_the_server"],
	["again", "docs-server-link-pc.link_a_pc_again"],
	["move", "docs-server-link-pc.move_a_screen_to_the_server"],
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
			howTo(t("docs-server-link-pc.link_a_pc_to_a_dashhub"), STEPS, "PT3M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-server-link-pc.dashhub_server"), "/docs/server"],
				[t("docs-server-link-pc.link_a_pc"), PATH],
			]),
		],
	});
}

export default function ServerLinkGuide() {
	return (
		<DocPage crumb={<ServerCrumb page={t("docs-server-link-pc.link_a_pc")} />} title={TITLE} lede={DESCRIPTION} toc={CONTENTS} actions={<ServerLinks current={PATH} />}>
			<h2 id="why">{t("docs-server-link-pc.why_link_a_pc")}</h2>
			<p>{t("docs-server-link-pc.the_server_cant_press_your_media")}</p>
			<p>{t("docs-server-link-pc.the_link_is_encrypted_and_each")}</p>

			<h2 id="link">{t("docs-server-link-pc.link_a_pc")}</h2>
			<ol>
				<li>
					{rich("docs-server-link-pc.in_the_servers_editor_open_settings_2", [
						<strong key={0} />,
						<strong key={1} />,
						<strong key={2} />,
						<em key={3} />,
						<strong key={4} />,
					])}
				</li>
				<li>{rich("docs-server-link-pc.on_the_pc_open_dashhub_then", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</li>
				<li>{rich("docs-server-link-pc.give_the_pc_a_name_such", [<em key={0} />, <em key={1} />, <strong key={2} />])}.</li>
				<li>{t("docs-server-link-pc.dashhub_asks_what_the_pcs_screens")}</li>
			</ol>
			<p>{rich("docs-server-link-pc.the_rights_apply_from_the_first", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="pages">{t("docs-server-link-pc.send_your_pages_to_the_server")}</h2>
			<p>{rich("docs-server-link-pc.on_the_linked_pc_open_settings", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>
			<ul>
				<li>{t("docs-server-link-pc.an_action_only_this_pc_can")}</li>
				<li>{t("docs-server-link-pc.an_action_that_would_run_something")}</li>
				<li>{rich("docs-server-link-pc.from_the_first_linked_pc_the", [<em key={0} />])}</li>
				<li>{rich("docs-server-link-pc.on_a_fresh_server_the_copy", [<em key={0} />])}.</li>
			</ul>
			<p>{rich("docs-server-link-pc.automations_and_settings_are_not_copied", [<em key={0} />])}</p>

			<h2 id="screens">{t("docs-server-link-pc.what_a_pcs_screens_show")}</h2>
			<p>{rich("docs-server-link-pc.in_dashhub_on_the_pc_settings", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <em key={3} />])}</p>
			<ul>
				<li>{rich("docs-server-link-pc.the_servers_pages_the_pc_relays", [<strong key={0} />])}</li>
				<li>{rich("docs-server-link-pc.this_pcs_pages_the_pages_you", [<strong key={0} />])}</li>
			</ul>
			<p>{t("docs-server-link-pc.the_pcs_own_automations_keep_running")}</p>

			<h2 id="edit">{t("docs-server-link-pc.edit_the_servers_pages_from_a")}</h2>
			<p>{rich("docs-server-link-pc.when_the_server_gives_a_pc", [<em key={0} />, <em key={1} />])}</p>
			<p>{t("docs-server-link-pc.every_open_editor_picks_up_changes")}</p>

			<h2 id="acts">{t("docs-server-link-pc.which_computer_a_page_acts_on")}</h2>
			<p>{rich("docs-server-link-pc.each_screen_controls_one_computer_a", [<strong key={0} />, <strong key={1} />, <strong key={2} />])}</p>
			<p>{rich("docs-server-link-pc.a_page_follows_its_screen_by", [<em key={0} />, <strong key={1} />, <em key={2} />])}</p>
			<ul>
				<li>{t("docs-server-link-pc.what_follows_the_computer_sound_microphone")}</li>
				<li>{rich("docs-server-link-pc.nothing_falls_back_to_another_machine", [<em key={0} />])}</li>
				<li>{rich("docs-server-link-pc.an_action_saved_with_a_pcs", [<code key={0} />])}</li>
			</ul>
			<p>{t("docs-server-link-pc.a_stream_deck_follows_the_same")}</p>

			<h2 id="profiles">{t("docs-server-link-pc.profiles_across_machines")}</h2>
			<p>{rich("docs-server-link-pc.a_profile_that_switches_on_when", [<strong key={0} />])}</p>
			<ul>
				<li>{rich("docs-server-link-pc.the_computer_the_screen_controls_the", [<em key={0} />])}</li>
				<li>{rich("docs-server-link-pc.a_pc_or_the_server_that", [<em key={0} />, <em key={1} />])}</li>
				<li>{rich("docs-server-link-pc.any_pc_every_machine_in_sight", [<em key={0} />])}</li>
			</ul>
			<p>{t("docs-server-link-pc.while_a_profile_chosen_by_an")}</p>

			<h2 id="automations">{t("docs-server-link-pc.automations")}</h2>
			<p>{t("docs-server-link-pc.each_automation_shows_where_it_starts")}</p>
			<p>{t("docs-server-link-pc.a_typical_case_at_noon_the")}</p>

			<h2 id="offline">{t("docs-server-link-pc.when_a_pc_is_offline")}</h2>
			<p>{rich("docs-server-link-pc.the_editor_says_so_and_an", [<em key={0} />])}</p>

			<h2 id="server-rights">{t("docs-server-link-pc.what_the_server_lets_a_pc")}</h2>
			<p>
				{rich("docs-server-link-pc.you_choose_a_role_in_link", [
					<strong key={0} />,
					<strong key={1} />,
					<strong key={2} />,
					<strong key={3} />,
					<em key={4} />,
					<em key={5} />,
				])}
				.
			</p>
			<DocTable label={t("docs-server-link-pc.linked_pc_roles")}>
				<thead>
					<tr>
						<th>{t("docs-server-link-pc.role")}</th>
						<th>{t("docs-server-link-pc.rights_it_turns_on")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-server-link-pc.screens_only")}</td>
						<td>{t("docs-server-link-pc.show_the_servers_pages_control_from")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.editor")}</td>
						<td>{t("docs-server-link-pc.the_same_plus_edit_the_servers")}</td>
					</tr>
					<tr>
						<td>{t("common.admin")}</td>
						<td>{t("docs-server-link-pc.every_right")}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-server-link-pc.details_under_the_roles_shows_each", [<strong key={0} />, <em key={1} />])}.</p>
			<DocTable label={t("docs-server-link-pc.linked_pc_rights")}>
				<thead>
					<tr>
						<th>{t("docs-server-link-pc.right")}</th>
						<th>{t("docs-server-link-pc.editor_role")}</th>
						<th>{t("docs-server-link-pc.what_it_allows")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-server-link-pc.show_the_servers_pages")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.the_pcs_screens_can_show_the")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.edit_the_servers_pages")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.the_pcs_editor_can_change_the")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.control_from_its_screens")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.a_press_on_the_pcs_screens")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.see_every_device")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.the_pc_lists_the_devices_of")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.manage_the_devices")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.the_pc_can_change_what_the")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.manage_the_linked_pcs")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.the_pc_can_rename_or_remove")}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{t("docs-server-link-pc.a_pc_that_may_edit_the")}</p>

			<h2 id="pc-rights">{t("docs-server-link-pc.what_a_pc_lets_the_server")}</h2>
			<p>{rich("docs-server-link-pc.each_pc_keeps_its_own_rights", [<strong key={0} />, <strong key={1} />])}</p>
			<DocTable label={t("docs-server-link-pc.local_permission_presets")}>
				<thead>
					<tr>
						<th>{t("docs-server-link-pc.right")}</th>
						<th>{t("docs-server-link-pc.recommended")}</th>
						<th>{t("docs-server-link-pc.refuse_everything")}</th>
						<th>{t("docs-server-link-pc.allow_everything")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>{t("docs-server-link-pc.everyday_actions_media_volume_apps_links")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.share_the_status_cpu_memory_volume")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.share_this_pcs_extensions")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.sleep")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.keyboard_mouse_and_clipboard")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.shut_down")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.restart")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
					<tr>
						<td>{t("docs-server-link-pc.approved_commands")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.off")}</td>
						<td>{t("docs-server-link-pc.on")}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-server-link-pc.sleep_shutdown_restart_and_approved_commands", [<em key={0} />])}</p>
			<p className="note">
				<Icon name="shield" size={18} />
				<span>
					{rich("docs-server-link-pc.shutdown_and_restart_are_never_forced", [
						<strong key={0} />,
						<strong key={1} />,
						<strong key={2} />,
						<em key={3} />,
						<em key={4} />,
					])}
					.
				</span>
			</p>

			<h2 id="again">{t("docs-server-link-pc.link_a_pc_again")}</h2>
			<p>{rich("docs-server-link-pc.a_reinstalled_pc_or_one_whose", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])}</p>
			<p>{t("docs-server-link-pc.removing_a_pc_on_the_server")}</p>

			<h2 id="move">{t("docs-server-link-pc.move_a_screen_to_the_server")}</h2>
			<p>{rich("docs-server-link-pc.dashhub_cant_move_a_screen_from", [<strong key={0} />])}:</p>
			<ul>
				<li>
					{rich("docs-server-link-pc.phone_tablet_or_browser_open_the", [<strong key={0} />, <strong key={1} />, <strong key={2} />, <strong key={3} />])},{" "}
					<strong>{t("docs-server-link-pc.devices")}</strong>.
				</li>
				<li>{rich("docs-server-link-pc.android_app_add_the_servers_address", [<strong key={0} />, <Link key={1} to="/docs/android" />])}.</li>
				<li>
					{rich("docs-server-link-pc.cast_add_the_tv_in_the", [
						<strong key={0} />,
						<strong key={1} />,
						<strong key={2} />,
						<Link key={3} to="/docs/server/hosting#cast" />,
					])}
					.
				</li>
				<li>{rich("docs-server-link-pc.stream_deck_plug_it_into_the", [<strong key={0} />, <Link key={1} to="/docs/server/hosting#streamdeck" />])}.</li>
			</ul>
		</DocPage>
	);
}
