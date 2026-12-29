import { joined } from "../../core/layout/desktop";
import { useEffect, useId, useRef, useState } from "preact/hooks";
import { AiCard, AiGuide } from "../assistant/AiGuide";
import { clockTime, locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { asLook, type Nav } from "../../core/theme";
import { appName, STATE_HOLD, type Profile, type Trigger } from "../../core/profiles";
import { actionMeta, api, deck, deckRev, editingServer, hosting, pageIndex, plugins, say, state, type Action, type Deck, type Page, type Widget } from "../../core/store";
import { Fields } from "../fields/Fields";
import { IconField } from "../fields/IconField";
import { DayChips, TimeSelect } from "../fields/time";
import { addFromCatalogue, Catalogue, CatalogueGhost, CatalogueState, PagePreview, useAdding, useCatalogue } from "./Catalogue";
import { autoLine, machineOptions } from "../machines";
import { dialog, mutate, tilesOf, uid } from "../model";
import { hasNav, NavField, NO_NAV, putNav } from "../themes/NavField";
import { studioJump } from "../CommandPalette";
import { walk } from "../automations/packAutomations";
import { triggerIcon, type Automation } from "../automations/Triggers";
import { Menu, Modal, PointMenu, Select, Switch } from "../ui";
import { allWidgets } from "../../widgets/definitions";
import { CondList, condsText } from "../logic/Conditions";

type Preview = {
	name: string;
	pages: { name: string; widgets: number }[];
	sequences: string[];
	automations: { name: string; sensitive: boolean }[];
	requires: string[];
	missing: string[];
	review: { page: string; item: string; action: string }[];
	legacy: boolean;
};

const list = (): Profile[] => deck.value?.profiles ?? [];
const save = (next: Profile[]) => mutate((d) => (d.profiles = next));

async function download(profile?: string) {
	const query = [profile && `profile=${profile}`, editingServer && "deck=server"].filter(Boolean).join("&");
	const data = await api("GET", `/api/admin/export${query && `?${query}`}`);
	const text = JSON.stringify(data, null, 1);
	const name = `dashhub-${
		String(data.profile.name)
			.toLowerCase()
			.replace(/[^\p{L}\p{N}]+/gu, "-")
			.replace(/^-|-$/g, "") || "profile"
	}.json`;
	const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([text], { type: "application/json" })), download: name });
	link.click();
	setTimeout(() => URL.revokeObjectURL(link.href), 1000);
	say(t("profiles.exported_name", { name }));
}

function pending(d: Deck, p: Profile) {
	const widgets = d.pages.filter((x) => p.pages.includes(x.id)).flatMap(tilesOf);
	const actions = widgets.flatMap((w) => [...walk(w.actions), ...walk(w.holdActions), ...walk(w.doubleActions), ...walk(w.leftActions), ...walk(w.rightActions)]);
	const autos = ((d.automations ?? []) as Automation[]).filter((a) => p.automations?.includes(a.id));
	actions.push(...autos.flatMap((a) => [...walk(a.actions)]));
	const called = new Set<string>();
	for (const s of d.sequences ?? []) {
		if (!p.sequences?.includes(s.id)) continue;
		called.add(s.id);
		actions.push(...walk(s.actions));
	}
	for (let i = 0; i < actions.length; i++) {
		const a = actions[i];
		const seq = a.do === "flow.call" && !called.has(a.sequence) && d.sequences?.find((s) => s.id === a.sequence);
		if (seq) {
			called.add(seq.id);
			actions.push(...walk(seq.actions));
		}
	}
	const read = JSON.stringify([widgets, autos, actions]);
	const apis = (d.apis ?? []).filter((x) => x.review && (read.includes(`api.${x.name}`) || actions.some((a) => a.do?.startsWith("api.") && a.source === x.name)));
	return { widgets: widgets.filter((w) => w.review), actions: actions.filter((a) => a.review), apis, autos: autos.filter((a) => a.review) };
}

const readable = (id: string) => {
	const text = (id.split(".").pop() ?? id).replace(/[_-]+/g, " ").trim();
	return text.charAt(0).toUpperCase() + text.slice(1);
};

function Review({ p }: { p: Profile }) {
	const { widgets, actions, apis, autos } = pending(deck.value!, p);
	const label = (w: Widget) => w.label || allWidgets().find((m) => m.type === w.type)?.label || w.type;
	const names = [...new Set([...widgets.map(label), ...actions.map((a) => actionMeta.value.get(a.do)?.label ?? readable(a.do)), ...apis.map((x) => `api.${x.name}`), ...autos.filter((a) => a.onApproval).map((a) => a.name)])];
	const approve = () =>
		mutate((d) => {
			const own = d.profiles?.find((x) => x.id === p.id);
			if (!own) return;
			const left = pending(d, own);
			for (const w of left.widgets) delete w.review;
			for (const a of left.actions.filter((a) => !a.todo)) {
				delete a.off;
				delete a.review;
			}
			for (const x of left.apis.filter((x) => !x.todo)) {
				x.enabled = true;
				delete x.review;
			}
			// An automation is checked once nothing in it, or in a sequence it calls, still waits.
			const waits = (list?: Action[], seen = new Set<string>()): boolean =>
				[...walk(list)].some((a) => {
					if (a.review) return true;
					if (a.do !== "flow.call" || seen.has(a.sequence)) return false;
					seen.add(a.sequence);
					return waits(d.sequences?.find((s) => s.id === a.sequence)?.actions, seen);
				});
			for (const a of left.autos.filter((a) => !waits(a.actions))) {
				if (a.onApproval) a.enabled = true;
				delete a.review;
				delete a.onApproval;
			}
			const rest = pending(d, own);
			if (!rest.widgets.length && !rest.actions.length && !rest.apis.length && !rest.autos.some((a) => a.onApproval)) delete own.review;
		});
	if (!names.length) return null;
	return (
		<section class="prof-card prof-review" role="region" aria-label={t("profiles.to_approve")}>
			<div class="prof-card-head">
				<h3>
					<Icon name="shield" size={16} />
					{t("profiles.to_approve")}
				</h3>
				<span class="hint">{t("profiles.to_approve_hint")}</span>
			</div>
			<span class="chips">
				{names.map((n) => (
					<span key={n} class="chip">
						{n}
					</span>
				))}
			</span>
			<div class="row">
				<button type="button" class="btn primary small" onClick={approve}>
					<Icon name="check" size={14} />
					{t("profiles.turn_them_on")}
				</button>
			</div>
		</section>
	);
}

const pluginName = (id: string) => plugins.value.find((p) => p.id === id)?.name ?? id;

type Mode = Trigger | "any";
/** What the seven triggers come down to for whoever reads them: an app, whatever the moment, is a single choice. */
type When = "manual" | "app" | "hours" | "state";
const WHENS: [When, string][] = [
	["manual", "user"],
	["app", "window"],
	["hours", "clock"],
	["state", "pulse"],
];
const MOMENTS: [Mode, string][] = [
	["foreground", "window"],
	["launch", "rocket"],
	["fullscreen", "monitor"],
	["any", "gamepad"],
];
const whenOf = (mode: Mode): When => (mode === "manual" || mode === "hours" || mode === "state" ? mode : "app");
const hoursLine = (p: Profile) => {
	const days = p.days?.length && p.days.length < 7 ? ` · ${p.days.map((d) => new Date(2026, 0, 4 + d).toLocaleDateString(locale(), { weekday: "short" })).join(", ")}` : "";
	return t("profiles.from_to", { from: clockTime(p.from ?? "06:00"), to: clockTime(p.to ?? "09:00") }) + days;
};

function Hours({ p, onChange }: { p: Profile; onChange: (p: Profile) => void }) {
	const clock = state.value.clock as { zone?: string } | undefined;
	const id = useId();
	return (
		<div class="prof-sub prof-hours">
			<div class="row wrap">
				<div class="field">
					<label class="label" for={`${id}-from`}>
						{t("profiles.start_time")}
					</label>
					<TimeSelect id={`${id}-from`} value={p.from ?? "06:00"} onChange={(from) => onChange({ ...p, from })} />
				</div>
				<div class="field">
					<label class="label" for={`${id}-to`}>
						{t("profiles.end_time")}
					</label>
					<TimeSelect id={`${id}-to`} value={p.to ?? "09:00"} onChange={(to) => onChange({ ...p, to })} />
				</div>
			</div>
			<div class="field">
				<span class="label">{t("logic.days")}</span>
				<DayChips days={p.days} onChange={(days) => onChange({ ...p, days })} />
			</div>
			<span class="hint">{t(hosting.value === "server" || editingServer ? "profiles.hours_hint_server" : "profiles.hours_hint", { zone: clock?.zone ?? "" })}</span>
		</div>
	);
}
const modeOf = (p: Profile): Mode => (p.trigger !== "manual" && p.anyFullscreen ? "any" : (p.trigger ?? "foreground"));

function AppList({ apps, onChange }: { apps: string[]; onChange: (apps: string[]) => void }) {
	return (
		<>
			{apps.length > 0 && (
				<span class="chips">
					{apps.map((app) => (
						<span key={app} class="chip on">
							{app}
							<button type="button" class="chip-x" aria-label={t("profiles.remove_app", { app })} onClick={() => onChange(apps.filter((x) => x !== app))}>
								<Icon name="x" size={12} />
							</button>
						</span>
					))}
				</span>
			)}
			<Fields
				fields={[{ key: "add", label: t("profiles.add_an_app"), kind: "process" }]}
				values={{ add: "" }}
				onChange={({ add }) => add && !apps.some((app) => appName(app) === appName(add)) && onChange([...apps, add])}
			/>
		</>
	);
}

function appsLine(apps: string[]) {
	const names = [...new Set(apps.map(appName))];
	return names.slice(0, 2).join(", ") + (names.length > 2 ? ` +${names.length - 2}` : "");
}

/** What makes a profile open, in one line. */
export function opensWhen(p: Profile) {
	const mode = modeOf(p);
	if (mode === "hours") return hoursLine(p);
	if (mode === "manual") return t("profiles.when_manual");
	if (mode === "state") return condsText(p.when?.conds ?? [], p.when?.join) || t("profiles.when_state");
	return [t(`profiles.trigger_${mode}`), mode !== "any" && appsLine(p.apps ?? [])].filter(Boolean).join(" · ");
}

const pagesLine = (p: Profile) => t(p.pages.length === 1 ? "profiles.one_page" : "profiles.n_pages", { n: p.pages.length });

type DetailProps = { p: Profile; first: boolean; last: boolean; onMove: (by: number) => void; onChange: (p: Profile) => void; onRemove: () => void };

function PageShot({ page, first, onFirst, onToggle }: { page: Page; first?: boolean; onFirst?: () => void; onToggle: () => void }) {
	const { name } = page;
	const title = (
		<span class="prof-shot-name">
			<Icon name={page.icon} size={16} />
			<span>{name}</span>
		</span>
	);
	if (!onFirst)
		return (
			<button type="button" class="prof-shot off" aria-label={t("profiles.add_page", { name })} onClick={onToggle}>
				<PagePreview page={page} icons />
				{title}
				<span class="prof-shot-add">
					<Icon name="plus" size={16} />
				</span>
			</button>
		);
	return (
		<div class={`prof-shot${first ? " first" : ""}`}>
			<PagePreview page={page} icons />
			{title}
			<span class="prof-shot-tools">
				<button type="button" class="mini" aria-pressed={first} aria-label={`${t("profiles.opens_first")}: ${name}`} title={t("profiles.opens_first")} onClick={onFirst}>
					<Icon name="star" size={16} />
				</button>
				<button type="button" class="mini" aria-label={t("profiles.remove_page", { name })} title={t("profiles.remove_page", { name })} onClick={onToggle}>
					<Icon name="x" size={16} />
				</button>
			</span>
		</div>
	);
}

function Pages({ p, onChange }: { p: Profile; onChange: (p: Profile) => void }) {
	const pages = deck.value!.pages.filter((x) => !x.target);
	const own = pages.filter((x) => p.pages.includes(x.id));
	const others = pages.filter((x) => !own.includes(x));
	const opens = own.find((x) => x.id === p.defaultPage) ?? own[0];
	const toggle = (id: string) => onChange({ ...p, pages: pages.filter((x) => (x.id === id) !== p.pages.includes(x.id)).map((x) => x.id) });
	return (
		<section class="prof-card prof-pages">
			<div class="prof-card-head">
				<h3>{t("editor.pages")}</h3>
				<span class="hint">{t(!own.length ? "profiles.no_page_yet_screens_show_all" : own.length > 1 ? "profiles.pages_hint" : "profiles.screens_on_this_profile_show_one")}</span>
			</div>
			{own.length > 0 && (
				<div class="prof-shots">
					{own.map((page) => (
						<PageShot key={page.id} page={page} first={own.length > 1 && page === opens} onFirst={() => onChange({ ...p, defaultPage: page.id })} onToggle={() => toggle(page.id)} />
					))}
				</div>
			)}
			{others.length > 0 && (
				<details class="advanced prof-others" open={!own.length || undefined}>
					<summary>
						{t("profiles.add_pages")}
						<span class="count">{others.length}</span>
						<Icon name="chevron-down" size={14} />
					</summary>
					<div class="prof-shots">
						{others.map((page) => (
							<PageShot key={page.id} page={page} onToggle={() => toggle(page.id)} />
						))}
					</div>
				</details>
			)}
		</section>
	);
}

function When({ p, onChange }: { p: Profile; onChange: (p: Profile) => void }) {
	const mode = modeOf(p);
	const when = whenOf(mode);
	const machines = machineOptions();
	const pick = (value: Mode) =>
		onChange({
			...p,
			trigger: value === "any" ? "fullscreen" : value,
			anyFullscreen: value === "any",
			...(value === "hours" ? { from: p.from ?? "06:00", to: p.to ?? "09:00", days: p.days ?? [] } : {}),
			...(value === "state" && !p.when?.conds.length ? { when: { conds: [{ path: "", op: "true" }], join: "and" as const } } : {}),
		});
	return (
		<section class="prof-card prof-when">
			<div class="prof-card-head">
				<h3>{t("profiles.when_title")}</h3>
			</div>
			<div class="prof-triggers" role="radiogroup" aria-label={t("profiles.when_title")}>
				{WHENS.map(([value, icon]) => (
					<button
						type="button"
						key={value}
						role="radio"
						aria-checked={when === value}
						class={`prof-trigger choice${when === value ? " on" : ""}`}
						onClick={() => when !== value && pick(value === "app" ? "foreground" : value)}>
						<Icon name={icon} size={20} />
						<span>
							<strong>{t(`profiles.when_${value}`)}</strong>
							<span class="hint">{t(`profiles.when_${value}_hint`)}</span>
						</span>
					</button>
				))}
			</div>
			{when === "hours" && <Hours p={p} onChange={onChange} />}
			{when === "state" && (
				<div class="prof-sub">
					<h4>{t("profiles.state_that_switches_to_it")}</h4>
					<CondList flat conds={p.when?.conds ?? []} join={p.when?.join} onChange={(conds, join) => onChange({ ...p, when: { conds, join } })} />
					<span class="hint">{t("profiles.state_hint")}</span>
					<div class="field inline">
						<span class="label">{t("profiles.state_hold")}</span>
						<Select
							label={t("profiles.state_hold")}
							custom
							value={String(p.hold ?? STATE_HOLD)}
							options={[0, 2, 5, 10, 30, 60].map((n) => ({ value: String(n), label: t("hosting.seconds", { n }) }))}
							onChange={(v) => onChange({ ...p, hold: Math.min(3600, Math.max(0, Math.round(Number(v)) || 0)) })}
						/>
					</div>
					<span class="hint">{t("profiles.state_hold_hint")}</span>
				</div>
			)}
			{when === "app" && (
				<>
					<div class="prof-sub">
						<h4>{t(mode === "any" ? "profiles.apps_left_out" : "profiles.apps_that_switch_to_it")}</h4>
						{mode === "any" ? (
							<AppList apps={p.exclude ?? []} onChange={(exclude) => onChange({ ...p, exclude })} />
						) : (
							<AppList apps={p.apps} onChange={(apps) => onChange({ ...p, apps })} />
						)}
						<span class="hint">{t(mode === "any" ? "profiles.apps_left_out_hint" : "profiles.apps_hint")}</span>
					</div>
					<div class="prof-sub">
						<h4>{t("profiles.moment")}</h4>
						<Select
							label={t("profiles.moment")}
							value={mode}
							options={MOMENTS.map(([value, icon]) => ({ value, icon, label: t(`profiles.trigger_${value}`) }))}
							onChange={(v) => pick(v as Mode)}
						/>
						<span class="hint">{t(`profiles.trigger_${mode}_hint`)}</span>
					</div>
					<details class="advanced prof-extra" open={!!p.machine || !!p.only?.conds.length || undefined}>
						<summary>
							{t("profiles.more_options")}
							<Icon name="chevron-down" size={14} />
						</summary>
						{machines.length > 0 && (
							<div class="prof-sub">
								<h4>{t("profiles.machine")}</h4>
								<Select
									label={t("profiles.machine")}
									value={p.machine ?? ""}
									options={[
										{ value: "", label: t("editor.machine_each_screen"), icon: "monitor", hint: t("editor.machine_each_screen_hint") },
										{ value: "any", label: t("profiles.machine_any"), icon: "computer" },
										...machines,
									]}
									onChange={(v) => onChange({ ...p, machine: v || undefined })}
								/>
								<span class="hint">{t(p.machine === "any" ? "profiles.machine_any_hint" : "profiles.machine_hint")}</span>
								{!p.machine && <span class="hint">{autoLine()}</span>}
							</div>
						)}
						<div class="prof-sub">
							<h4>{t("profiles.only_if")}</h4>
							<span class="hint">{t("profiles.only_if_hint")}</span>
							{p.only?.conds.length ? (
								<CondList
									flat
									conds={p.only.conds}
									join={p.only.join}
									onChange={(conds, join) => onChange({ ...p, only: conds.length ? { conds, join } : undefined })}
								/>
							) : (
								<button type="button" class="btn dashed small prof-add" onClick={() => onChange({ ...p, only: { conds: [{ path: "", op: "true" }], join: "and" } })}>
									<Icon name="plus" size={14} />
									{t("editor.condition")}
								</button>
							)}
						</div>
					</details>
				</>
			)}
		</section>
	);
}

const withNav = (p: Profile, patch: Nav) => {
	const next = { ...p };
	putNav(next, patch);
	return next;
};

type RowMenuProps = DetailProps & { at: { x: number; y: number }; onClose: () => void };

/** The right click on a profile of the list. Deleting asks for a second click. */
function RowMenu({ at, p, first, last, onMove, onChange, onRemove, onClose }: RowMenuProps) {
	const [sure, setSure] = useState(false);
	return (
		<PointMenu at={at} label={p.name || t("logic.untitled")} onClose={onClose}>
			{(close) => {
				const item = (icon: string, label: string, run: () => void) => (
					<button
						type="button"
						role="menuitem"
						class="select-opt"
						onClick={() => {
							close();
							run();
						}}>
						<Icon name={icon} size={16} />
						<span class="select-text">{label}</span>
					</button>
				);
				return (
					<>
						{!first && item("chevron-up", t("profiles.move_up"), () => onMove(-1))}
						{!last && item("chevron-down", t("profiles.move_down"), () => onMove(1))}
						{hasNav(p) && item("refresh", t("profiles.nav_sync"), () => onChange(withNav(p, NO_NAV)))}
						{item("download", t("profiles.export"), () => void download(p.id).catch((e) => say(e.message)))}
						<hr />
						<button
							type="button"
							role="menuitem"
							class={`select-opt${sure ? " danger" : ""}`}
							onClick={() => {
								if (!sure) return setSure(true);
								close();
								onRemove();
							}}>
							<Icon name="trash" size={16} />
							<span class="select-text">
								{t(sure ? "settings.theme_remove_sure" : "profiles.delete_profile")}
							</span>
						</button>
						{sure && <p class="hint tile-menu-note">{t("profiles.its_pages_stay_in_the_deck")}</p>}
					</>
				);
			}}
		</PointMenu>
	);
}

type Open = (tab: "automations" | "sequences", id: string) => void;

const openInStudio: Open = (tab, id) => {
	studioJump.value = { tab, id };
	dialog.value = "automations";
};

/** What travels with the profile. Each one still runs on its own trigger. */
function Attached({ p, onChange, onOpen }: { p: Profile; onChange: (p: Profile) => void; onOpen: Open }) {
	const kinds = [
		{ key: "automations" as const, all: (deck.value!.automations ?? []) as Automation[], icon: (x: Automation) => triggerIcon(x.trigger) },
		{ key: "sequences" as const, all: deck.value!.sequences ?? [], icon: () => "play" },
	];
	const rows = kinds.flatMap(({ key, all, icon }) => all.filter((x) => p[key]?.includes(x.id)).map((x) => ({ key, id: x.id, name: x.name || t("logic.untitled"), icon: icon(x as Automation) })));
	const others = kinds.flatMap(({ key, all, icon }) =>
		all.filter((x) => !p[key]?.includes(x.id)).map((x) => ({ value: `${key}:${x.id}`, label: x.name || t("logic.untitled"), icon: icon(x as Automation) }))
	);
	const automation = (id: string) => (deck.value!.automations as Automation[]).find((a) => a.id === id)!;
	const turn = (id: string, enabled: boolean) =>
		mutate((d) => {
			const a = (d.automations as Automation[]).find((x) => x.id === id);
			if (a) Object.assign(a, { enabled }, enabled && { review: undefined, onApproval: undefined });
		});
	return (
		<section class="prof-card">
			<div class="prof-card-head">
				<h3>{t("profiles.automations_and_sequences")}</h3>
				<span class="hint">{t("profiles.automations_hint")}</span>
			</div>
			{rows.length > 0 && (
				<ul class="prof-items">
					{rows.map((r) => (
						<li key={r.id}>
							<Icon name={r.icon} size={16} />
							<span>{r.name}</span>
							{r.key === "automations" && <Switch checked={automation(r.id).enabled} label={r.name} onChange={(on) => turn(r.id, on)} />}
							<button type="button" class="mini" aria-label={`${t("editor.open")}: ${r.name}`} title={t("editor.open")} onClick={() => onOpen(r.key, r.id)}>
								<Icon name="chevron-right" size={16} />
							</button>
							<button
								type="button"
								class="mini"
								aria-label={t("profiles.remove_page", { name: r.name })}
								title={t("profiles.remove_page", { name: r.name })}
								onClick={() => onChange({ ...p, [r.key]: p[r.key]!.filter((id) => id !== r.id) })}>
								<Icon name="x" size={16} />
							</button>
						</li>
					))}
				</ul>
			)}
			{others.length > 0 && (
				<Select
					adder
					label={t("profiles.add_automation")}
					placeholder={t("profiles.add_automation")}
					value=""
					options={others}
					onChange={(v) => {
						const [key, id] = v.split(":") as ["automations" | "sequences", string];
						onChange({ ...p, [key]: [...(p[key] ?? []), id] });
					}}
				/>
			)}
		</section>
	);
}

function Detail({ p, first, last, onMove, onChange, onRemove, onOpen }: DetailProps & { onOpen: Open }) {
	const [confirm, setConfirm] = useState(false);
	const theme = deck.value!.theme;
	const look = asLook(theme.look);
	return (
		<div class="ext-detail prof-detail">
			<header class="prof-head">
				<IconField bare value={p.icon} set={(icon) => onChange({ ...p, icon: icon || "layers" })} />
				<input class="auto-name" value={p.name} aria-label={t("profiles.profile_name")} onInput={(e) => onChange({ ...p, name: e.currentTarget.value })} />
				<Menu
					label={t("profiles.more_options")}
					icon="more"
					class="ghost prof-menu"
					items={[
						...(first ? [] : [{ icon: "chevron-up", label: t("profiles.move_up"), run: () => onMove(-1) }]),
						...(last ? [] : [{ icon: "chevron-down", label: t("profiles.move_down"), run: () => onMove(1) }]),
						{ icon: "download", label: t("profiles.export"), run: () => void download(p.id).catch((e) => say(e.message)) },
						{ icon: "trash", label: t("profiles.delete_profile"), run: () => setConfirm(true) },
					]}
				/>
			</header>
			{confirm && (
				<div class="prof-confirm" role="alert">
					<span>
						<strong>{t("profiles.delete_profile")}</strong> {t("profiles.its_pages_stay_in_the_deck")}
					</span>
					<button type="button" class="btn small" onClick={() => setConfirm(false)}>
						{t("profiles.cancel")}
					</button>
					<button type="button" class="btn small danger" onClick={onRemove}>
						{t("editor.confirm")}
					</button>
				</div>
			)}
			<Review p={p} />
			<section class="prof-card prof-nav">
				<div class="prof-card-head prof-nav-head">
					<h3>{t("access.rail")}</h3>
					<span class="hint">{t(hasNav(p) ? "profiles.nav_own" : "profiles.nav_follows")}</span>
					{hasNav(p) && (
						<button type="button" class="btn small prof-sync" onClick={() => onChange(withNav(p, NO_NAV))}>
							<Icon name="refresh" size={14} />
							{t("profiles.nav_sync")}
						</button>
					)}
				</div>
				<NavField
					value={p}
					under={[theme, look]}
					look={look}
					onChange={(patch) => onChange(withNav(p, patch))}
				/>
			</section>
			<Pages p={p} onChange={onChange} />
			<When p={p} onChange={onChange} />
			<Attached p={p} onChange={onChange} onOpen={onOpen} />
		</div>
	);
}

function ImportPreview({ file, preview, onDone, onCancel }: { file: unknown; preview: Preview; onDone: (id: string) => void; onCancel: () => void }) {
	const [busy, setBusy] = useState(false);
	const [automate, setAutomate] = useState(true);
	const run = async () => {
		setBusy(true);
		try {
			const query = [editingServer && "deck=server", automate && "automations=1"].filter(Boolean).join("&");
			const out = await api<{ profile: string; deck: Deck; rev?: string | null }>("POST", `/api/admin/import${query && `?${query}`}`, file);
			deckRev.value = out.rev ?? null;
			deck.value = joined(out.deck);
			onDone(out.profile);
		} catch (e) {
			say((e as Error).message);
			setBusy(false);
		}
	};
	const widgets = preview.pages.reduce((n, p) => n + p.widgets, 0);
	return (
		<div class="ext-detail auto-detail">
			<h3 class="settings-title">{t("profiles.import_name", { name: preview.name })}</h3>
			<p class="auto-when">
				{t("profiles.n_pages_n_items", { pages: preview.pages.length, items: widgets })}
				{preview.legacy ? ` · ${t("profiles.older_deck_file")}` : ""}
			</p>
			<section>
				<h4>{t("editor.pages")}</h4>
				<span class="chips">
					{preview.pages.map((p, i) => (
						<span key={i} class="chip">
							{p.name || t("editor.page")} · {p.widgets}
						</span>
					))}
				</span>
			</section>
			{(preview.sequences.length > 0 || preview.automations.length > 0) && (
				<section>
					<h4>{t("profiles.automations_and_sequences")}</h4>
					<ul class="prof-items">
						{preview.automations.map((a, i) => (
							<li key={i}>
								<Icon name={a.sensitive ? "shield" : "bolt"} size={14} />
								<span>{a.name}</span>
							</li>
						))}
						{preview.sequences.map((name, i) => (
							<li key={`s${i}`}>
								<Icon name="play" size={14} />
								<span>{name}</span>
							</li>
						))}
					</ul>
					{preview.automations.length > 0 && (
						<div class="field inline">
							<span class="label">{t("profiles.turn_on_automations")}</span>
							<Switch checked={automate} label={t("profiles.turn_on_automations")} onChange={setAutomate} />
						</div>
					)}
					{automate && preview.automations.some((a) => a.sensitive) && <span class="hint warn">{t("profiles.sensitive_wait")}</span>}
				</section>
			)}
			{preview.missing.length > 0 && (
				<section>
					<h4>{t("profiles.missing_extensions")}</h4>
					<span class="chips">
						{preview.missing.map((id) => (
							<span key={id} class="chip">
								{pluginName(id)}
							</span>
						))}
					</span>
					<span class="hint warn">{t("profiles.missing_hint")}</span>
				</section>
			)}
			{preview.review.length > 0 && (
				<section>
					<h4>{t("profiles.switched_off_until_you_check")}</h4>
					<ul class="import-review">
						{preview.review.map((r, i) => (
							<li key={i}>
								<Icon name="alert" size={14} />
								<span>{[r.page, r.item].filter(Boolean).join(" · ")}</span>
								<code dir="ltr">{r.action}</code>
							</li>
						))}
					</ul>
					<span class="hint">{t("profiles.review_hint")}</span>
				</section>
			)}
			<div class="row end import-foot">
				<span class="hint">{t("profiles.nothing_runs_during_the_import")}</span>
				<button type="button" class="btn ghost" disabled={busy} onClick={onCancel}>
					{t("profiles.cancel")}
				</button>
				<button type="button" class="btn primary" disabled={busy} onClick={() => void run()}>
					<Icon name="upload" size={14} />
					{t("profiles.import_as_a_new_profile")}
				</button>
			</div>
		</div>
	);
}

/** Lets the owner's AI build a profile, then shows what it holds before anything is added. */
export function AiProfile({ onDone }: { onDone: (id: string, needs: string[]) => void }) {
	const [open, setOpen] = useState(false);
	const [incoming, setIncoming] = useState<{ file: unknown; preview: Preview } | null>(null);
	const close = () => {
		setOpen(false);
		setIncoming(null);
	};
	const names = list().map((p) => p.name).filter(Boolean);
	return (
		<>
			<AiCard about="profile" onClick={() => setOpen(true)} />
			{incoming ? (
				<Modal title={t("editor.ai_profile")} class="ai-dialog" onClose={close}>
					<ImportPreview
						file={incoming.file}
						preview={incoming.preview}
						onCancel={() => setIncoming(null)}
						onDone={(id) => {
							close();
							onDone(id, incoming.preview.requires);
							say(t("profiles.imported_check_the_switched_off"));
						}}
					/>
				</Modal>
			) : (
				open && (
					<AiGuide
						about="profile"
						start={names.length ? `- Profiles I already have: ${names.join(", ")}.` : "- I have no profile yet."}
						take={async (json) => {
							let file: unknown;
							try {
								file = JSON.parse(json);
							} catch {
								return t("editor.ai_cut");
							}
							setIncoming({ file, preview: await api<Preview>("POST", "/api/admin/import/preview", file) });
						}}
						onClose={close}
					/>
				)
			)}
		</>
	);
}

function FromCatalogue({ onDone, onCancel }: { onDone: (id: string) => void; onCancel: () => void }) {
	const { data, error, retry } = useCatalogue();
	const adding = useAdding((out) => onDone(out.profile!.id), t("profiles.new_profile"));
	const back = useRef<HTMLButtonElement>(null);
	useEffect(() => back.current?.focus(), []);
	return (
		<div class="prof-catalogue">
			<header>
				<button type="button" class="btn ghost" ref={back} disabled={adding.busy} onClick={onCancel}>
					<Icon name="chevron-left" size={16} />
					{t("profiles.profiles")}
				</button>
				<h3 class="settings-title">{t("profiles.from_catalogue")}</h3>
			</header>
			{data ? (
				<Catalogue data={data} start="profiles" asProfile {...adding} />
			) : error ? (
				<CatalogueState error={error} retry={retry} />
			) : (
				<CatalogueGhost />
			)}
		</div>
	);
}

export function ProfilesBody({ start, onOpen = openInStudio }: { start?: string; onOpen?: Open }) {
	const items = list();
	const [current, setCurrent] = useState<string | undefined>(start ?? items[0]?.id);
	const [incoming, setIncoming] = useState<{ file: unknown; preview: Preview } | null>(null);
	const [browsing, setBrowsing] = useState(false);
	const input = useRef<HTMLInputElement>(null);
	const selected = items.find((p) => p.id === current) ?? items[0];
	const [drag, setDrag] = useState<{ from: number; over: number } | null>(null);
	const move = (from: number, to: number) => {
		if (from === to) return;
		const next = [...items];
		next.splice(to, 0, ...next.splice(from, 1));
		setCurrent(selected?.id);
		save(next);
	};
	const [menu, setMenu] = useState<{ x: number; y: number; id: string } | null>(null);
	const asked = items.find((p) => p.id === menu?.id);
	const actionsOf = (p: Profile): DetailProps => {
		const at = items.indexOf(p);
		return {
			p,
			first: at === 0,
			last: at === items.length - 1,
			onMove: (by) => move(at, at + by),
			onChange: replace,
			onRemove: () => {
				save(items.filter((x) => x.id !== p.id));
				if (p === selected) setCurrent(undefined);
			},
		};
	};
	const replace = (p: Profile) => save(items.map((x) => (x.id === p.id ? p : x)));
	const add = (base: Partial<Profile> = {}) => {
		const p: Profile = { id: uid(), name: t("profiles.new_profile"), icon: "layers", pages: [], apps: [], trigger: "manual", ...base };
		save([...items, p]);
		setCurrent(p.id);
		setIncoming(null);
	};
	const morning = async () => {
		const had = items.find((p) => p.trigger === "hours" && p.from === "06:00" && p.to === "09:00");
		if (had) {
			setCurrent(had.id);
			setIncoming(null);
			return;
		}
		try {
			const out = await addFromCatalogue(["morning"], { name: t("profiles.morning"), icon: "sun" });
			const id = out.profile!.id;
			mutate((d) => {
				const own = d.profiles?.find((x) => x.id === id);
				if (own) Object.assign(own, { trigger: "hours", from: "06:00", to: "09:00", days: [] });
			});
			setCurrent(id);
			setIncoming(null);
			const page = deck.value?.pages.findIndex((x) => x.id === out.profile?.pages[0]) ?? -1;
			say(
				t("profiles.morning_added"),
				...(page >= 0
					? [
							{
								label: t("profiles.show_the_page"),
								run: () => {
									dialog.value = null;
									pageIndex.value = page;
								},
							},
						]
					: [])
			);
		} catch (e) {
			say((e as Error).message);
		}
	};
	const read = async (file?: File) => {
		if (!file) return;
		try {
			const data = JSON.parse(await file.text());
			setIncoming({ file: data, preview: await api<Preview>("POST", "/api/admin/import/preview", data) });
		} catch (e) {
			say(e instanceof SyntaxError ? t("profiles.this_file_isnt_valid_json") : (e as Error).message);
		} finally {
			if (input.current) input.current.value = "";
		}
	};
	const leaveCatalogue = (to: string) => {
		setBrowsing(false);
		requestAnimationFrame(() => document.querySelector<HTMLElement>(to)?.focus());
	};
	if (browsing)
		return (
			<FromCatalogue
				onCancel={() => leaveCatalogue(".prof-browse")}
				onDone={(id) => {
					setCurrent(id);
					leaveCatalogue(".prof .auto-row.on");
				}}
			/>
		);
	return (
		<div class="ext prof">
			<div class="auto-side">
				<ul class="ext-list" role="tablist" aria-label={t("profiles.profiles")}>
					{items.map((p, i) => (
						<li
							key={p.id}
							draggable={items.length > 1}
							onContextMenu={(e) => {
								e.preventDefault();
								// The menu key of the keyboard has no pointer: the menu opens under the row.
								const r = e.currentTarget.getBoundingClientRect();
								setMenu({ x: e.clientX || r.left, y: e.clientY || r.bottom, id: p.id });
							}}
							class={drag?.from === i ? "dragging" : drag?.over === i ? (i < drag.from ? "drop-before" : "drop-after") : undefined}
							onDragStart={(e) => {
								e.dataTransfer!.effectAllowed = "move";
								setDrag({ from: i, over: i });
							}}
							onDragEnd={() => setDrag(null)}
							onDragOver={(e) => {
								if (!drag) return;
								e.preventDefault();
								if (drag.over !== i) setDrag({ ...drag, over: i });
							}}
							onDrop={(e) => {
								if (!drag) return;
								e.preventDefault();
								move(drag.from, i);
								setDrag(null);
							}}>
							<button
								type="button"
								role="tab"
								aria-selected={!incoming && p.id === selected?.id}
								class={`ext-row auto-row${!incoming && p.id === selected?.id ? " on" : ""}`}
								onClick={() => {
									setCurrent(p.id);
									setIncoming(null);
								}}>
								<Icon name={p.icon} size={18} />
								<span class="auto-row-text">
									<span class="ext-name">{p.name || t("logic.untitled")}</span>
									<span class="auto-row-when">
										{modeOf(p) === "hours"
											? `${pagesLine(p)} · ${hoursLine(p)}`
											: modeOf(p) === "any" || modeOf(p) === "manual" || modeOf(p) === "state"
												? t(modeOf(p) === "any" ? "profiles.trigger_any" : `profiles.when_${whenOf(modeOf(p))}`)
												: pagesLine(p) + (p.apps.length ? ` · ${appsLine(p.apps)}` : "")}
									</span>
								</span>
							</button>
						</li>
					))}
				</ul>
				{menu && asked && <RowMenu key={menu.id} at={menu} {...actionsOf(asked)} onClose={() => setMenu(null)} />}
				<button type="button" class="btn dashed" onClick={() => add()}>
					<Icon name="plus" size={14} />
					{t("profiles.new_profile")}
				</button>
				<button type="button" class="btn ghost" title={t("profiles.morning_page_hint")} onClick={() => void morning()}>
					<Icon name="clock" size={14} />
					{t("profiles.morning_template")}
				</button>
				<button
					type="button"
					class="btn prof-browse"
					onClick={() => {
						setBrowsing(true);
						setIncoming(null);
					}}>
					<Icon name="sparkle" size={14} />
					{t("profiles.from_catalogue")}
				</button>
				<AiProfile
					onDone={(id) => {
						setIncoming(null);
						setCurrent(id);
					}}
				/>
				<button type="button" class="btn" onClick={() => input.current?.click()}>
					<Icon name="upload" size={14} />
					{t("profiles.import")}
				</button>
				<button type="button" class="btn ghost" onClick={() => void download().catch((e) => say(e.message))}>
					<Icon name="download" size={14} />
					{t("profiles.export_every_page")}
				</button>
				<input ref={input} type="file" accept=".json,application/json" hidden onChange={(e) => void read(e.currentTarget.files?.[0])} />
			</div>
			{incoming ? (
				<ImportPreview
					file={incoming.file}
					preview={incoming.preview}
					onCancel={() => setIncoming(null)}
					onDone={(id) => {
						setIncoming(null);
						setCurrent(id);
						say(t("profiles.imported_check_the_switched_off"));
					}}
				/>
			) : selected ? (
				<Detail key={selected.id} {...actionsOf(selected)} onOpen={onOpen} />
			) : (
				<div class="ext-detail auto-empty">
					<span class="es-icon">
						<Icon name="layers" size={26} />
					</span>
					<h3>{t("profiles.no_profile_yet")}</h3>
					<p>{t("profiles.a_profile_groups_pages")}</p>
					<div class="row">
						<button type="button" class="btn primary" onClick={() => setBrowsing(true)}>
							<Icon name="sparkle" size={14} />
							{t("profiles.from_catalogue")}
						</button>
						<button type="button" class="btn" onClick={() => add()}>
							<Icon name="plus" size={14} />
							{t("profiles.create_a_profile")}
						</button>
					</div>
				</div>
			)}
		</div>
	);
}

export function Profiles({ onClose }: { onClose: () => void }) {
	return (
		<Modal title={t("profiles.profiles")} wide onClose={onClose}>
			<ProfilesBody />
		</Modal>
	);
}
