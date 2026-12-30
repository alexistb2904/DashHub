import { Fragment } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { actionMeta, api, deck, desktopOptions, editingServer, machineFor, pageIndex, platformOf, plugins, say, type Field, type Page, type Widget } from "../core/store";
import { editedChild } from "../widgets/Stack";
import { cpuTemperatureSetup } from "../widgets/cpuTemperature";
import { ACCENT, allWidgets, BACKGROUND, BACKGROUND_PHOTO, CLICK_WHEN, GIVE_TO, INK, SHOW_WHEN, TEXT_FIT, TEXT_SIZE, TILE_STYLE, translateField } from "../widgets/definitions";
import { actionLabels, nameOf } from "./catalog";
import { Fields, visibleFields } from "./fields/Fields";
import { units } from "./format";
import { condsText } from "./logic/Conditions";
import { Gestures, States } from "./logic/Logic";
import { autoLine, machineList, machineName, machineOptions } from "./machines";
import {
	addToStack,
	aimTile,
	arrangePage,
	dialTop,
	duplicateWidget,
	extensionOf,
	fits,
	isDesktop,
	isDial,
	isKeys,
	makeStack,
	moveInStack,
	monitorOf,
	mutate,
	patchWidget,
	placeWidget,
	relayedMachines,
	relayedOf,
	removePage,
	removeWidget,
	selected,
	stackOf,
	stepOf,
	blockOf,
	patchPicked,
	pickedTiles,
	tilesOf,
} from "./model";
import { DeckPanel, levelOf, noteOf } from "./StreamDeck";
import { BlockPanel, PixelBox } from "./Desktop";
import { inPixels, inside } from "../core/layout/desktop";
import { Select, Switch, type Option } from "./ui";
import { NeedsNotice } from "./code/Requirements";
import { QuickSettings } from "./extensions/ExtensionDetail";
import { missingFields, WidgetSetup } from "./extensions/WidgetSetup";
import { Looks } from "./logic/Looks";
import { SharedNotice } from "./code/WidgetCode";

const SIZES: [number, number][] = [
	[1, 4],
	[2, 2],
	[4, 2],
	[2, 4],
	[4, 4],
	[8, 4],
	[2, 6],
];

const APPEARANCE = new Set([
	"icon",
	"iconOn",
	"iconSize",
	"iconFit",
	"showLabel",
	"bg",
	"bgOn",
	"bgImage",
	"bgDim",
	"opacity",
	"corners",
	"textColor",
	"iconColor",
	"textColorOn",
	"iconColorOn",
	"accent",
	"palette",
	"colors",
	"steps",
	"paint",
	"cells",
	"shape",
	"stroke",
	"area",
	"points",
	"stack",
	"donut",
	"grid",
	"legend",
	"zero",
	"header",
	"size",
	"align",
	"direction",
	"showValue",
	"compact",
	"seek",
	"hours",
	"design",
	"textSize",
	"textFit",
	"look",
]);
// What "Use the theme's style" clears: the tile's own colours, transparency and corners.
const OWN_STYLE = ["bg", "bgOn", "opacity", "corners", "textColor", "iconColor", "accent", "textColorOn", "iconColorOn"];
const BEHAVIOUR = new Set([
	"actions",
	"holdActions",
	"holdTime",
	"doubleActions",
	"confirm",
	"holdConfirm",
	"doubleConfirm",
	"leftActions",
	"rightActions",
	"rules",
	"cycle",
	"expand",
	"swipePages",
]);
const BUTTON_LOGIC = new Set(["actions", "holdActions", "doubleActions", "confirm", "holdConfirm", "doubleConfirm", "leftActions", "rightActions", "rules", "cycle"]);
const LIT = new Set(["iconOn", "bgOn", "textColorOn", "iconColorOn"]);

const always = (machines: Option[]) => machines.map((m) => ({ ...m, label: t("editor.machine_always", { name: m.label }) }));
// "profile" on a tile is the screen's own computer, whatever its page is pinned to.
const screenAim = (): Option => ({ value: "profile", label: t("editor.machine_each_screen"), icon: "monitor", hint: t("editor.machine_each_screen_hint") });

function Section({ title, children, closed }: { title: string; children: any; closed?: boolean }) {
	return (
		<details class="section" open={!closed}>
			<summary>
				{title}
				<Icon name="chevron-down" size={14} />
			</summary>
			<div class="section-body">{children}</div>
		</details>
	);
}

function Stepper({
	label,
	value,
	min,
	max,
	text,
	step = 1,
	onChange,
}: {
	label: string;
	value: number;
	min: number;
	max: number;
	text?: string;
	step?: number;
	onChange: (v: number) => void;
}) {
	return (
		<div class="stepper">
			<span class="label">{label}</span>
			<button type="button" class="mini" aria-label={t("editor.decrease_label", { label })} disabled={value - step < min} onClick={() => onChange(value - step)}>
				<Icon name="minus" size={14} />
			</button>
			<output>{text ?? units(value)}</output>
			<button type="button" class="mini" aria-label={t("editor.increase_label", { label })} disabled={value + step > max} onClick={() => onChange(value + step)}>
				<Icon name="plus" size={14} />
			</button>
		</div>
	);
}

export function DialPanel({ w }: { w: Widget }) {
	const meta = allWidgets().find((m) => m.type === "dial")!;
	const mode = w.mode ?? "follow";
	const patch = (p: Partial<Widget>) => patchWidget(w.id, p);
	return (
		<>
			<header class="insp-head">
				<span class="lib-icon">
					<Icon name={meta.icon} size={20} />
				</span>
				<span class="lib-text">
					<span>{t("streamdeck.dial_n", { n: w.x / 2 + 1 })}</span>
					<span class="lib-hint">{t("streamdeck.title")}</span>
				</span>
				{mode !== "follow" && (
					<button type="button" class="mini danger" title={t("streamdeck.dial_reset")} aria-label={t("streamdeck.dial_reset")} onClick={() => removeWidget(w.id)}>
						<Icon name="refresh" size={16} />
					</button>
				)}
			</header>
			<Section title={t("streamdeck.dial_this_page")}>
				<Fields fields={meta.fields} values={w} onChange={patch} />
				<span class="hint">{t(`streamdeck.dial_hint_${mode}`)}</span>
			</Section>
			{mode === "actions" && (
				<Section title={t("editor.behavior")}>
					<Gestures w={w} onChange={patch} />
				</Section>
			)}
		</>
	);
}

function StackChildren({ page, stack }: { page: Page; stack: Widget }) {
	const kids: Widget[] = stack.children ?? [];
	const fromPage = page.widgets.filter((x) => x.id !== stack.id && x.type !== "stack" && !isDial(x));
	const types = allWidgets().filter((m) => m.type !== "stack" && m.type !== "dial");
	const row = (c: Widget, i: number) => {
		const name = nameOf(c);
		const when = c.showWhen ? condsText([c.showWhen]) || (c.showWhen.conds?.length ? t("logic.condition_to_pick") : "") : "";
		return (
			<li key={c.id} class="stack-row">
				<button type="button" class="pickrow" onClick={() => (selected.value = c.id)}>
					<span class="app-badge">
						<Icon name={c.icon || allWidgets().find((m) => m.type === c.type)?.icon || "grid"} size={16} />
					</span>
					<span class="picker-text">
						<span>{name}</span>
						<span class="picker-sub">{t(when ? "editor.stack_when" : "editor.stack_always", { path: when })}</span>
					</span>
				</button>
				<button
					type="button"
					class="mini"
					aria-label={t("editor.stack_up", { name })}
					title={t("editor.stack_up", { name })}
					disabled={i === 0}
					onClick={() => moveInStack(stack.id, c.id, -1)}>
					<Icon name="chevron-up" size={16} />
				</button>
				<button
					type="button"
					class="mini"
					aria-label={t("editor.stack_down", { name })}
					title={t("editor.stack_down", { name })}
					disabled={i === kids.length - 1}
					onClick={() => moveInStack(stack.id, c.id, 1)}>
					<Icon name="chevron-down" size={16} />
				</button>
				<button
					type="button"
					class="mini danger"
					aria-label={t("editor.stack_remove", { name })}
					title={t("editor.stack_remove", { name })}
					onClick={() => removeWidget(c.id)}>
					<Icon name="trash" size={16} />
				</button>
			</li>
		);
	};
	return (
		<Section title={t("editor.stack_widgets")}>
			{kids.length ? <ul class="stack-list">{kids.map(row)}</ul> : <p class="hint">{t("editor.stack_none_yet")}</p>}
			<Select
				adder
				label={t("editor.stack_add")}
				placeholder={t("editor.stack_add")}
				value=""
				onChange={(v) => addToStack(stack.id, v)}
				options={[
					...fromPage.map((x) => ({ value: x.id, label: nameOf(x), icon: x.icon || types.find((m) => m.type === x.type)?.icon, group: t("editor.stack_from_page") })),
					...types.map((m) => ({ value: `new:${m.type}`, label: m.label, icon: m.icon, group: t("editor.stack_new_widget") })),
				]}
			/>
			<span class="hint">{t(stack.mode === "first" ? "editor.stack_order_first" : "editor.stack_order")}</span>
		</Section>
	);
}

/** The settings of a widget that are not about its place, in their order. */
function fieldsOf(w: Widget, keys = false): Field[] {
	return [
		...(allWidgets().find((m) => m.type === w.type)?.fields ?? []),
		...(w.type === "text" || (keys && w.type !== "button") ? [] : [TEXT_SIZE]),
		...(keys ? [] : [TEXT_FIT]),
		BACKGROUND,
		...TILE_STYLE,
		...INK,
		...(keys && w.type === "button" ? [] : [ACCENT]),
		...(["gallery", "video", "web", "html"].includes(w.type) ? [] : BACKGROUND_PHOTO),
	];
}

/** What the selected widgets can all look like, changed on every one of them. It shows the values of the last one taken. */
export function SharedLook({ page, last }: { page: Page; last: Widget }) {
	const all = pickedTiles(page);
	if (!all.length) return null;
	const shown = all.find((w) => w === last || (last.children as Widget[] | undefined)?.includes(w)) ?? all[0];
	const same = (f: Field) => JSON.stringify([f.key, f.kind, f.choices]);
	const others = [...new Map(all.map((w) => [w.type, w])).values()].map((w) => new Set(fieldsOf(w).map(same)));
	const fields = fieldsOf(shown).filter((f) => APPEARANCE.has(f.key) && !LIT.has(f.key) && others.every((had) => had.has(same(f))));
	return (
		<Section title={t("editor.appearance")}>
			<span class="hint">{t("desktop.many_look")}</span>
			<Fields key={shown.id} fields={fields} values={shown} onChange={patchPicked} />
			{all.some((w) => OWN_STYLE.some((k) => w[k] !== undefined && w[k] !== "")) && (
				<button type="button" class="btn small tile-style-reset" onClick={() => patchPicked(Object.fromEntries(OWN_STYLE.map((k) => [k, undefined])))}>
					<Icon name="palette" size={14} />
					{t("editor.style_reset")}
				</button>
			)}
		</Section>
	);
}

export function WidgetPanel({ page, w }: { page: Page; w: Widget }) {
	const [setup, setSetup] = useState(false);
	const meta = allWidgets().find((m) => m.type === w.type);
	const stack = stackOf(deck.value!, w.id);
	const isStack = w.type === "stack";
	useEffect(() => {
		editedChild.value = stack ? w.id : null;
		return () => void (editedChild.value = null);
	}, [w.id, stack?.id]);
	const keys = isKeys(page),
		desk = isDesktop(page);
	const styled = keys && !["button", "slider", "dial"].includes(w.type) && levelOf(w.type) !== "static";
	const all: Field[] = [
		...fieldsOf(w, keys),
		...(styled
			? [
					{
						key: "look",
						label: t("streamdeck.look"),
						kind: "select",
						help: t("streamdeck.look_help"),
						choices: [
							["", t("streamdeck.look_clear")],
							["styled", t("streamdeck.look_styled")],
						],
					} as Field,
				]
			: []),
	];
	const fields = isStack ? (meta?.fields ?? []) : all;
	const owner = plugins.value.find((p) => p.id === extensionOf(w));
	const shared = relayedOf(owner);
	const offered = shared?.machines ?? [];
	const machines =
		keys || isStack ? [] : shared ? always(machineOptions(offered)) : [...(page.machine || w.machine === "profile" ? [screenAim()] : []), ...always(machineOptions())];
	const pageAim = !page.machine ? t("editor.machine_screen_short") : machines.some((m) => m.value === page.machine) ? machineName(page.machine) : undefined;
	// A relayed extension runs only on a PC that shares it (machineFor): the choice to follow the page says where that lands.
	const follow: Option =
		!shared || pageAim
			? { value: "", label: t("editor.machine_like_page", { name: pageAim ?? t("editor.machine_screen_short") }) }
			: page.machine?.startsWith("pc:")
				? {
						value: "",
						label: t("editor.machine_like_page", { name: machineName(page.machine) }),
						hint: t("editor.machine_lacks", { name: machineName(page.machine), ext: shared.name }),
					}
				: offered.length === 1
					? { value: "", label: t("editor.machine_auto", { name: machineName(offered[0]) }) }
					: { value: "", label: t("editor.machine_choose"), hint: t("editor.machine_several", { list: machineList(offered) }) };
	const aim = (v: string) => {
		const others = aimTile(w.id, v || undefined);
		if (others) say(t(others === 1 ? "editor.machine_aligned_one" : "editor.machine_aligned", { n: others, name: shared!.name }));
	};
	// The PC's extension settings mean nothing for a tile of the server's pages, so they stay in the server's Extensions dialog.
	const own = owner && !editingServer ? owner : undefined;
	const gaps = own?.enabled ? missingFields(own, w.type) : [];
	const needs = own?.widgets.find((x) => x.type === w.type)?.needs;
	const needed = own?.enabled ? (own.settings ?? []).filter((f) => gaps.includes(f) || (needs ? needs.includes(f.key) : f.required)) : [];
	const extKeys = (own?.settings ?? []).filter((f) => f.quick || needed.includes(f) || (needed.length > 0 && f.setup)).map((f) => f.key);
	const urgent = useRef(false);
	if (gaps.length) urgent.current = true;
	const extSection = own && extKeys.length > 0 && (
		<Section title={t("editor.name_settings", { name: own.name })} closed={!urgent.current && !own.settings!.some((f) => f.quick)}>
			{gaps.length > 0 && (
				<p class={own.setup_help ? "hint" : "hint warn"} role="status">
					{own.setup_help || t("editor.ext_settings_needed")}
				</p>
			)}
			<QuickSettings p={own} only={extKeys} />
			<span class="hint">{t("editor.these_settings_apply_to_the_whole")}</span>
		</Section>
	);
	const media = meta?.lyrics && !editingServer ? plugins.value.find((p) => p.id === "media" && p.enabled) : undefined;
	const timing = media && (
		<Section title={t("editor.lyrics_timing")}>
			<QuickSettings p={media} only={["lead"]} />
			<span class="hint">{t("editor.lyrics_timing_shared")}</span>
		</Section>
	);
	const needsSetup = owner && (!owner.enabled || (!extKeys.length && missingFields(owner, w.type).length > 0));
	const cpuSetup = cpuTemperatureSetup(w, platformOf(w.machine || page.machine));
	const actionId = w.actions?.[0]?.do;
	const groups: [string, Field[]][] = [
		[t("editor.content"), fields.filter((f) => !APPEARANCE.has(f.key) && !BEHAVIOUR.has(f.key))],
		[t("editor.behavior"), fields.filter((f) => BEHAVIOUR.has(f.key) && !(w.type === "button" && (BUTTON_LOGIC.has(f.key) || f.key === "holdTime")))],
		[t("editor.appearance"), fields.filter((f) => APPEARANCE.has(f.key) && !(w.type === "button" && LIT.has(f.key)))],
	];
	const lit = w.type === "button" && (actionMeta.value.get(actionId)?.active || w.iconOn || w.bgOn || w.textColorOn || w.iconColorOn);
	const what =
		w.type === "button" ? (actionLabels.value.get(actionId) ?? actionMeta.value.get(actionId)?.label ?? t("editor.button")) : (meta?.label ?? t("hub.extension_turned_off"));
	const tryBox = (patch: Partial<Widget>) => {
		const box = { x: w.x, y: w.y, w: w.w, h: w.h, ...patch };
		if (fits(page, box, w.id)) placeWidget(w.id, patch);
		else say(t("editor.not_enough_room_there"));
	};
	return (
		<>
			<header class="insp-head">
				{stack && (
					<button type="button" class="mini" title={t("editor.stack_back")} aria-label={t("editor.stack_back")} onClick={() => (selected.value = stack.id)}>
						<Icon name="chevron-left" size={16} />
					</button>
				)}
				<span class="lib-icon">
					<Icon name={w.icon || meta?.icon || "alert"} size={20} />
				</span>
				<span class="lib-text">
					<span>{nameOf(w)}</span>
					{what !== nameOf(w) && <span class="lib-hint">{what}</span>}
				</span>
				{!stack && !keys && !isStack && !isDial(w) && (
					<button type="button" class="mini" title={t("editor.stack_make_hint")} aria-label={t("editor.stack_make")} onClick={() => makeStack(w.id)}>
						<Icon name="layers" size={16} />
					</button>
				)}
				{!stack && (
					<button type="button" class="mini" title={t("editor.duplicate_ctrl_d")} aria-label={t("editor.duplicate")} onClick={() => duplicateWidget(w.id)}>
						<Icon name="copy" size={16} />
					</button>
				)}
				<button type="button" class="mini danger" title={t("editor.delete_del")} aria-label={t("editor.delete")} onClick={() => removeWidget(w.id)}>
					<Icon name="trash" size={16} />
				</button>
			</header>
			{keys && levelOf(w.type) !== "full" && (
				<p class="hint sd-note">
					<Icon name="info" size={16} />
					<span>{noteOf(w.type)}</span>
				</p>
			)}
			{w.y >= dialTop(page) && (
				<p class="hint sd-note">
					<Icon name="info" size={16} />
					<span>{t("streamdeck.note_dial")}</span>
				</p>
			)}
			<SharedNotice w={w} onChange={(patch) => patchWidget(w.id, patch)} />
			<NeedsNotice w={w} machine={page.machine} onChange={(patch) => patchWidget(w.id, patch)} />
			{meta?.note && (
				<p class="hint sd-note">
					<Icon name="info" size={16} />
					<span>{meta.note}</span>
				</p>
			)}
			{cpuSetup && (
				<div class="sd-note insp-cpu-source">
					<Icon name="info" size={16} />
					<div>
						<strong>{t("hub.cpu_temperature_source")}</strong>
						<p>{cpuSetup.hint}</p>
					</div>
				</div>
			)}
			{needsSetup && owner && (
				<Section title={t("editor.widget_setup_required")}>
					<button type="button" class="btn" onClick={() => setSetup(true)}>
						{t("setup.configure_apps")}
					</button>
					{setup && <WidgetSetup key={owner.id} plugin={owner} type={w.type} close={() => setSetup(false)} done={() => {}} />}
				</Section>
			)}
			{urgent.current && extSection}
			{isStack && <StackChildren page={page} stack={w} />}
			{groups.map(([title, list], i) =>
				w.type === "button" && i === 1 ? (
					<>
						<Section key={title} title={title}>
							<Gestures
								w={w}
								onChange={(patch) => patchWidget(w.id, patch)}
								hold={<Fields fields={fields.filter((f) => f.key === "holdTime")} values={w} onChange={(patch) => patchWidget(w.id, patch)} />}
								confirms={fields}
							/>
							{list.length > 0 && <Fields fields={list} values={w} onChange={(patch) => patchWidget(w.id, patch)} />}
						</Section>
						<Section key="states" title={t("hub.states")} closed={!w.rules?.length && !w.iconOn && !w.bgOn && !w.textColorOn && !w.iconColorOn}>
							{lit && (
								<div class="state ed-lit">
									<span class="state-name">{t("editor.state_lit")}</span>
									<span class="hint">{t("editor.state_lit_hint", { action: what })}</span>
									<Fields
										fields={fields
											.filter((f) => LIT.has(f.key))
											.map((f) => ({
												...f,
												label: {
													iconOn: t("editor.icon"),
													bgOn: BACKGROUND.label,
													textColorOn: t("editor.text_color"),
													iconColorOn: t("editor.icon_color"),
												}[f.key]!,
											}))}
										values={w}
										onChange={(patch) => patchWidget(w.id, patch)}
									/>
								</div>
							)}
							<States w={w} onChange={(patch) => patchWidget(w.id, patch)} />
						</Section>
					</>
				) : (
					<Fragment key={title}>
						{i === 1 && timing}
						{visibleFields(list, w).length > 0 && (
							<Section title={title}>
								<Fields fields={list} values={w} onChange={(patch) => patchWidget(w.id, patch)} />
								{i === 2 && OWN_STYLE.some((k) => w[k] !== undefined && w[k] !== "") && (
									<button
										type="button"
										class="btn small tile-style-reset"
										onClick={() => patchWidget(w.id, Object.fromEntries(OWN_STYLE.map((k) => [k, undefined])))}>
										<Icon name="palette" size={14} />
										{t("editor.style_reset")}
									</button>
								)}
							</Section>
						)}
					</Fragment>
				)
			)}
			{!urgent.current && extSection}
			{machines.length > 0 && (
				<Section title={t("editor.machine")} closed={!w.machine && !shared}>
					<Select label={t("editor.machine")} value={w.machine ?? ""} options={[follow, ...machines]} onChange={aim} />
					<span class="hint">{shared ? t("editor.machine_shared_hint", { name: shared.name, list: machineList(offered) }) : t("editor.machine_tile_hint")}</span>
					{(w.machine === "profile" || (!w.machine && !page.machine)) && !shared && <span class="hint">{autoLine()}</span>}
				</Section>
			)}
			{desk && !stack && (
				<Section title={t("desktop.place")}>
					<label class="row">
						<Switch label={t("desktop.front")} checked={!!w.front} onChange={(on) => patchWidget(w.id, { front: on || undefined })} />
						<span>{t("desktop.front")}</span>
					</label>
					<span class="hint">{t("desktop.front_help")}</span>
					{w.front && (
						<>
							<div class="field">
								<span class="label">{t("desktop.clicks")}</span>
								<Select
									label={t("desktop.clicks")}
									value={w.through ? "never" : w.clickWhen ? "when" : "always"}
									options={["always", "when", "never"].map((value) => ({ value, label: t(`desktop.clicks_${value}`) }))}
									onChange={(clicks) =>
										patchWidget(w.id, {
											through: clicks === "never" || undefined,
											clickWhen:
												clicks === "when" ? { path: monitorOf(page) ? `windows_desktops.${monitorOf(page)!.key}.visible` : "", op: "true" } : undefined,
										})
									}
								/>
								<span class="hint">{t("desktop.clicks_help")}</span>
							</div>
							{w.clickWhen && !w.through && <Fields fields={[CLICK_WHEN]} values={w} onChange={(patch) => patchWidget(w.id, patch)} />}
						</>
					)}
					{desktopOptions.value?.moved?.[w.id] && (
						<>
							<p class="hint warn" role="status">
								{t("desktop.moved")}
							</p>
							<button
								type="button"
								class="btn small"
								onClick={() =>
									void api("POST", "/api/admin/run", { actions: [{ do: "flow.desktop_widget", widget: w.id, op: "back" }] }).catch((e) => say(e.message))
								}>
								<Icon name="undo" size={14} />
								{t("desktop.moved_back")}
							</button>
						</>
					)}
				</Section>
			)}
			<Section title={t("editor.conditional_display")} closed={!(w.showWhen?.path || w.showWhen?.conds?.length || w.giveTo)}>
				<Fields fields={stack || page.target ? [SHOW_WHEN] : [SHOW_WHEN, translateField(GIVE_TO)]} values={w} onChange={(patch) => patchWidget(w.id, patch)} />
				<span class="hint">{t(stack ? "editor.stack_child_condition" : "logic.when_its_hidden_on_the_hub")}</span>
			</Section>
			{!keys && !isStack && (
				<Section title={t("editor.conditional_appearance")} closed={!w.looks?.length}>
					<Looks w={w} onChange={(patch) => patchWidget(w.id, patch)} />
				</Section>
			)}
			{blockOf(page, w).length > 1 && <BlockPanel page={page} w={w} />}
			{!stack && (
				<Section title={t("editor.size_and_position")} closed>
					<span class="chips">
						{SIZES.filter(([sw, sh]) => !keys || (sw % 2 === 0 && sh % 2 === 0)).map(([sw, sh]) => {
							const [bw, bh] = desk ? [inPixels(sw), inPixels(sh)] : [sw, sh];
							const box = desk ? inside({ x: w.x, y: w.y, w: bw, h: bh }, page.monitor!.w, page.monitor!.h) : { w: bw, h: bh };
							return (
								<button type="button" key={`${sw}-${sh}`} class={`chip${w.w === bw && w.h === bh ? " on" : ""}`} onClick={() => tryBox(box)}>
									{units(sw)} × {units(sh)}
								</button>
							);
						})}
					</span>
					{desk ? (
						<PixelBox page={page} w={w} />
					) : (
						<div class="steppers">
							<Stepper label={t("editor.width")} value={w.w} min={stepOf(page)} max={page.cols * 2 - w.x} step={stepOf(page)} onChange={(v) => tryBox({ w: v })} />
							<Stepper label={t("editor.height")} value={w.h} min={stepOf(page)} max={page.rows * 2 - w.y} step={stepOf(page)} onChange={(v) => tryBox({ h: v })} />
							<Stepper label={t("editor.column")} value={w.x} min={0} max={page.cols * 2 - w.w} step={stepOf(page)} onChange={(v) => tryBox({ x: v })} />
							<Stepper label={t("editor.row")} value={w.y} min={0} max={page.rows * 2 - w.h} step={stepOf(page)} onChange={(v) => tryBox({ y: v })} />
						</div>
					)}
					<span class="hint">{t(desk ? "desktop.size_help" : "editor.the_unit_is_one_button_0")}</span>
				</Section>
			)}
		</>
	);
}

export function PagePanel({ page }: { page: Page }) {
	const index = pageIndex.value;
	const count = deck.value!.pages.filter((p) => p.target === page.target).length;
	const [confirm, setConfirm] = useState(false);
	useEffect(() => setConfirm(false), [page.id]);
	const set = (patch: Partial<Page>) => mutate((d) => Object.assign(d.pages[index], patch));
	// Tiles of a relayed extension that followed the page keep the machine they had when the new one doesn't share it.
	const aimPage = (machine?: string) =>
		mutate((d) => {
			const p = d.pages[index];
			for (const w of tilesOf(p)) {
				const pid = extensionOf(w);
				if (w.machine || !relayedMachines(pid)) continue;
				const was = machineFor(pid, w, p);
				if (was && was !== machineFor(pid, w, { machine })) w.machine = was;
			}
			p.machine = machine;
		});
	const machines = page.target ? [] : always(machineOptions());
	const pinned = page.machine && page.machine !== "profile" ? page.machine : "";
	const resize = (patch: { cols?: number; rows?: number }) => {
		const next = { cols: page.cols, rows: page.rows, ...patch };
		if (page.widgets.some((w) => w.x + w.w > next.cols * 2 || w.y + w.h > next.rows * 2)) return say(t("editor.some_items_wouldnt_fit_move_them"));
		arrangePage((p) => Object.assign(p, next));
	};
	const scrolls = !!page.view;
	// Turned on, the page shows as it was, with room to add under it. Turned off, the empty rows under the last item go.
	const letScroll = (on: boolean) => {
		const used = Math.max(2, page.view ?? 0, ...page.widgets.map((w) => Math.ceil((w.y + w.h) / 2)));
		arrangePage((p) => Object.assign(p, on ? { view: page.rows, rows: page.rows + Math.ceil(page.rows / 2) } : { view: undefined, rows: Math.min(used, page.rows) }));
	};
	return (
		<>
			<header class="insp-head">
				<span class="lib-icon">
					<Icon name={page.icon} size={20} />
				</span>
				<span class="lib-text">
					<span>{page.name}</span>
					<span class="lib-hint">
						{page.widgets.length > 1 ? t("editor.page_n_items", { n: page.widgets.length }) : t("editor.page_n_item", { n: page.widgets.length })}
					</span>
				</span>
			</header>
			<Section title={t("editor.page")}>
				<Fields
					fields={[
						{ key: "name", label: t("editor.name"), kind: "text" },
						...(page.target ? [] : [{ key: "icon", label: t("editor.icon_in_the_side_rail"), kind: "icon" }]),
					]}
					values={page}
					onChange={set}
				/>
				<div class="row wrap">
					<button type="button" class="btn danger" disabled={!page.target && count < 2} onClick={() => (confirm ? removePage(index) : setConfirm(true))}>
						<Icon name="trash" size={14} />
						{confirm ? t("editor.confirm") : t("editor.delete_page")}
					</button>
				</div>
			</Section>
			{page.target ? (
				<DeckPanel />
			) : (
				<Section title={t("editor.grid")}>
					<div class="steppers">
						<Stepper label={t("editor.columns")} value={page.cols} min={2} max={12} text={String(page.cols)} onChange={(v) => resize({ cols: v })} />
						<Stepper label={t("editor.rows")} value={page.rows} min={2} max={scrolls ? 40 : 12} text={String(page.rows)} onChange={(v) => resize({ rows: v })} />
						{scrolls && (
							<Stepper
								label={t("editor.rows_at_once")}
								value={page.view!}
								min={2}
								max={12}
								text={String(page.view)}
								onChange={(v) => arrangePage((p) => void (p.view = v))}
							/>
						)}
					</div>
					<span class="hint">{t("editor.how_many_buttons_fit_across_and")}</span>
					<label class="row">
						<Switch label={t("editor.page_scrolls")} checked={scrolls} onChange={letScroll} />
						<span>{t("editor.page_scrolls")}</span>
					</label>
					<span class="hint">{t(scrolls ? "editor.page_scrolls_on" : "editor.page_scrolls_off")}</span>
				</Section>
			)}
			{machines.length > 0 && (
				<Section title={t("editor.machine")} closed={!pinned}>
					<Select label={t("editor.machine")} value={pinned} options={[{ ...screenAim(), value: "" }, ...machines]} onChange={(v) => aimPage(v || undefined)} />
					{!pinned && <span class="hint">{autoLine()}</span>}
					<span class="hint">{t("editor.machine_page_help")}</span>
				</Section>
			)}
			<p class="empty">{t("editor.click_an_item_in_the_preview")}</p>
		</>
	);
}
