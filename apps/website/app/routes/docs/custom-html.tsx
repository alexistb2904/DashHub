import { env } from "../../../server/env";
import { DocCodeBlock } from "../../components/docs/DocCodeBlock";
import { DocPage, DocTable } from "../../components/docs/DocPage";
import { Icon } from "../../components/ui/Icon";
import { article, crumbs, howTo, seo } from "../../seo";
import type { Route } from "./+types/custom-html";
import { rich, t } from "../../i18n";
import { Link } from "../../link";

const QUICK = `<button id="card">
  <b id="title">Nothing playing</b>
  <span id="artist"></span>
</button>
<style>
  #card {
    display: grid; align-content: center; gap: 4px;
    width: 100%; height: 100%; padding: 16px; box-sizing: border-box;
    border: 0; background: none; color: inherit; font: inherit; text-align: left;
  }
  b { font-size: 20px; }
  span { color: var(--text-2); }
</style>
<script>
  dashhub.on((s) => {
    title.textContent = s["media.title"] || "Nothing playing";
    artist.textContent = s["media.artist"] ?? "";
  });
  card.onclick = () => dashhub.press();
</script>
<script type="application/json" id="dashhub">
  { "actions": [{ "do": "media.toggle", "note": "Play or pause" }] }
</script>`;

const ON = `dashhub.on((s, settings) => {
  title.textContent = s["media.title"] ?? "";
});`;

const MANIFEST = `<script type="application/json" id="dashhub">
{
  "actions": [
    { "do": "media.toggle", "note": "Play or pause" }
  ],
  "settings": [
    { "key": "source", "label": "Variable", "type": "path", "default": "system.cpu" },
    { "key": "warn", "label": "Warn above", "type": "number", "default": 90, "min": 0, "max": 100 },
    { "key": "style", "label": "Style", "type": "select", "default": "ring", "options": [["ring", "Ring"], ["bar", "Bar"]] }
  ]
}
</script>`;

const TRANSLATIONS = `<script type="application/json" id="dashhub">
{
  "settings": [{ "key": "color", "label": "Color", "type": "color" }],
  "translations": {
    "fr": { "Color": "Couleur" },
    "de": { "Color": "Farbe" }
  }
}
</script>`;

const REQUIRES = `<script type="application/json" id="dashhub">
{
  "requires": ["obs"]
}
</script>`;

const PERMISSIONS = `<script type="application/json" id="dashhub">
{
  "permissions": ["webrtc"]
}
</script>`;

const PLAYER = `<div class="player">
  <div class="names">
    <b id="title">Nothing playing</b>
    <span id="artist"></span>
  </div>
  <div class="bar"><i id="fill"></i></div>
  <div class="keys">
    <button aria-label="Previous" onclick="dashhub.press(1)"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9 12z"/></svg></button>
    <button aria-label="Play or pause" onclick="dashhub.press(2)"><svg viewBox="0 0 24 24"><path id="icon" d="M7 4v16l13-8z"/></svg></button>
    <button aria-label="Next" onclick="dashhub.press(3)"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l11-7z"/></svg></button>
  </div>
</div>
<style>
  .player { display: grid; grid-template-rows: 1fr auto auto; gap: 12px; height: 100%; padding: 14px; box-sizing: border-box; }
  .names { display: grid; align-content: center; gap: 2px; min-width: 0; }
  .names * { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  b { font-size: 18px; }
  span { color: var(--text-2); }
  .bar { height: 4px; border-radius: 2px; background: var(--raise); overflow: hidden; }
  #fill { display: block; width: 0; height: 100%; background: var(--accent-hi); }
  .keys { display: flex; justify-content: center; gap: 8px; }
  button { width: 48px; height: 48px; border: 0; border-radius: 12px; background: var(--raise); color: var(--text); }
  button:active { background: var(--accent); color: var(--on-accent); }
  svg { width: 24px; height: 24px; fill: currentColor; }
</style>
<script>
  let last = {};
  dashhub.on((s) => {
    last = s;
    title.textContent = s["media.title"] || "Nothing playing";
    artist.textContent = s["media.artist"] ?? "";
    icon.setAttribute("d", s["media.playing"] ? "M6 5h4v14H6zM14 5h4v14h-4z" : "M7 4v16l13-8z");
  });
  setInterval(() => {
    const length = last["media.dur"] || 0;
    const played = (last["media.pos"] || 0) + (last["media.playing"] ? dashhub.now() / 1000 - last["media.at"] : 0);
    fill.style.width = length ? Math.min(played / length, 1) * 100 + "%" : "0";
  }, 500);
</script>
<script type="application/json" id="dashhub">
{
  "actions": [
    { "do": "media.prev", "note": "Previous track" },
    { "do": "media.toggle", "note": "Play or pause" },
    { "do": "media.next", "note": "Next track" }
  ]
}
</script>`;

const GAUGE = `<div class="gauge">
  <svg viewBox="0 0 120 64" aria-hidden="true">
    <path class="track" d="M10 58 A50 50 0 0 1 110 58" pathLength="100" />
    <path id="arc" d="M10 58 A50 50 0 0 1 110 58" pathLength="100" />
  </svg>
  <b id="reading">?</b>
  <span id="caption"></span>
</div>
<style>
  .gauge { display: grid; place-items: center; align-content: center; height: 100%; padding: 12px; box-sizing: border-box; }
  svg { width: min(100%, 220px); }
  path { fill: none; stroke-width: 10; stroke-linecap: round; }
  .track { stroke: var(--raise); }
  #arc { stroke-dasharray: 0 100; transition: stroke-dasharray 0.4s; }
  b { margin-top: -1.4em; font-size: 28px; font-variant-numeric: tabular-nums; }
  span { color: var(--text-2); }
</style>
<script>
  dashhub.on((s, settings) => {
    const raw = s[settings.source];
    const n = Number(raw?.value ?? raw);
    const known = raw != null && Number.isFinite(n);
    const pct = known ? Math.min(Math.max((n / (settings.max || 100)) * 100, 0), 100) : 0;
    arc.style.strokeDasharray = pct + " 100";
    arc.style.stroke = pct > settings.warn ? "#ef6b5b" : settings.color || "var(--accent-hi)";
    reading.textContent = known ? Math.round(n) : "?";
    caption.textContent = settings.label;
  });
</script>
<script type="application/json" id="dashhub">
{
  "settings": [
    { "key": "source", "label": "Variable", "type": "path", "default": "system.cpu" },
    { "key": "label", "label": "Name", "type": "text", "default": "CPU" },
    { "key": "max", "label": "Full scale", "type": "number", "default": 100 },
    { "key": "warn", "label": "Warn above (%)", "type": "number", "default": 85, "min": 0, "max": 100, "step": 5 },
    { "key": "color", "label": "Arc color", "type": "color", "default": "" }
  ]
}
</script>`;

const THEME = `dashhub.on((s, settings, theme) => {
  ctx.fillStyle = theme.accent;
  document.body.classList.toggle("light", theme.mode === "light");
});`;

const POSITION = `const played = s["media.pos"] + (s["media.playing"] ? dashhub.now() / 1000 - s["media.at"] : 0);`;

const TITLE = "docs-custom-html.custom_html_widgets_in_dashhub";
const DESCRIPTION = "docs-custom-html.build_your_own_dashhub_widget_in";

const STEPS = [
	{ name: "docs-custom-html.add_the_widget", text: "docs-custom-html.in_the_dashhub_editor_open_the" },
	{ name: "docs-custom-html.paste_your_code", text: "docs-custom-html.in_the_widgets_settings_replace_the" },
	{ name: "docs-custom-html.read_a_variable", text: "docs-custom-html.write_a_variables_full_name_in" },
	{ name: "docs-custom-html.declare_an_action", text: "docs-custom-html.add_a_json_block_with_the" },
	{ name: "docs-custom-html.try_it_on_a_screen", text: "docs-custom-html.the_editor_ignores_taps_on_the" },
];

export const loader = () => ({ origin: env.publicUrl });

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: TITLE,
		description: DESCRIPTION,
		origin,
		path: "/docs/custom-html",
		type: "article",
		jsonLd: [
			article(origin, { title: TITLE, description: DESCRIPTION, path: "/docs/custom-html" }),
			howTo(t("docs-custom-html.make_a_custom_html_widget_in"), STEPS, "PT5M"),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				[t("docs-custom-html.custom_html"), "/docs/custom-html"],
			]),
		],
	});
}

export default function CustomHtmlGuide() {
	return (
		<DocPage
			crumb={t("docs-custom-html.custom_html")}
			title={t("docs-custom-html.make_your_own_widget_in_html")}
			lede={t("docs-custom-html.when_no_widget_shows_what_you")}
			toc={[
				["start", t("docs-custom-html.your_first_widget")],
				["how", t("docs-custom-html.how_it_fits_together")],
				["values", t("docs-custom-html.read_variables")],
				["press", t("docs-custom-html.run_actions")],
				["manifest", t("docs-custom-html.declare_actions_and_settings")],
				["colors", t("docs-custom-html.match_the_decks_colors")],
				["examples", t("docs-custom-html.examples")],
				["api", t("docs-custom-html.page_api")],
				["settings", t("docs-custom-html.setting_types")],
				["editor", t("docs-custom-html.the_large_editor")],
				["safety", t("docs-custom-html.sandbox_and_network")],
				["share", t("docs-custom-html.share_and_update")],
				["web", t("docs-custom-html.show_a_web_page_instead")],
				["trouble", t("docs-custom-html.if_something_goes_wrong")],
			]}>
			<h2 id="start">{t("docs-custom-html.your_first_widget")}</h2>
			<p>{t("docs-custom-html.this_takes_about_two_minutes_and")}</p>
			<ol>
				<li>{rich("docs-custom-html.open_the_editor_then_the_library", [<strong key={0} />, <strong key={1} />])}</li>
				<li>
					{rich("docs-custom-html.click_copy_below_then_replace_the", [
						<strong key={0} />,
						<strong key={1} />,
						<DocCodeBlock key={2} language="HTML">
							{QUICK}
						</DocCodeBlock>,
					])}
				</li>
				<li>{rich("docs-custom-html.the_tile_shows_the_song_at", [<strong key={0} />, <em key={1} />, <strong key={2} />])}.</li>
				<li>{t("docs-custom-html.tap_the_tile_on_a_phone")}</li>
			</ol>
			<p>{rich("docs-custom-html.the_code_is_a_page_body", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />])}</p>

			<h2 id="how">{t("docs-custom-html.how_it_fits_together")}</h2>
			<ol className="api-flow" aria-label={t("docs-custom-html.from_your_code_to_the_pc")}>
				<li>
					<strong>{t("docs-custom-html.code")}</strong>
					<span>{t("docs-custom-html.your_html_css_and_javascript_saved")}</span>
				</li>
				<li>
					<strong>{t("docs-custom-html.variables")}</strong>
					<span>{t("docs-custom-html.dashhub_sends_the_variables_you_share")}</span>
				</li>
				<li>
					<strong>{t("docs-custom-html.page")}</strong>
					<span>{t("docs-custom-html.runs_in_a_closed_frame_on")}</span>
				</li>
				<li>
					<strong>{t("docs-custom-html.actions")}</strong>
					<span>{rich("docs-custom-html.a_tap_calls_dashhub_press_and", [<code key={0} />])}</span>
				</li>
			</ol>

			<h2 id="values">{t("docs-custom-html.read_variables")}</h2>
			<p>{rich("docs-custom-html.the_page_gets_dashhubs_variables_in", [<code key={0} />, <code key={1} />])}</p>
			<DocCodeBlock language="JavaScript">{ON}</DocCodeBlock>
			<h3 id="which-variables-reach-the-page">{t("docs-custom-html.which_variables_reach_the_page")}</h3>
			<ul>
				<li>{rich("docs-custom-html.the_ones_your_code_writes_in", [<code key={0} />])}</li>
				<li>{rich("docs-custom-html.the_ones_you_add_under_state", [<strong key={0} />])}</li>
				<li>{rich("docs-custom-html.the_ones_picked_in_a_path", [<a key={0} href="#settings" />])}</li>
			</ul>
			<p>{rich("docs-custom-html.nothing_else_reaches_the_page_state", [<strong key={0} />, <em key={1} />, <code key={2} />])}</p>
			<p className="note">
				<Icon name="info" size={18} />
				<span>{rich("docs-custom-html.write_names_whole_dashhub_cant_spot", [<strong key={0} />, <code key={1} />, <strong key={2} />])}</span>
			</p>
			<h3 id="find-a-variables-name">{t("docs-custom-html.find_a_variables_name")}</h3>
			<p>
				{rich("docs-custom-html.click_insert_a_variable_in_the", [
					<strong key={0} />,
					<a key={1} href="#editor" />,
					<strong key={2} />,
					<strong key={3} />,
					<code key={4} />,
					<code key={5} />,
					<code key={6} />,
				])}
			</p>
			<DocTable label={t("docs-custom-html.shared_variables")}>
				<thead>
					<tr>
						<th>{t("docs-custom-html.name")}</th>
						<th>{t("docs-custom-html.what_it_holds")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>media.title</code>, <code>media.artist</code>, <code>media.app</code>, <code>media.playing</code>
						</td>
						<td>{t("docs-custom-html.whats_playing_on_the_pc_the")}</td>
					</tr>
					<tr>
						<td>
							<code>media.pos</code>, <code>media.dur</code>, <code>media.at</code>
						</td>
						<td>{rich("docs-custom-html.the_position_in_the_track_and", [<a key={0} href="#clock" />])}.</td>
					</tr>
					<tr>
						<td>
							<code>system.cpu</code>, <code>system.ram</code>
						</td>
						<td>{t("docs-custom-html.the_pcs_processor_and_memory_use")}</td>
					</tr>
					<tr>
						<td>
							<code>push.temperature</code>
						</td>
						<td>
							{rich("docs-custom-html.a_value_a_script_sent_to", [
								<code key={0} />,
								<code key={1} />,
								<code key={2} />,
								<code key={3} />,
								<code key={4} />,
								<Link key={5} to="/docs/webhooks" />,
							])}
							.
						</td>
					</tr>
					<tr>
						<td>
							<code>api.weather</code>
						</td>
						<td>{rich("docs-custom-html.what_you_kept_from_an_api", [<Link key={0} to="/docs/api-requests" />, <code key={1} />])}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-custom-html.the_list_depends_on_the_extensions", [<code key={0} />])}</p>

			<h2 id="press">{t("docs-custom-html.run_actions")}</h2>
			<p>{rich("docs-custom-html.the_actions_the_page_may_run", [<strong key={0} />, <code key={1} />])}</p>
			<p>{rich("docs-custom-html.to_give_each_button_of_your", [<code key={0} />, <code key={1} />])}</p>
			<p>{rich("docs-custom-html.the_page_cant_send_a_value", [<code key={0} />, <code key={1} />])}</p>
			<p className="note">
				<Icon name="info" size={18} />
				<span>{rich("docs-custom-html.test_taps_on_a_screen_the", [<strong key={0} />, <code key={1} />])}</span>
			</p>

			<h2 id="manifest">{t("docs-custom-html.declare_actions_and_settings")}</h2>
			<p>{t("docs-custom-html.your_code_can_say_what_it")}</p>
			<DocCodeBlock language="HTML">{MANIFEST}</DocCodeBlock>
			<p>{rich("docs-custom-html.dashhub_reads_the_block_as_plain", [<code key={0} />])}</p>
			<h3 id="actions">{t("docs-custom-html.actions_2")}</h3>
			<p>{rich("docs-custom-html.each_entry_is_an_action_written", [<code key={0} />, <code key={1} />, <Link key={2} to="/docs/widgets" />])}</p>
			<ul>
				<li>{rich("docs-custom-html.the_editor_shows_what_the_code", [<strong key={0} />, <strong key={1} />])}</li>
				<li>{t("docs-custom-html.changing_a_note_afterwards_doesnt_bring")}</li>
			</ul>
			<p className="note">
				<Icon name="shield" size={18} />
				<span>{rich("docs-custom-html.actions_that_can_change_your_pc", [<strong key={0} />])}</span>
			</p>
			<h3 id="manifest-settings">{t("docs-custom-html.settings")}</h3>
			<p>
				{rich("docs-custom-html.each_entry_becomes_a_field_under", [
					<strong key={0} />,
					<code key={1} />,
					<code key={2} />,
					<code key={3} />,
					<a key={4} href="#settings" />,
				])}
				.
			</p>
			<h3 id="translations">{t("docs-custom-html.translations")}</h3>
			<p>{rich("docs-custom-html.give_your_labels_in_other_languages", [<code key={0} />])}</p>
			<DocCodeBlock language="HTML">{TRANSLATIONS}</DocCodeBlock>
			<h3 id="requires">{t("docs-custom-html.requires")}</h3>
			<p>{rich("docs-custom-html.list_the_extensions_your_widget", [<strong key={0} />])}</p>
			<DocCodeBlock language="HTML">{REQUIRES}</DocCodeBlock>
			<p>{rich("docs-custom-html.while_an_extension_is_off", [<strong key={0} />])}</p>
			<p>{rich("docs-custom-html.if_your_page_only_makes_sense", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />])}</p>
			<p>{rich("docs-custom-html.to_share_your_widget_you_can", [<code key={0} />, <code key={1} />])}</p>
			<h3 id="permissions">{t("docs-custom-html.permissions")}</h3>
			<p>{t("docs-custom-html.a_widget_that_someone_else_shared")}</p>
			<DocCodeBlock language="HTML">{PERMISSIONS}</DocCodeBlock>
			<p>{rich("docs-custom-html.whoever_adds_the_widget_sees_the", [<strong key={0} />, <strong key={1} />, <code key={2} />])}</p>

			<h2 id="colors">{t("docs-custom-html.match_the_decks_colors")}</h2>
			<p>{t("docs-custom-html.the_page_gets_the_decks_colors")}</p>
			<DocTable label={t("docs-custom-html.theme_colors")}>
				<tbody>
					<tr>
						<td>
							<code>var(--text)</code>, <code>var(--text-2)</code>
						</td>
						<td>{t("docs-custom-html.main_text_and_quieter_text")}</td>
					</tr>
					<tr>
						<td>
							<code>var(--accent)</code>, <code>var(--accent-hi)</code>, <code>var(--on-accent)</code>
						</td>
						<td>{t("docs-custom-html.the_accent_its_lighter_shade_and")}</td>
					</tr>
					<tr>
						<td>
							<code>var(--tile)</code>, <code>var(--raise)</code>, <code>var(--ground)</code>, <code>var(--line)</code>
						</td>
						<td>{t("docs-custom-html.tile_background_raised_parts_page_background")}</td>
					</tr>
					<tr>
						<td>
							<code>var(--icon)</code>, <code>var(--tile-bg)</code>
						</td>
						<td>{t("docs-custom-html.the_icon_color_and_the_background")}</td>
					</tr>
					<tr>
						<td>
							<code>var(--ts)</code>
						</td>
						<td>{rich("docs-custom-html.the_widgets_text_size_as_a", [<code key={0} />])}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-custom-html.these_variables_are_read_inside_the", [<strong key={0} />])}</p>
			<p>
				{rich("docs-custom-html.to_use_the_colors_in_javascript", [
					<code key={0} />,
					<code key={1} />,
					<code key={2} />,
					<code key={3} />,
					<code key={4} />,
					<code key={5} />,
					<code key={6} />,
					<code key={7} />,
					<code key={8} />,
					<code key={9} />,
					<code key={10} />,
					<code key={11} />,
					<code key={12} />,
					<code key={13} />,
					<code key={14} />,
					<code key={15} />,
					<code key={16} />,
					<code key={17} />,
				])}
			</p>
			<DocCodeBlock language="JavaScript">{THEME}</DocCodeBlock>
			<p>{rich("docs-custom-html.to_see_how_the_widget_was", [<code key={0} />, <code key={1} />])}</p>
			<DocTable label={t("docs-custom-html.tile_settings")}>
				<tbody>
					<tr>
						<td>
							<code>transparent</code>
						</td>
						<td>{rich("docs-custom-html.true_when_transparent_background_is_on", [<code key={0} />, <strong key={1} />])}</td>
					</tr>
					<tr>
						<td>
							<code>own_background</code>, <code>own_text_color</code>, <code>own_icon_color</code>
						</td>
						<td>{rich("docs-custom-html.true_when_a_color_was_picked", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />, <code key={4} />])}</td>
					</tr>
					<tr>
						<td>
							<code>photo</code>
						</td>
						<td>{rich("docs-custom-html.true_when_the_tile_has_a", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>text_size</code>
						</td>
						<td>{t("docs-custom-html.the_text_size_as_0_85")}</td>
					</tr>
					<tr>
						<td>
							<code>opacity</code>, <code>corners</code>
						</td>
						<td>{rich("docs-custom-html.the_values_picked_or_null", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>look</code>, <code>look_name</code>
						</td>
						<td>{rich("docs-custom-html.the_position_counting_from_1_and", [<code key={0} />])}</td>
					</tr>
				</tbody>
			</DocTable>

			<h2 id="examples">{t("docs-custom-html.examples")}</h2>
			<h3 id="a-player-with-its-own-keys">{t("docs-custom-html.a_player_with_its_own_keys")}</h3>
			<p>{rich("docs-custom-html.three_buttons_each_running_its_own", [<code key={0} />])}</p>
			<DocCodeBlock language="HTML">{PLAYER}</DocCodeBlock>
			<h3 id="a-gauge-you-set-up-from">{t("docs-custom-html.a_gauge_you_set_up_from")}</h3>
			<p>
				{rich("docs-custom-html.this_one_has_no_action_and", [
					<strong key={0} />,
					<code key={1} />,
					<strong key={2} />,
					<code key={3} />,
					<code key={4} />,
					<strong key={5} />,
				])}
			</p>
			<DocCodeBlock language="HTML">{GAUGE}</DocCodeBlock>
			<p>
				{rich("docs-custom-html.in_these_examples_elements_are_reached", [
					<code key={0} />,
					<code key={1} />,
					<code key={2} />,
					<code key={3} />,
					<code key={4} />,
					<code key={5} />,
				])}
			</p>

			<h2 id="api">{t("docs-custom-html.page_api")}</h2>
			<p>{rich("docs-custom-html.every_page_gets_a_dashhub_object", [<code key={0} />])}</p>
			<DocTable label={t("docs-custom-html.page_api")}>
				<thead>
					<tr>
						<th>{t("docs-custom-html.name")}</th>
						<th>{t("docs-custom-html.what_it_does")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>dashhub.state</code>
						</td>
						<td>{rich("docs-custom-html.the_shared_variables_each_under_its", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.on(fn)</code>
						</td>
						<td>{rich("docs-custom-html.calls_fn_state_settings_theme_tile", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.settings</code>
						</td>
						<td>{t("docs-custom-html.the_values_of_the_settings_the")}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.theme</code>
						</td>
						<td>
							{rich("docs-custom-html.the_tiles_colors_as_rgb_values", [
								<code key={0} />,
								<code key={1} />,
								<code key={2} />,
								<code key={3} />,
								<a key={4} href="#colors" />,
							])}
							.
						</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.tile</code>
						</td>
						<td>{t("docs-custom-html.how_the_widgets_tile_was_set")}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.press()</code>
						</td>
						<td>{t("docs-custom-html.runs_all_the_widgets_actions_in")}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.press(n)</code>
						</td>
						<td>{rich("docs-custom-html.runs_only_the_action_at_position", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.now()</code>
						</td>
						<td>{t("docs-custom-html.the_pcs_clock_in_milliseconds")}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.press(n, value)</code>
						</td>
						<td>{rich("docs-custom-html.runs_the_action_with_a_number", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.play(sound, options)</code>
						</td>
						<td>{rich("docs-custom-html.hands_a_sound_to_dashhub", [<code key={0} />, <strong key={1} />])}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.stop()</code>
						</td>
						<td>{rich("docs-custom-html.stops_the_sound_at_once_or", [<code key={0} />, <code key={1} />, <code key={2} />])}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.save(data)</code>
						</td>
						<td>{rich("docs-custom-html.keeps_something_for_the_next_time", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>dashhub.lang</code>
						</td>
						<td>{rich("docs-custom-html.dashhubs_language_and_its_locale", [<code key={0} />, <code key={1} />])}</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-custom-html.the_last_five_rows_need_a", [<code key={0} />])}</p>
			<h3 id="clock">{t("docs-custom-html.follow_a_position_in_time")}</h3>
			<p>{rich("docs-custom-html.some_variables_are_tied_to_a", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />])}:</p>
			<DocCodeBlock language="JavaScript">{POSITION}</DocCodeBlock>
			<p>{t("docs-custom-html.every_screen_then_shows_the_same")}</p>

			<h2 id="settings">{t("docs-custom-html.setting_types")}</h2>
			<DocTable label={t("docs-custom-html.setting_types")}>
				<thead>
					<tr>
						<th>{t("docs-custom-html.type")}</th>
						<th>{t("docs-custom-html.field_in_the_panel")}</th>
						<th>{t("docs-custom-html.what_the_page_gets")}</th>
					</tr>
				</thead>
				<tbody>
					<tr>
						<td>
							<code>text</code>
						</td>
						<td>{t("docs-custom-html.a_text_box")}</td>
						<td>{t("docs-custom-html.a_string_up_to_500_characters")}</td>
					</tr>
					<tr>
						<td>
							<code>number</code>
						</td>
						<td>{rich("docs-custom-html.a_number_box_or_a_slider", [<code key={0} />, <code key={1} />, <code key={2} />])}</td>
						<td>{rich("docs-custom-html.a_number_kept_between_min_and", [<code key={0} />, <code key={1} />])}</td>
					</tr>
					<tr>
						<td>
							<code>bool</code>
						</td>
						<td>{t("docs-custom-html.a_switch")}</td>
						<td>{rich("docs-custom-html.true_or_false", [<code key={0} />, <code key={1} />])}</td>
					</tr>
					<tr>
						<td>
							<code>select</code>
						</td>
						<td>{rich("docs-custom-html.a_list_of_choices_from_options", [<code key={0} />, <code key={1} />])}</td>
						<td>{t("docs-custom-html.the_chosen_value")}</td>
					</tr>
					<tr>
						<td>
							<code>color</code>
						</td>
						<td>{t("docs-custom-html.text_color_swatches_with_auto_first")}</td>
						<td>{rich("docs-custom-html.a_css_color_or_an_empty", [<code key={0} />])}</td>
					</tr>
					<tr>
						<td>
							<code>path</code>
						</td>
						<td>{t("docs-custom-html.the_variable_picker")}</td>
						<td>{rich("docs-custom-html.a_variables_name_which_is_also", [<code key={0} />])}.</td>
					</tr>
				</tbody>
			</DocTable>
			<p>{rich("docs-custom-html.each_setting_has_a_key_a", [<code key={0} />, <code key={1} />, <code key={2} />, <code key={3} />, <code key={4} />])}</p>
			<h3 id="limits">{t("docs-custom-html.limits")}</h3>
			<ul>
				<li>{t("docs-custom-html.up_to_32_actions_and_24")}</li>
				<li>{rich("docs-custom-html.a_key_starts_with_a_letter", [<code key={0} />, <code key={1} />])}</li>
				<li>{rich("docs-custom-html.a_label_holds_up_to_60", [<code key={0} />, <code key={1} />])}</li>
				<li>{t("docs-custom-html.an_entry_dashhub_cant_read_is")}</li>
			</ul>

			<h2 id="editor">{t("docs-custom-html.the_large_editor")}</h2>
			<p>{rich("docs-custom-html.the_field_in_the_settings_panel", [<strong key={0} />])}</p>
			<ul>
				<li>{t("docs-custom-html.line_numbers_sit_on_the_left")}</li>
				<li>{rich("docs-custom-html.tab_indents_the_line_or_the", [<kbd key={0} />, <kbd key={1} />, <kbd key={2} />, <kbd key={3} />])}</li>
				<li>{rich("docs-custom-html.format_puts_each_tag_on_its", [<strong key={0} />, <code key={1} />, <code key={2} />])}</li>
				<li>{rich("docs-custom-html.insert_a_variable_lists_every_dashhub", [<strong key={0} />])}</li>
				<li>{rich("docs-custom-html.preview_shows_the_widget_on_the", [<strong key={0} />])}</li>
				<li>{t("docs-custom-html.problems_show_under_the_code_with")}</li>
			</ul>
			<p>{rich("docs-custom-html.theres_no_syntax_coloring_so_the", [<strong key={0} />])}</p>

			<h2 id="safety">{t("docs-custom-html.sandbox_and_network")}</h2>
			<p>{t("docs-custom-html.your_code_runs_in_a_sandboxed")}</p>
			<ul>
				<li>{t("docs-custom-html.it_has_no_local_storage_and")}</li>
				<li>{t("docs-custom-html.it_only_sees_the_variables_you")}</li>
				<li>{t("docs-custom-html.only_the_pc_can_change_the")}</li>
			</ul>
			<h3 id="your-own-code">{t("docs-custom-html.your_own_code")}</h3>
			<p>{rich("docs-custom-html.code_you_type_or_paste_in", [<strong key={0} />])}</p>
			<h3 id="code-from-someone-else">{t("docs-custom-html.code_from_someone_else")}</h3>
			<p>{rich("docs-custom-html.a_widget_added_from_the_market", [<Link key={0} to="/docs/widgets#html" />])}</p>
			<p>{rich("docs-custom-html.webrtc_is_off_for_shared_code", [<a key={0} href="#permissions" />, <strong key={1} />, <code key={2} />])}</p>
			<p>{t("docs-custom-html.the_variables_you_share_still_matter")}</p>
			<p>{t("docs-custom-html.a_profile_you_import_can_contain")}</p>

			<h2 id="share">{t("docs-custom-html.share_and_update")}</h2>
			<p>{rich("docs-custom-html.to_share_a_widget_copy_it", [<Link key={0} to="/share?kind=widget" />, <Link key={1} to="/docs/widgets#share" />, <strong key={2} />])}</p>
			<p>{rich("docs-custom-html.widgets_and_themes_added_from_the", [<strong key={0} />])}</p>

			<h2 id="web">{t("docs-custom-html.show_a_web_page_instead")}</h2>
			<p>{rich("docs-custom-html.to_show_an_existing_site_rather", [<strong key={0} />, <strong key={1} />])}</p>

			<h2 id="trouble">{t("docs-custom-html.if_something_goes_wrong")}</h2>
			<h3 id="a-variable-stays-empty">{t("docs-custom-html.a_variable_stays_empty")}</h3>
			<p>{rich("docs-custom-html.check_the_name_in_insert_a", [<strong key={0} />, <strong key={1} />])}</p>
			<h3 id="nothing-shows-on-the-tile">{t("docs-custom-html.nothing_shows_on_the_tile")}</h3>
			<p>{rich("docs-custom-html.open_the_large_editor_and_read", [<strong key={0} />])}</p>
			<h3 id="a-tap-does-nothing">{t("docs-custom-html.a_tap_does_nothing")}</h3>
			<ul>
				<li>{t("docs-custom-html.taps_do_nothing_in_the_editor")}</li>
				<li>{rich("docs-custom-html.check_that_the_widget_has_actions", [<strong key={0} />])}</li>
				<li>{rich("docs-custom-html.with_dashhub_press_n_check_that", [<code key={0} />, <code key={1} />])}.</li>
			</ul>
			<h3 id="a-shared-widget-cant-load-something">{t("docs-custom-html.a_shared_widget_cant_load_something")}</h3>
			<p>{rich("docs-custom-html.select_it_in_the_editor_the", [<strong key={0} />])}</p>
			<h3 id="still-stuck">{t("docs-custom-html.still_stuck")}</h3>
			<p>
				{rich("docs-custom-html.look_at_the_other_questions_and", [<Link key={0} to="/docs/faq" />, <a key={1} href="https://github.com/alexistb2904/DashHub/issues" />])}
			</p>
		</DocPage>
	);
}
