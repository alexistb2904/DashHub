import { joined, parted } from "../core/layout/desktop";
import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { accentOf, applyAccent } from "../core/appearance";
import { OldEngine } from "../core/engine";
import { lang, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { Boot, Logo } from "../core/logo";
import { editorColor, getSettings, restartAndOpen, saveSettings, type SettingsView } from "../core/server";
import { asLook } from "../core/theme";
import { api, deck, deckRev, desktopOptions, enabledPlugins, hosting, loadPlugins, pageIndex, plugins, type Deck, type DesktopOptions, type PluginInfo } from "../core/store";
import { AgentHooks } from "../editor/extensions/AgentHooks";
import { addFromCatalogue, CatalogueState, forYou, pickedLine, useCatalogue, type CatalogueData, type Pack, type Template } from "../editor/profiles/Catalogue";
import { DeskPreview, MonitorMap, problem, useDesktop } from "../editor/Desktop";
import { currentPage, gridRows, monitorOf, monitors, mutate, saving, seatMonitors, uid } from "../editor/model";
import { attachAutomations, usable } from "../editor/automations/packAutomations";
import { NavField, putNav } from "../editor/themes/NavField";
import { PageStage } from "../editor/profiles/PagePreview";
import { AiProfile } from "../editor/profiles/Profiles";
import { QuickLook, ThemeEditor } from "../editor/themes/ThemeEditor";
import { AiLook, LookThumb } from "../editor/themes/Themes";
import { applyLook, builtinLooks, currentLook, editLook, loadLooks, lookName, savedLooks, unasked } from "../editor/themes/themeState";
import { DiscordGuide, Link } from "../editor/extensions/DiscordGuide";
import { linked, QuickSettings } from "../editor/extensions/ExtensionDetail";
import { type Grid } from "../editor/StreamDeck";
import { ACCENTS, Modal, Switch, Toast } from "../editor/ui";
import { ember } from "../widgets/core";
import { Autostart, Connect, DeviceStep } from "./ScreenSteps";
import { LinuxStep, MacStep, type LinuxDeps, type MacPermissions } from "./SystemSteps";
import { Choice, PLACES, save, type Ctx, type Mode, type Place, type Ready } from "./parts";
import { EditorAccent, ScreenAccent, ThemeField } from "../editor/settings/Appearance";

// The setup is where a theme gets chosen: trying one never opens a question here.
Object.assign(unasked, { css: "mine", nav: "theirs" });

const STEPS = ["welcome", "device", "style", "look", "linux", "macos", "apps", "profiles", "pages", "settings", "desktop", "connect"] as const;
type Step = (typeof STEPS)[number];
// The steps whose choices build the deck.
const BUILDS: Step[] = ["profiles", "pages"];
const SCREENS_ONLY: Step[] = ["style", "profiles", "pages", "connect"];
const LABELS: Record<Step, string> = {
	welcome: "setup.language",
	linux: "setup.linux",
	macos: "setup.mac_title",
	device: "setup.step_where",
	apps: "setup.step_apps",
	profiles: "profiles.profiles",
	pages: "editor.pages",
	settings: "setup.step_settings",
	style: "setup.step_style",
	look: "setup.step_look",
	desktop: "desktop.title",
	connect: "setup.step_connect",
};

const PLACE_KEY = "dashhub.setup.place";
const BROWSER: Mode[] = ["phone", "iphone", "web"];

const glide = (): ScrollBehavior => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

function Welcome({ ctx }: { ctx: Ctx }) {
	const s = ctx.view.settings;
	const pick = async (language: string) => {
		await save({ language }, ctx);
		await loadPlugins();
	};
	return (
		<>
			<h1>{t("setup.welcome_to_dashhub")}</h1>
			<p class="su-lead">{t(ctx.place ? "setup.welcome_lead_desktop" : "setup.welcome_lead")}</p>
			<OldEngine />
			<h2>{t("setup.language")}</h2>
			<div class="su-keys">
				<Choice on={s.language === "auto"} icon="globe" title={t("setup.system")} hint={ctx.view.languages[ctx.view.system_language]} onClick={() => void pick("auto")} />
				{Object.entries(ctx.view.languages).map(([code, name]) => (
					<Choice key={code} on={s.language === code} mark={code.toUpperCase()} title={name} onClick={() => void pick(code)} />
				))}
			</div>
		</>
	);
}

const APPS: Record<string, string> = {
	discord: "discord",
	agents: "bot",
	obs: "record",
	streamlabs: "video",
	twitch: "twitch",
	youtube: "youtube",
	media: "music",
	spotify: "spotify",
	sonar: "headphones",
	homeassistant: "home",
	elgato: "sun",
	hue: "lightbulb",
	weather: "cloud-sun",
};
type Detection = Record<string, { detected: boolean; suggested: boolean | null; configured: boolean; app?: { path: string; process: string } }>;

function iconFor(p: PluginInfo) {
	return APPS[p.id] ?? p.icon;
}

function useDetection() {
	const [results, setResults] = useState<Detection | null>(null);
	useEffect(() => {
		if (hosting.value === "server") {
			setResults({});
			return;
		}
		let live = true;
		api<Detection>("GET", "/api/admin/setup/apps").then(
			(found) => {
				if (live) setResults(found);
			},
			() => {
				if (live) setResults({});
			}
		);
		return () => {
			live = false;
		};
	}, []);
	return results;
}

type Picks = { packs: string[]; pages: string[] };
const NO_PICKS: Picks = { packs: [], pages: [] };
/** What someone wants to see at first: a few large things, or everything the profiles hold. */
type Level = "simple" | "full";
const FIRST_PROFILE: Record<Level, string[]> = { simple: ["calm"], full: ["everyday"] };
const FIRST_PROFILES = 6;

const packsOf = (picks: Picks, data: CatalogueData | null) => {
	const packs = picks.packs.map((id) => data?.profiles.find((p) => p.id === id)).filter((p): p is Pack => !!p);
	// The first one is the default. A profile that opens by itself needs no such help.
	const first = packs.find((p) => !p.opens) ?? packs[0];
	return packs.sort((a, b) => Number(b === first) - Number(a === first));
};
const templatesOf = (picks: Picks, data: CatalogueData | null) => [...new Set([...packsOf(picks, data).flatMap((p) => p.pages), ...picks.pages])];

function needsOf(picks: Picks, data: CatalogueData | null) {
	const ids = templatesOf(picks, data);
	const needs = (data?.templates ?? []).filter((x) => ids.includes(x.id)).flatMap((x) => x.needs);
	return [...new Set(needs.filter((n) => n.installed).map((n) => n.id))];
}

const turned = (ids: string[], id: string) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);

function picksLine(picks: Picks, data: CatalogueData | null) {
	const packs = packsOf(picks, data);
	const line = pickedLine({ templates: templatesOf(picks, data), pack: packs.length === 1 ? packs[0].id : undefined }, data);
	return packs.length > 1 ? `${line} · ${t("setup.want_n_profiles", { n: packs.length, name: packs[0].name })}` : line;
}

// Now playing works with no settings: on a Mac it only needs the system's permission.
const neededFields = (p: PluginInfo) => (p.id === "media" ? [] : (p.settings ?? []).filter((f) => f.quick || f.required).map((f) => f.key));

// An optional list that is empty is not something to do.
const lacks = (p: PluginInfo) => !!p.missing?.length || p.status_level === "warn" || p.status_level === "error";

const needsSetup = (ids: string[], macos: boolean) =>
	plugins.value.filter((p) => ids.includes(p.id) && (p.id === "agents" || p.id === "discord" || p.id === "spotify" || (p.id === "media" && macos) || neededFields(p).length));
const chosenApps = (w: Pick<Wants, "selections" | "quiet">) => Object.keys(w.selections).filter((id) => w.selections[id] && !w.quiet.has(id));

type Start = "keep" | "blank" | null;
/** What the deck was built from: `current` tells whether to build it again, the picks come back when a change is skipped. */
type Applied = { current: string; picks: Picks; start: Start };
/** `ask` is for pages that arrived after the last build, `needs` for the extensions they use. */
type Owned = { current: boolean; ask: boolean; needs: string[] };
type Wants = {
	picks: Picks;
	start: Start;
	choose: (picks: Picks, start: Start) => void;
	sync: () => Promise<void>;
	/** The extensions changed: the profiles that suit them may not be the same. */
	refresh: () => void;
	selections: Record<string, boolean>;
	setSelection: (id: string, on: boolean) => void;
	applied: Applied;
	results: Detection | null;
	programs: Program[] | null;
	/** The paths of the programs that get a button. */
	apps: string[];
	setApps: (apps: string[]) => void;
	/** The first profile was offered once: taking it off keeps it off. */
	offered: { current: boolean };
	/** The pages on the deck are the owner's own, from an earlier setup or from their AI: they stay unless something else is picked. */
	owned: Owned;
	quiet: Set<string>;
	/** Whether the automations of the picked profiles come along. */
	autos: boolean;
	setAutos: (on: boolean) => void;
};

function effectiveStart(w: Pick<Wants, "picks" | "start">) {
	return w.picks.packs.length || w.picks.pages.length ? "catalogue" : (w.start ?? "keep");
}

type Program = { name: string; path: string; process: string; icon: string; known: boolean; plugin?: string };

function usePrograms() {
	const [programs, setPrograms] = useState<Program[] | null>(null);
	useEffect(() => {
		let live = true;
		// A server has no programs of its own to open.
		if (hosting.value === "server") setPrograms([]);
		else
			api<Program[]>("GET", "/api/admin/setup/programs").then(
				(list) => live && setPrograms(list),
				() => live && setPrograms([])
			);
		return () => {
			live = false;
		};
	}, []);
	return programs;
}

const FIRST_PROGRAMS = 24;
// Of the programs people know, how many start picked. One with an extension always does.
const FIRST_PICKS = 12;
// What most people have at home or online, and that no program of the PC stands for.
const SERVICES = ["weather", "spotify", "youtube", "twitch", "homeassistant", "googlehome", "hue", "elgato", "wled", "lights", "sonar", "calendar", "mail"];

function AppCard({ name, image, icon, hint, on, onClick }: { name: string; image?: string; icon: string; hint?: string; on: boolean; onClick: () => void }) {
	const [failed, setFailed] = useState(false);
	return (
		<button type="button" class={`su-app${on ? " on" : ""}`} aria-pressed={on} title={name} onPointerDown={(e) => ember(e.currentTarget, e)} onClick={onClick}>
			<span class="ember" />
			{image && !failed ? <img src={image} width={40} height={40} alt="" loading="lazy" onError={() => setFailed(true)} /> : <Icon name={icon} size={32} />}
			<span class="su-app-name">{name}</span>
			{hint && <span class="su-app-hint">{hint}</span>}
			{on && (
				<span class="su-check" aria-hidden="true">
					<Icon name="check" size={14} />
				</span>
			)}
		</button>
	);
}

function AppsStep({ ctx, w, onReady }: { ctx: Ctx; w: Wants; onReady: Ready }) {
	const { results, programs, apps, setApps } = w;
	const [query, setQuery] = useState("");
	const [all, setAll] = useState(false);
	onReady(async () => {
		if (programs && JSON.stringify(apps) !== JSON.stringify(ctx.view.settings.apps ?? [])) await save({ apps }, ctx);
		const changed = Object.entries(w.selections).filter(([id, on]) => plugins.value.some((p) => p.id === id && p.enabled !== on));
		for (const [id, on] of changed) await api("PUT", `/api/admin/plugin/${id}`, { enabled: on });
		if (changed.length) await loadPlugins();
		w.refresh();
	});
	const usable = plugins.value.filter((p) => !p.builtin && !p.removable && !p.load_error);
	const turn = (app: Program) => {
		const next = turned(apps, app.path);
		setApps(next);
		if (!app.plugin || !usable.some((p) => p.id === app.plugin)) return;
		// Two programs can share one extension: it stays on as long as one of them is picked.
		const picked = (programs ?? []).some((x) => x.plugin === app.plugin && next.includes(x.path));
		// Running the setup again never turns off what was already in use.
		const on = picked || (ctx.view.settings.onboarded && usable.some((p) => p.id === app.plugin && p.enabled));
		w.setSelection(app.plugin, on);
	};
	const needle = query.trim().toLocaleLowerCase(locale());
	const says = (text: string) => text.toLocaleLowerCase(locale()).includes(needle);
	const listed = (programs ?? []).filter((p) => (needle ? says(p.name) : all || p.known || apps.includes(p.path)));
	const shown = needle || all ? listed : listed.filter((p, i) => i < FIRST_PROGRAMS || apps.includes(p.path));
	const covered = new Set((programs ?? []).filter((p) => p.known).map((p) => p.plugin));
	const extensions = usable
		.filter((p) => (needle ? says(`${p.name} ${p.description}`) : !covered.has(p.id)))
		.sort((a, b) => a.name.localeCompare(b.name, locale()));
	const first = extensions.filter((p) => SERVICES.includes(p.id) || results?.[p.id]?.detected || results?.[p.id]?.suggested).sort((a, b) => Number(!!results?.[b.id]?.detected) - Number(!!results?.[a.id]?.detected));
	const others = extensions.filter((p) => !first.includes(p));
	const cards = (list: PluginInfo[]) => (
		<div class="su-apps">
			{list.map((p) => {
				const result = results?.[p.id];
				const on = w.selections[p.id] ?? (p.enabled && !p.missing?.length);
				return (
					<AppCard
						key={p.id}
						on={on}
						icon={iconFor(p)}
						image={result?.app && `/api/admin/app-icon?${new URLSearchParams(result.app)}`}
						name={nameOf(p, ctx.macos)}
						hint={result?.detected ? t("setup.detected") : undefined}
						onClick={() => w.setSelection(p.id, !on)}
					/>
				);
			})}
		</div>
	);
	const waiting = !results || !programs;
	return (
		<>
			<h1>{t("setup.which_apps")}</h1>
			<p class="su-lead">{t("setup.apps_lead")}</p>
			<input type="search" class="search" value={query} aria-label={t("setup.find_app")} placeholder={t("setup.find_app")} onInput={(e) => setQuery(e.currentTarget.value)} />
			{waiting && (
				<p class="su-hint" role="status">
					{t("setup.detecting_apps")}
				</p>
			)}
			{shown.length > 0 && (
				<section>
					<h2>{t("setup.on_this_pc")}</h2>
					<div class="su-apps">
						{shown.map((app) => (
							<AppCard
								key={app.path}
								on={apps.includes(app.path)}
								icon="app"
								image={`/api/admin/app-icon?${new URLSearchParams({ path: app.icon, process: app.process })}`}
								name={app.name}
								onClick={() => turn(app)}
							/>
						))}
					</div>
					{!needle && !all && programs!.length > shown.length && (
						<button type="button" class="btn small ghost su-all" onClick={() => setAll(true)}>
							<Icon name="chevron-down" size={14} />
							{t("setup.show_all_programs", { n: programs!.length })}
						</button>
					)}
				</section>
			)}
			{!waiting && first.length > 0 && (
				<section>
					<h2>{t("setup.services")}</h2>
					{cards(first)}
				</section>
			)}
			{!waiting &&
				others.length > 0 &&
				(needle ? (
					<section>
						<h2>{t("setup.want_more")}</h2>
						{cards(others)}
					</section>
				) : (
					<details class="advanced su-more-apps">
						<summary>
							<Icon name="chevron-down" size={14} />
							{t("setup.want_more")}
							<span class="count">{others.length}</span>
						</summary>
						{cards(others)}
					</details>
				))}
			{!waiting && !shown.length && !extensions.length && <p class="su-hint">{t("editor.nothing_matches_query", { query })}</p>}
		</>
	);
}

const nameOf = (p: PluginInfo, macos: boolean) => (p.id === "media" ? t(macos ? "setup.mac_media" : "setup.media_any_app") : p.name);

// One line per sentence: the help of an extension often covers several services, and each reader needs one of them.
// A sentence that starts with a small letter (iCloud) is not seen as one.
const sentences = (text: string) => ("Segmenter" in Intl ? [...new Intl.Segmenter(lang.value, { granularity: "sentence" }).segment(text.replaceAll(". iCloud", ".\niCloud"))].map((x) => x.segment.trim()).filter(Boolean) : [text]);

function AppConfig({ p, macos }: { p: PluginInfo; macos: boolean }) {
	const wrong = p.status_level === "warn" || p.status_level === "error";
	const onField = wrong && p.settings?.some((f) => f.key === p.status_field);
	const keys = [...new Set([...neededFields(p), ...(onField ? [p.status_field!] : [])])];
	const help = p.id !== "discord" && !p.settings?.some((f) => f.help === p.setup_help) && p.setup_help;
	return (
		<div class="su-config">
			<div class="su-config-form">
				{p.status && !onField && (
					<p class={`su-hint${wrong ? " su-config-wrong" : ""}`} role="status">
						{wrong && <Icon name="alert" size={16} />}
						{p.status}
					</p>
				)}
				{p.id === "agents" && <AgentHooks />}
				{p.id === "discord" && <DiscordGuide />}
				{p.id === "media" && macos && <p class="su-hint">{t("setup.mac_automation_hint")}</p>}
				{keys.length > 0 && <QuickSettings p={p} only={keys} bare={p.id === "discord"} />}
				{p.id === "spotify" && p.config?.connection !== "desktop" && (
					<div class="su-row">
						<Link href="/p/spotify/setup">{t("setup.sign_in_spotify")}</Link>
					</div>
				)}
			</div>
			{help && (
				<aside class="su-config-help" aria-label={t("setup.settings_how")}>
					<h3>{t("setup.settings_how")}</h3>
					<ul>
						{sentences(help).map((x) => (
							<li key={x}>{linked(x)}</li>
						))}
					</ul>
				</aside>
			)}
		</div>
	);
}

/** A name to tick. Pointing at it is enough to see its pages next to the list. */
function PickTile({ icon, name, text, on, shown, onClick, onShow }: { icon: string; name: string; text: string; on: boolean; shown: boolean; onClick: () => void; onShow: () => void }) {
	const timer = useRef(0);
	useEffect(() => () => window.clearTimeout(timer.current), []);
	return (
		<button
			type="button"
			class={`su-pick${on ? " on" : ""}${shown ? " shown" : ""}`}
			aria-pressed={on}
			aria-label={name}
			title={text}
			onFocus={onShow}
			// The pointer crosses other names on its way: only the one it rests on is shown.
			onPointerEnter={(e) => e.pointerType === "mouse" && (timer.current = window.setTimeout(onShow, 180))}
			onPointerLeave={() => window.clearTimeout(timer.current)}
			onClick={() => {
				onShow();
				onClick();
			}}>
			<Icon name={icon} size={18} />
			<span class="su-pick-name">{name}</span>
			<span class="su-pick-check">{on && <Icon name="check" size={14} />}</span>
		</button>
	);
}

type Shown = { id: string; name: string; text: string; meta?: ComponentChildren; pages: Template[] };

/** The list on one side, and on the other the real pages of what it points at. */
function Showcase({ shown, children }: { shown?: Shown; children: ComponentChildren }) {
	const [at, setAt] = useState(0);
	useEffect(() => setAt(0), [shown?.id]);
	const page = shown?.pages[at] ?? shown?.pages[0];
	return (
		<div class="su-look su-show">
			<div class="su-look-stage">
				{shown && page ? (
					<>
						<PageStage item={page} pages={shown.pages} caption={false} />
						{shown.pages.length > 1 && (
							<div class="segmented small su-look-pages" role="group" aria-label={t("editor.pages")}>
								{shown.pages.map((p, i) => (
									<button type="button" key={p.id} class={p === page ? "on" : ""} aria-pressed={p === page} onClick={() => setAt(i)}>
										<Icon name={p.icon} size={16} />
										{p.name}
									</button>
								))}
							</div>
						)}
						<div class="su-shown">
							<b>{shown.name}</b>
							<p>{shown.text}</p>
							{shown.meta && <p class="su-pick-meta">{shown.meta}</p>}
						</div>
					</>
				) : (
					<div class="su-stage-ghost" />
				)}
			</div>
			<div class="su-look-controls">{children}</div>
		</div>
	);
}

function ProfilePicker({ data, picks, onPick, children }: { data: CatalogueData; picks: Picks; onPick: (picks: Picks) => void; children?: ComponentChildren }) {
	const byId = new Map(data.templates.map((x) => [x.id, x]));
	// Those that suit this PC, then the others in the order of the catalogue.
	const profiles = [...new Set([...forYou(data), ...[...data.profiles].sort((a, b) => b.match - a.match)])].filter(
		// Discord runs on a PC only: a server has no Discord to talk to.
		(p) => byId.has(p.pages[0]) && (p.id !== "discord" || plugins.value.some((x) => x.id === p.id))
	);
	const simple = data.profiles.filter((p) => p.minimal && byId.has(p.pages[0]));
	const activities = profiles.filter((p) => !p.program && !p.minimal);
	const programs = profiles.filter((p) => p.program);
	const more = [...activities.slice(FIRST_PROFILES), ...programs.filter((p) => !p.match)];
	const [seen, setSeen] = useState("");
	const [open, setOpen] = useState(() => more.some((p) => picks.packs.includes(p.id)));
	const pack = data.profiles.find((p) => p.id === (seen || picks.packs[0])) ?? simple[0] ?? profiles[0];
	const tiles = (list: Pack[]) => (
		<div class="su-picks">
			{list.map((p) => (
				<PickTile
					key={p.id}
					icon={p.icon}
					name={p.name}
					text={p.description}
					on={picks.packs.includes(p.id)}
					shown={p === pack}
					onShow={() => setSeen(p.id)}
					onClick={() => onPick({ ...picks, packs: turned(picks.packs, p.id) })}
				/>
			))}
		</div>
	);
	return (
		<Showcase
			shown={
				pack && {
					id: pack.id,
					name: pack.name,
					text: pack.description,
					pages: pack.pages.map((id) => byId.get(id)).filter((x): x is Template => !!x),
					meta: (
						<>
							{t(pack.pages.length === 1 ? "profiles.one_page" : "profiles.n_pages", { n: pack.pages.length })}
							{pack.opens && (
								<span>
									<Icon name="bolt" size={12} />
									{t("setup.want_opens")}
								</span>
							)}
							{!!pack.found?.length && (
								<span>
									<Icon name="gamepad" size={12} />
									{pack.found.join(", ")}
								</span>
							)}
						</>
					),
				}
			}>
			{[
				{ id: "su-simple", name: t("setup.want_simple"), list: simple },
				{ id: "su-for-you", name: t("setup.want_full"), list: activities.slice(0, FIRST_PROFILES) },
				{ id: "su-found", name: t("setup.want_programs"), list: programs.filter((p) => p.match > 0) },
			]
				.filter((g) => g.list.length)
				.map((g) => (
					<section key={g.id} aria-labelledby={g.id}>
						<h2 id={g.id}>{g.name}</h2>
						{tiles(g.list)}
					</section>
				))}
			{more.length > 0 && (
				<details class="advanced su-more-apps" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
					<summary>
						<Icon name="chevron-down" size={14} />
						{t("setup.want_more_profiles")}
						<span class="count">{more.length}</span>
					</summary>
					{open && tiles(more)}
				</details>
			)}
			{children}
		</Showcase>
	);
}

/** Every page of the catalogue, one theme at a time or all of them. Those the chosen profiles already have are left out. */
function PagePicker({ data, picks, onPick }: { data: CatalogueData; picks: Picks; onPick: (picks: Picks) => void }) {
	const [query, setQuery] = useState("");
	const [at, setAt] = useState("");
	const [seen, setSeen] = useState("");
	const packs = packsOf(picks, data);
	const left = new Set(data.templates.filter((x) => !packs.some((p) => p.pages.includes(x.id))));
	const ordered = [...new Set([...packs, ...forYou(data), ...data.profiles])];
	const take = (id: string, name: string, icon: string, ids: string[]) => ({ id, name, icon, pages: [...left].filter((x) => ids.includes(x.id) && left.delete(x)) });
	const groups = [
		...ordered.filter((p) => !p.program).map((p) => take(p.id, p.name, p.icon, [...p.pages, ...p.more])),
		take(
			"programs",
			t("editor.catalogue_programs"),
			"app",
			ordered.filter((p) => p.program).flatMap((p) => p.pages)
		),
		take(
			"other",
			t("editor.catalogue_other"),
			"grid",
			data.templates.map((x) => x.id)
		),
	].filter((g) => g.pages.length);
	const words = query.trim().toLocaleLowerCase(locale()).split(/\s+/);
	const says = (x: Template) => words.every((word) => `${x.name} ${x.description} ${x.needs.map((n) => n.name).join(" ")}`.toLocaleLowerCase(locale()).includes(word));
	const listed = (query.trim() ? groups.map((g) => ({ ...g, pages: g.pages.filter(says) })) : groups.filter((g) => !at || g.id === at)).filter((g) => g.pages.length);
	const pages = listed.flatMap((g) => g.pages);
	const page = data.templates.find((x) => x.id === seen) ?? pages[0];
	const count = (list: Template[]) => list.filter((x) => picks.pages.includes(x.id)).length;
	const chip = (id: string, name: string, icon: string, n: number) => (
		<button key={id} type="button" class={`su-alt${at === id ? " on" : ""}`} aria-pressed={at === id} onClick={(e) => {
				setAt(id);
				setSeen("");
				e.currentTarget.scrollIntoView({ behavior: glide(), block: "nearest", inline: "center" });
			}}>
			<Icon name={icon} size={18} />
			{name}
			{n > 0 && <span class="su-theme-n">{n}</span>}
		</button>
	);
	return (
		<>
			<input
				type="search"
				class="search"
				value={query}
				aria-label={t("editor.catalogue_find")}
				placeholder={t("editor.catalogue_find")}
				onInput={(e) => (setQuery(e.currentTarget.value), setSeen(""))}
			/>
			{!query.trim() && (
				<div
					class="su-programs su-themes"
					role="group"
					aria-label={t("editor.catalogue")}
					onWheel={(e) => {
						const row = e.currentTarget;
						const before = row.scrollLeft;
						row.scrollLeft += e.deltaY;
						if (row.scrollLeft !== before) e.preventDefault();
					}}>
					{chip("", t("automate.show_all"), "layers", picks.pages.length)}
					{groups.map((g) => chip(g.id, g.name, g.icon, count(g.pages)))}
				</div>
			)}
			{pages.length > 0 ? (
				<Showcase shown={page && { id: page.id, name: page.name, text: page.description, pages: [page] }}>
					{listed.map((g) => (
						<section key={g.id} aria-label={g.name}>
							{listed.length > 1 && <h2>{g.name}</h2>}
							<div class="su-picks">
								{g.pages.map((x) => (
									<PickTile
										key={x.id}
										icon={x.icon}
										name={x.name}
										text={x.description}
										on={picks.pages.includes(x.id)}
										shown={x === page}
										onShow={() => setSeen(x.id)}
										onClick={() => onPick({ ...picks, pages: turned(picks.pages, x.id) })}
									/>
								))}
							</div>
						</section>
					))}
				</Showcase>
			) : (
				<p class="su-hint">{t("editor.nothing_matches_query", { query: query.trim() })}</p>
			)}
		</>
	);
}

function PickerGhost() {
	return (
		<div role="status" aria-label={t("editor.loading")}>
			<Showcase>
				<div class="su-picks ghost">
					{Array.from({ length: 2 * FIRST_PROFILES }, (_, i) => (
						<i key={i} />
					))}
				</div>
			</Showcase>
		</div>
	);
}

type BuildStep = { ctx: Ctx; w: Wants; known: CatalogueData | null; onReady: Ready; onData: (data: CatalogueData) => void };

async function saved() {
	while (saving.peek() === "saving") await new Promise((done) => setTimeout(done, 100));
	if (saving.peek() === "error") throw new Error(t("editor.not_saved"));
}

// What the setup itself added, to take it back when other profiles or none replace it.
let added = new Set<string>();
const screenPages = (d: Deck) => d.pages.some((p) => p.target !== "desktop" && p.widgets.length > 0);
const itemsOf = (d: Deck) => [...(d.automations ?? []), ...(d.sequences ?? [])];

async function replace(path: string, body: Record<string, unknown>, autos: boolean) {
	await saved();
	const out = await api<{ deck: Deck; rev: string; autos?: Record<string, string[]> }>("POST", path, body);
	deckRev.value = out.rev;
	deck.value = joined(out.deck);
	const given = autos ? Object.entries(out.autos ?? {}).filter(([, ids]) => ids.length) : [];
	if (!given.length && !added.size) return;
	// An extension that the pages just turned on may be the one an automation waits for.
	await loadPlugins();
	mutate((d) => {
		if (d.automations) d.automations = d.automations.filter((x) => !added.has(x.id));
		if (d.sequences) d.sequences = d.sequences.filter((x) => !added.has(x.id));
		const own = new Set(itemsOf(d).map((x) => x.id));
		given.forEach(([id, ids]) => attachAutomations(d, id, ids, true));
		added = new Set(itemsOf(d).map((x) => x.id).filter((id) => !own.has(id)));
	});
	await saved();
}

/** Puts the pages of these profiles in place of the deck's, with their automations when they are wanted. */
const build = (packs: string[], templates: string[], autos: boolean) => replace("/api/admin/catalogue/apply", { templates, packs, mode: "replace" }, autos);

function AutomationsSwitch({ packs, w }: { packs: Pack[]; w: Wants }) {
	const list = usable([...new Set(packs.flatMap((p) => p.autos ?? []))]);
	if (!list.length) return null;
	return (
		<div class="su-autos">
			<Switch label={t("setup.automations")} checked={w.autos} onChange={w.setAutos} />
			<span>
				<b>{t("setup.automations")}</b>
				<span class="su-hint">{list.map((x) => t(`automate.tpl_${x.id}`)).join(" · ")}</span>
			</span>
		</div>
	);
}

const LEVELS: { id: Level; icon: string; pages: string[] }[] = [
	{ id: "full", icon: "grid", pages: ["home", "sound", "pc_controls"] },
	{ id: "simple", icon: "sparkle", pages: ["calm_home", "calm_music", "calm_apps", "calm_controls"] },
];

function StyleStep({ w, level, setLevel }: { w: Wants; level: Level | null; setLevel: (level: Level) => void }) {
	const { data, error, retry } = useCatalogue();
	const [at, setAt] = useState(0);
	const shown = LEVELS.find((x) => x.id === (level ?? "full"))!;
	const pages = shown.pages.map((id) => data?.templates.find((x) => x.id === id)).filter((x): x is Template => !!x);
	const calm = data?.profiles.find((p) => p.id === FIRST_PROFILE.simple[0]);
	return (
		<>
			<h1>{t("setup.style_title")}</h1>
			<p class="su-lead">{t("setup.style_lead")}</p>
			<div class="su-look">
				<div class="su-look-stage">
					{pages.length > 0 ? <PageStage item={pages[at] ?? pages[0]} pages={pages} caption={false} /> : error ? <CatalogueState error={error} retry={retry} /> : <div class="su-stage-ghost" role="status" aria-label={t("editor.loading")} />}
					{pages.length > 1 && (
						<div class="segmented small su-look-pages" role="group" aria-label={t("editor.pages")}>
							{pages.map((p, i) => (
								<button type="button" key={p.id} class={i === at ? "on" : ""} aria-pressed={i === at} onClick={() => setAt(i)}>
									<Icon name={p.icon} size={16} />
									{p.name}
								</button>
							))}
						</div>
					)}
				</div>
				<div class="su-look-controls">
					<div class="su-styles" role="group" aria-label={t("setup.step_style")}>
						{LEVELS.map((x) => (
							<Choice
								key={x.id}
								on={level === x.id}
								icon={x.icon}
								title={t(`setup.style_${x.id}`)}
								hint={t(`setup.style_${x.id}_hint`)}
								onClick={() => {
									setAt(0);
									setLevel(x.id);
								}}
							/>
						))}
					</div>
					{level === "simple" && calm && <AutomationsSwitch packs={[calm]} w={w} />}
					<p class="su-hint">{t("setup.style_later")}</p>
				</div>
			</div>
		</>
	);
}

/** The catalogue, and what puts the picks of these steps on the deck. */
function useBuild({ ctx, w, known, onReady, onData }: BuildStep) {
	const { data: fresh, error, retry } = useCatalogue();
	// Coming back to the step shows the choices at once.
	const data = known ?? fresh;
	useEffect(() => void (fresh && onData(fresh)), [fresh]);
	const onboarded = ctx.view.settings.onboarded || w.owned.current;
	const start = effectiveStart(w);
	onReady(async () => {
		await w.sync();
		const packs = !onboarded && start === "keep" ? FIRST_PROFILE.full : packsOf(w.picks, data).map((p) => p.id);
		const templates = start === "catalogue" ? w.picks.pages : [];
		const choice = JSON.stringify([start, start === "catalogue" ? templatesOf(w.picks, data) : templates, packs, w.picks.pages, ctx.view.settings.apps, w.autos]);
		if (w.applied.current !== choice && (start === "blank" || templates.length || packs.length)) {
			if (start === "blank") await replace("/api/admin/starter", { kind: "blank" }, false);
			else await build(packs, templates, w.autos);
			Object.assign(w.applied, { current: choice, picks: w.picks, start: w.start });
			w.owned.ask = false;
		}
		await w.sync();
	});
	return { data, start, onboarded, wait: error ? <CatalogueState error={error} retry={retry} /> : <PickerGhost /> };
}

function ProfilesStep(props: BuildStep) {
	const { w } = props;
	const { data, start, onboarded, wait } = useBuild(props);
	useEffect(() => {
		if (!data || onboarded || w.offered.current) return;
		w.offered.current = true;
		if (w.start === null && !w.picks.packs.length && !w.picks.pages.length) w.choose({ packs: FIRST_PROFILE.full, pages: [] }, null);
	}, [data]);
	const fromAi = (_: string, needs: string[]) => {
		// The empty pages DashHub starts with.
		if (!onboarded) {
			const kept = new Set(deck.value!.profiles?.flatMap((p) => p.pages));
			mutate((x) => (x.pages = x.pages.filter((p) => kept.has(p.id) || p.widgets.length || p.target)));
		}
		Object.assign(w.owned, { current: true, ask: true, needs: [...w.owned.needs, ...needs] });
		Object.assign(w.applied, { picks: NO_PICKS, start: "keep" });
		w.choose(NO_PICKS, "keep");
	};
	return (
		<>
			<h1>{t("setup.want_title")}</h1>
			<p class="su-lead">{t("setup.want_profiles_lead")}</p>
			{onboarded && (
				<div class="su-alts">
					<button type="button" class={`su-alt${start === "keep" ? " on" : ""}`} aria-pressed={start === "keep"} onClick={() => w.choose(NO_PICKS, "keep")}>
						<Icon name="grid" size={18} />
						{t("setup.keep_my_pages")}
					</button>
				</div>
			)}
			{data ? (
				<ProfilePicker data={data} picks={w.picks} onPick={(picks) => w.choose(picks, null)}>
					<AutomationsSwitch packs={packsOf(w.picks, data)} w={w} />
					<section class="su-look-group" aria-labelledby="su-other-starts">
						<h2 id="su-other-starts">{t("setup.other_starts")}</h2>
						<AiProfile onDone={fromAi} />
						<button type="button" class={`su-alt${start === "blank" ? " on" : ""}`} aria-pressed={start === "blank"} onClick={() => w.choose(NO_PICKS, "blank")}>
							<Icon name="plus" size={18} />
							{t("setup.blank_page")}
						</button>
					</section>
				</ProfilePicker>
			) : (
				wait
			)}
		</>
	);
}

function PagesStep(props: BuildStep) {
	const { w } = props;
	const { data, wait } = useBuild(props);
	return (
		<>
			<h1>{t("setup.pages_title")}</h1>
			<p class="su-lead">{t("setup.pages_lead")}</p>
			{data ? <PagePicker data={data} picks={w.picks} onPick={(picks) => w.choose(picks, w.start)} /> : wait}
		</>
	);
}

/** What the extensions still need: those the picks use, then those turned on because the PC has them. */
type ToSet = { needed: PluginInfo[]; later: PluginInfo[] };

function SettingsStep({ list: { needed, later }, macos }: { list: ToSet; macos: boolean }) {
	useEffect(() => {
		const timer = window.setInterval(() => {
			void loadPlugins().catch(() => {});
		}, 3000);
		return () => window.clearInterval(timer);
	}, []);
	const all = [...needed, ...later];
	const [at, setAt] = useState(() => (all.find(lacks) ?? all[0])?.id);
	const p = all.find((x) => x.id === at) ?? all[0];
	const next = all.slice(all.indexOf(p) + 1).find(lacks);
	const names = (title: string, list: PluginInfo[]) =>
		list.length > 0 && (
			<section aria-label={title}>
				<h2>{title}</h2>
				<div class="su-picks">
					{list.map((x) => (
						<button
							type="button"
							key={x.id}
							class={`su-pick${lacks(x) ? "" : " on"}${x === p ? " shown" : ""}`}
							aria-pressed={x === p}
							data-todo={(lacks(x) && needed.includes(x)) || undefined}
							onClick={() => setAt(x.id)}>
							<Icon name={iconFor(x)} size={18} />
							<span class="su-pick-name">{nameOf(x, macos)}</span>
							<span class="su-pick-check">{!lacks(x) && <Icon name="check" size={14} />}</span>
						</button>
					))}
				</div>
			</section>
		);
	return (
		<>
			<h1>{t("setup.settings_title")}</h1>
			<p class="su-lead">{t("setup.settings_lead")}</p>
			<div class="su-setup">
				<div class="su-setup-list">
					{names(t("setup.want_setup"), needed)}
					{names(t("setup.settings_later"), later)}
				</div>
				{p && (
					<section class="su-app-config" key={p.id} aria-labelledby="su-setup-name">
						<header>
							<Icon name={iconFor(p)} size={26} />
							<h2 id="su-setup-name">{nameOf(p, macos)}</h2>
						</header>
						<AppConfig p={p} macos={macos} />
						{next && (
							<button type="button" class="btn su-setup-next" onClick={() => setAt(next.id)}>
								{t("setup.settings_next", { name: nameOf(next, macos) })}
								<Icon name="chevron-right" size={16} />
							</button>
						)}
					</section>
				)}
			</div>
		</>
	);
}

const DESK_PAGES = ["calm_home", "calm_music", "calm_day", "performance"];
/** What this setup put on the desktop, so that another choice takes its place. */
type Laid = { key: string; group: string | null; monitor: string | null };

function DesktopStep({ ctx, pick, setPick, laid, onReady }: { ctx: Ctx; pick: string | null; setPick: (pick: string) => void; laid: Laid; onReady: Ready }) {
	const { data, error, retry } = useCatalogue();
	useEffect(() => seatMonitors(), [monitors.value, deck.value]);
	const pages = deck.value?.pages ?? [];
	const aim = () => {
		const all = deck.value!.pages.map((p, i) => ({ i, m: monitorOf(p) })).filter(({ m }) => m);
		pageIndex.value = (all.find(({ m }) => m!.id === laid.monitor) ?? all.find(({ m }) => m!.primary) ?? all[0])?.i ?? 0;
	};
	useEffect(aim, [pages.map((p) => p.id).join()]);
	useEffect(() => () => void (pageIndex.value = 0), []);
	const loaded = useRef({ data, error });
	loaded.current = { data, error };
	const mine = pages.some((p) => p.target === "desktop" && p.widgets.some((w) => !laid.group || w.group !== laid.group));
	const chosen = pick ?? (mine ? "keep" : DESK_PAGES[0]);
	const items = DESK_PAGES.map((id) => data?.templates.find((x) => x.id === id)).filter((x): x is Template => !!x);
	const item = items.find((x) => x.id === chosen);
	onReady(async () => {
		const ready = chosen !== "keep" && chosen !== "empty";
		while (ready && !loaded.current.data && !loaded.current.error) await new Promise((done) => setTimeout(done, 100));
		const item = ready && loaded.current.data?.templates.find((x) => x.id === chosen);
		if (ready && !item) throw new Error(loaded.current.error || t("editor.catalogue_failed"));
		aim();
		const key = JSON.stringify([chosen, item && monitorOf(currentPage())?.id]);
		if (laid.key !== key) {
			const { group } = laid;
			if (group) mutate((d) => d.pages.forEach((p) => p.target === "desktop" && (p.widgets = p.widgets.filter((w) => w.group !== group))));
			Object.assign(laid, { key: "", group: null });
			if (item) laid.group = (await addFromCatalogue([item.id])).pages[0].id;
			laid.key = key;
			await saved();
		}
		await showDesktop(true);
	});
	return (
		<>
			<h1>{t("setup.desk_title")}</h1>
			<p class="su-lead">{t("setup.desk_lead")}</p>
			<div class="su-look su-desk">
				<div class="su-look-stage">
					<DeskPreview item={item} without={laid.group} />
					{monitors.value.length > 1 && (
						<div class="su-desk-map">
							<h2>{t("setup.desk_monitor")}</h2>
							<MonitorMap onPick={(m) => (laid.monitor = m.id)} />
						</div>
					)}
				</div>
				<div class="su-look-controls">
					{error && <CatalogueState error={error} retry={retry} />}
					<div class="su-styles" role="group" aria-label={t("setup.desk_title")}>
						{mine && <Choice on={chosen === "keep"} icon="check" title={t("setup.desk_keep")} hint={t("setup.desk_keep_hint")} onClick={() => setPick("keep")} />}
						{items.map((x) => (
							<Choice key={x.id} on={x === item} icon={x.icon} title={x.name} hint={x.description} onClick={() => setPick(x.id)} />
						))}
						{!mine && <Choice on={chosen === "empty"} icon="plus" title={t("setup.desk_empty")} hint={t("setup.desk_empty_hint")} onClick={() => setPick("empty")} />}
					</div>
					<p class="su-hint">{t("setup.desk_safe")}</p>
					{ctx.place === "desktop" && <Autostart ctx={ctx} />}
				</div>
			</div>
		</>
	);
}

async function showDesktop(on: boolean) {
	if (desktopOptions.value && desktopOptions.value.on !== on) desktopOptions.value = await api<DesktopOptions>("PUT", "/api/admin/desktop", { on });
}

const SHOWN_PAGES = ["calm_home", "calm_music", "calm_focus"];

function LookStep({ onReady, nav }: { onReady: Ready; nav: boolean }) {
	const { data } = useCatalogue();
	const [at, setAt] = useState(0);
	useEffect(() => {
		loadLooks();
		// The next step reads the deck from the server: the choice has to be there first.
		onReady(saved);
	}, []);
	const look = currentLook();
	const theme = deck.value?.theme;
	const pages = SHOWN_PAGES.map((id) => data?.templates.find((x) => x.id === id)).filter((x): x is Template => !!x);
	const group = (icon: string, title: string, children: ComponentChildren) => (
		<section class="su-look-group">
			<h2>
				<Icon name={icon} size={18} />
				{title}
			</h2>
			{children}
		</section>
	);
	return (
		<>
			<h1>{t("setup.look_title")}</h1>
			<p class="su-lead">{t("setup.look_lead")}</p>
			<div class="su-look">
				<div class="su-look-stage">
					{pages.length > 0 ? (
						<PageStage item={pages[at]} pages={pages} caption={false} />
					) : (
						<div class="cat-stage">
							<LookThumb look={look} big />
						</div>
					)}
					{pages.length > 1 && (
						<div class="segmented small su-look-pages" role="group" aria-label={t("editor.pages")}>
							{pages.map((p, i) => (
								<button type="button" key={p.id} class={i === at ? "on" : ""} aria-pressed={i === at} onClick={() => setAt(i)}>
									<Icon name={p.icon} size={16} />
									{p.name}
								</button>
							))}
						</div>
					)}
					<AiLook />
				</div>
				<div class="su-look-controls">
					<div class="su-looks" role="group" aria-label={t("settings.theme_look")}>
						{[undefined, ...(builtinLooks.value ?? []), ...savedLooks()].map((l) => {
							const on = (l?.id ?? "") === (look?.id ?? "");
							return (
								<button type="button" key={l?.id ?? ""} class={`look-opt${on ? " on" : ""}`} aria-pressed={on} onClick={() => applyLook(l)}>
									<LookThumb look={l} />
									<span class="look-name">{lookName(l)}</span>
								</button>
							);
						})}
					</div>
					{theme && (
						<>
							{nav && group("menu", t("access.rail"), <NavField value={theme} under={[look]} look={look} auto onChange={(patch) => mutate((x) => putNav(x.theme, patch))} />)}
							{group(
								"palette",
								t("setup.look_yours"),
								<>
									<ThemeField theme={theme} set={(next) => mutate((x) => (x.theme = next))} />
									<div class="su-look-accent">
										<span class="look-label">{t("settings.theme_color_accent")}</span>
										<ScreenAccent value={theme.accent} onChange={(c) => mutate((x) => (x.theme.accent = c))} />
									</div>
									<div class="su-look-accent">
										<span class="look-label">{t("settings.theme_color_editor")}</span>
										<EditorAccent theme={theme} />
									</div>
									<QuickLook />
									<button type="button" class="btn small ghost su-look-more" onClick={() => editLook(look)}>
										<Icon name="sliders" size={14} />
										{t("setup.look_more")}
									</button>
								</>
							)}
						</>
					)}
				</div>
			</div>
			<ThemeEditor />
		</>
	);
}

function HubPreview({ ctx, step }: { ctx: Ctx; step: Step }) {
	const s = ctx.view.settings;
	const lit = ctx.hubLit || !!ctx.seen;
	const tips: Partial<Record<Step, string>> = {
		profiles: t("setup.the_deck_you_pick_shows_here"),
		pages: t("setup.the_deck_you_pick_shows_here"),
		connect: ctx.mode === "cast" ? t("setup.once_the_page_shows_on_a") : ctx.mode && BROWSER.includes(ctx.mode) ? t("setup.seen_tip") : undefined,
	};
	return (
		<aside class="su-hub" aria-label={t("setup.screen_preview")}>
			<div class={`su-device${lit ? " lit" : ""}`}>
				<div class="su-screen">
					{lit ? (
						<iframe src="/" title={t("setup.screen_preview")} tabIndex={-1} aria-hidden="true" />
					) : (
						<span class="su-screen-empty">{t("setup.your_pages_will_show_up_here")}</span>
					)}
				</div>
			</div>
			<p class="su-device-state">
				<span class={`su-dot${lit ? " on" : ""}`} />
				{ctx.hubLit
					? s.casts.length > 1
						? t("setup.showing_on_n_screens", { n: s.casts.length })
						: t("setup.showing_on_ip", { ip: s.hub_ip })
					: ctx.seen
						? t("setup.open_on_ip", { ip: ctx.seen })
						: s.hub_ip
							? t("setup.device_selected_ip", { ip: s.hub_ip })
							: t("setup.no_screen_yet")}
			</p>
			{tips[step] && <p class="su-tip">{tips[step]}</p>}
		</aside>
	);
}

export function Setup() {
	const [view, setView] = useState<SettingsView | null>(null);
	const [index, setIndex] = useState(0);
	const [reached, setReached] = useState(0);
	const [hubLit, setHubLit] = useState(false);
	const [seen, setSeen] = useState<string | null>(null);
	const [mode, setMode] = useState<Mode | null>(null);
	const [wanted, setPlace] = useState(() => PLACES.find((p) => p === sessionStorage.getItem(PLACE_KEY)) ?? null);
	const [deskPick, setDeskPick] = useState<string | null>(null);
	const laid = useRef<Laid>({ key: "", group: null, monitor: null }).current;
	useDesktop();
	const [picks, setPicks] = useState(NO_PICKS);
	const [start, setStart] = useState<Start>(null);
	const [selections, setSelections] = useState<Record<string, boolean>>({});
	const [level, setLevel] = useState<Level | null>(null);
	const [autos, setAutos] = useState(true);
	// The theme of before the simple style, for whoever goes back to the complete one.
	const before = useRef<Deck["theme"] | null>(null);
	const settled = useRef(false);
	const preset = useRef(false);
	// Asked as soon as the setup opens: the search takes a few seconds, and the apps come a few steps later.
	const results = useDetection();
	const programs = usePrograms();
	const [apps, setApps] = useState<string[]>([]);
	const offered = useRef({ current: false }).current;
	const owned = useRef<Owned>({ current: false, ask: false, needs: [] }).current;
	const quiet = useRef(new Set<string>()).current;
	const turnedOn = useRef(new Set<string>()).current;
	const applied = useRef<Applied>({ current: "", picks: NO_PICKS, start: null }).current;
	const latest = useRef({ picks: NO_PICKS, selections: {} as Record<string, boolean> }).current;
	const syncing = useRef(Promise.resolve());
	const [catalogue, setCatalogue] = useState<CatalogueData | null>(null);
	const stale = useRef(false);
	const [asking, setAsking] = useState(false);
	const confirmed = useRef(false);
	/** The step to open once the question is answered. */
	const aim = useRef<Step | undefined>(undefined);
	const inSettings = useRef(new Set<string>()).current;
	useEffect(() => {
		confirmed.current = false;
	}, [picks, start]);
	const theme = deck.value?.theme;
	const chrome = editorColor(accentOf({ accent: theme?.accent ?? ACCENTS[0] }), asLook(theme?.look)?.editor) ?? theme?.accent ?? ACCENTS[0];
	useEffect(() => void (theme && applyAccent(chrome)), [chrome, !!theme]);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [linux, setLinux] = useState<LinuxDeps | null>(null);
	const [mac, setMac] = useState<MacPermissions | null>(null);
	const pending = useRef<(() => Promise<void>) | null>(null);
	const keys = useRef<{ grid: Grid; first: string } | null>(null);
	const rail = useRef<HTMLOListElement>(null);
	const onReady = (fn: () => Promise<void>) => (pending.current = fn);

	useEffect(() => {
		void api<LinuxDeps>("GET", "/api/admin/linux").then(setLinux, () => {});
		void api<MacPermissions>("GET", "/api/admin/macos/permissions").then(setMac, () => setMac({ macos: false }));
		void getSettings().then((v) => {
			setView(v);
			if (v.settings.onboarded) {
				setStart("keep");
				if (new URLSearchParams(location.search).get("step") === "apps") {
					setIndex(STEPS.indexOf("apps"));
					setReached(STEPS.indexOf("apps"));
				}
			}
			setHubLit(!!v.settings.hub_ip && v.settings.onboarded);
			if (v.settings.hub_ip || v.settings.casts.length) setMode("cast");
			else if (v.settings.clients.length || v.settings.others !== "none") setMode("phone");
		});
	}, []);
	useEffect(() => {
		if (STEPS[index] === "device" && !mode) setMode("phone");
	}, [index, mode]);
	const ready = view !== null;
	useEffect(() => loadLooks(), []);
	useEffect(() => {
		if (!view || !deck.value || settled.current) return;
		settled.current = true;
		if (view.settings.onboarded) return;
		// A setup reloaded halfway: the pages it made are the owner's by now.
		if (screenPages(deck.value)) {
			owned.current = true;
			setStart("keep");
		} else setLevel("full");
	}, [ready, !!deck.value]);
	const simple = builtinLooks.value?.find((x) => x.id === "minimal");
	useEffect(() => {
		if (!deck.value || !simple || !level) return;
		const theme = before.current;
		if (level === "simple") {
			before.current = structuredClone(deck.value.theme);
			applyLook(simple);
		} else if (theme) {
			before.current = null;
			// A theme picked since then stays.
			if (currentLook()?.id === simple.id) mutate((d) => (d.theme = theme));
		}
	}, [level, simple, !!deck.value]);
	useEffect(() => {
		rail.current?.querySelector('[aria-current="step"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
	}, [index, ready]);
	const deckOn = useRef(false);
	const finished = useRef(false);
	const leaving = useRef(() => {});
	useEffect(() => {
		const run = () => leaving.current();
		window.addEventListener("pagehide", run);
		return () => window.removeEventListener("pagehide", run);
	}, []);
	void lang.value;
	document.title = t("setup.welcome_to_dashhub");
	useEffect(() => {
		if (preset.current || !view || !results || !programs || !plugins.value.length) return;
		preset.current = true;
		const ticked = Object.entries(results).filter(
			([id, { suggested }]) =>
				// Running the setup again only adds: what was already in use stays on.
				suggested !== null && (suggested || !(view.settings.onboarded || owned.current)) && latest.selections[id] === undefined && plugins.value.some((p) => p.id === id && !p.load_error)
		);
		// Turned on without being asked for, so its setup waits until a pick needs it.
		for (const [id] of ticked) quiet.add(id);
		latest.selections = { ...Object.fromEntries(ticked.map(([id, { suggested }]) => [id, !!suggested])), ...latest.selections };
		setSelections(latest.selections);
		const had = view.settings.apps ?? [];
		const isNew = new Set(ticked.filter(([id, { suggested }]) => suggested && !enabledPlugins.peek().has(id)).map(([id]) => id));
		const found = programs.filter((p, i) => p.known && (p.plugin && results[p.plugin] ? (had.length ? isNew.has(p.plugin) : results[p.plugin].suggested) : !had.length && i < FIRST_PICKS));
		setApps((picked) => [...new Set([...had, ...found.map((p) => p.path), ...picked])]);
	}, [view, results, programs, plugins.value]);
	if (!view || !mac) return <Boot text={t("editor.loading")} />;

	if (view.settings.onboarded && mac.macos && new URLSearchParams(location.search).get("step") === "macos") {
		return (
			<div class="ed su">
				<main class="su-main">
					<div class="su-step">
						<MacStep status={mac} setStatus={setMac} />
					</div>
					<footer class="su-foot">
						<button
							class="btn primary"
							type="button"
							onClick={() => {
								location.href = "/edit";
							}}>
							{t("setup.open_the_editor")}
						</button>
					</footer>
				</main>
			</div>
		);
	}
	const step = STEPS[index];
	const showLinux = !!linux?.linux && (linux.missing.length > 0 || linux.ok !== undefined);
	const mine = view.settings.onboarded || owned.current;
	const { clients, casts, others } = view.settings;
	const now = desktopOptions.value;
	const place: Place | null = !now || problem.value || !monitors.value.length ? null : (wanted ?? (!now.on ? "screens" : clients.length || casts.length || others !== "none" || deck.value?.streamdeck ? "both" : "desktop"));
	const screens = place !== "desktop";
	const toSet = (): ToSet => {
		const { selections } = latest;
		const wanted = [...chosenApps({ selections, quiet }), ...needsOf(latest.picks, catalogue), ...owned.needs];
		const missing = (ids: string[]) => needsSetup(ids, mac.macos).filter((p) => lacks(p) || inSettings.has(p.id));
		return { needed: missing(wanted), later: missing([...quiet].filter((id) => selections[id] && !wanted.includes(id))) };
	};
	const needsSettings = () => {
		const { needed, later } = toSet();
		return needed.length > 0 || (screens && level !== "simple" && later.length > 0);
	};
	const settings = toSet();
	// What gets filled in stays on the page.
	if (step === "settings") for (const p of [...settings.needed, ...settings.later]) inSettings.add(p.id);
	// Pages kept as they are leave nothing to add to.
	const stepsFor = (start: ReturnType<typeof effectiveStart>) =>
		STEPS.filter((s) => (screens || !SCREENS_ONLY.includes(s)) && (s !== "desktop" || (place && place !== "screens")) && (s !== "linux" || showLinux) && (s !== "macos" || mac.macos) && (s !== "pages" || !mine || start !== "keep") && (level !== "simple" || !BUILDS.includes(s)) && (s !== "settings" || step === s || needsSettings()));
	const visibleSteps = stepsFor(effectiveStart({ picks, start }));
	const onScreen = hubLit || !!seen;
	const preview = onScreen && step !== "settings" && step !== "desktop";
	const setPlugin = (id: string, enabled: boolean) => api("PUT", `/api/admin/plugin/${id}`, { enabled });
	// Turned on for a pick, and used neither by the pages already built nor by the owner's own choice.
	const unneeded = () => {
		const built = needsOf({ packs: [], pages: applied.current ? JSON.parse(applied.current)[1] : [] }, catalogue);
		return [...turnedOn].filter((id) => latest.selections[id] !== true && !built.includes(id) && !owned.needs.includes(id));
	};
	// One change at a time, each worked out from the picks of that moment: the requests of quick clicks would cross.
	const sync = () =>
		(syncing.current = syncing.current
			.then(async () => {
				await loadPlugins();
				const needs = needsOf(latest.picks, catalogue);
				// Left off because the PC doesn't have it: a pick that uses it says otherwise.
				for (const id of needs) if (quiet.has(id) && latest.selections[id] === false) delete latest.selections[id];
				const on = needs.filter((id) => !enabledPlugins.peek().has(id) && latest.selections[id] !== false);
				const off = unneeded().filter((id) => !needs.includes(id));
				if (!on.length && !off.length) return;
				for (const id of on) turnedOn.add(id);
				await Promise.all([...on.map((id) => setPlugin(id, true)), ...off.map((id) => setPlugin(id, false).then(() => turnedOn.delete(id)))]);
				await loadPlugins();
			})
			.catch(() => {}));
	// What the picks turned on counts as a match: the cards would change places under the pointer when coming back.
	const learn = (data: CatalogueData) => {
		const again = stale.current;
		stale.current = false;
		setCatalogue((old) => ({ ...data, profiles: data.profiles.map((p) => ({ ...p, match: (!again && old?.profiles.find((x) => x.id === p.id)?.match) || p.match })) }));
	};
	const choose = (picks: Picks, start: Start) => {
		latest.picks = picks;
		setPicks(picks);
		setStart(start);
		void sync();
	};
	const release = () => {
		const start = applied.current ? applied.start : mine ? ("keep" as const) : null;
		if (BUILDS.includes(step)) choose(applied.picks, start);
		return effectiveStart({ picks: applied.picks, start });
	};
	leaving.current = () => {
		if (finished.current || !BUILDS.includes(step)) return;
		for (const id of unneeded()) {
			void fetch(`/api/admin/plugin/${id}`, {
				method: "PUT",
				keepalive: true,
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ enabled: false }),
			});
		}
	};
	const go = (s: Step) => {
		if (STEPS.indexOf(s) > index) release();
		setError(null);
		pending.current = null;
		setIndex(STEPS.indexOf(s));
	};
	const pickMode = (m: Mode) => {
		setMode(m);
		const on = m === "deck";
		if (on === deckOn.current || (on && enabledPlugins.peek().has("streamdeck"))) return;
		deckOn.current = on;
		void api("PUT", "/api/admin/plugin/streamdeck", { enabled: on }).then(loadPlugins);
	};
	const pickPlace = (p: Place) => {
		setPlace(p);
		// The setup can be loaded again halfway.
		sessionStorage.setItem(PLACE_KEY, p);
		if (p === "desktop" && mode === "deck") pickMode("phone");
	};
	const ctx: Ctx = { view, setView, hubLit, setHubLit, seen, setSeen, mode, setMode: pickMode, place, setPlace: pickPlace, macos: mac.macos };
	const wants: Wants = {
		picks,
		start,
		choose,
		sync,
		refresh: () => (stale.current = true),
		applied,
		results,
		programs,
		apps,
		setApps,
		offered,
		owned,
		quiet,
		autos,
		setAutos,
		selections,
		setSelection: (id, on) => {
			quiet.delete(id);
			latest.selections = { ...latest.selections, [id]: on };
			setSelections(latest.selections);
		},
	};
	const starts = effectiveStart(wants);
	const finish = async (keep: boolean) => {
		setBusy(true);
		setError(null);
		try {
			if (keep && pending.current) await pending.current();
			pending.current = null;
			await syncing.current;
			if (place) await showDesktop(place !== "screens");
			let d = deck.value;
			if (!view.settings.onboarded && starts !== "blank" && d && !screenPages(d)) {
				await build(FIRST_PROFILE[level ?? "full"], [], autos);
				d = deck.value!;
			}
			const grid = screens && mode === "deck" ? keys.current?.grid : null;
			if (d && grid && !d.pages.some((p) => p.target === "streamdeck")) {
				const first = keys.current!.first;
				const made = first ? await api<{ page: Deck["pages"][number] }>("POST", "/api/admin/streamdeck/presets", { id: first, grid }).catch(() => null) : null;
				d = {
					...d,
					streamdeck: { ...grid, brightness: 70 },
					pages: [
						...d.pages,
						made
							? { ...made.page, id: uid() }
							: { id: uid(), name: t("editor.page_n", { n: 1 }), icon: "grid", cols: grid.cols, rows: gridRows(grid), widgets: [], target: "streamdeck" },
					],
				};
				await api("PUT", "/api/admin/deck", { ...parted(d), rev: null });
				deck.value = d;
			}
			const query = [!screens ? "surface=desktop" : mode === "deck" && "surface=streamdeck", screens && !view.settings.onboarded && "tour=start"].filter(Boolean).join("&");
			const editor = `/edit${query && `?${query}`}`;
			const v = await saveSettings({ onboarded: true });
			finished.current = true;
			sessionStorage.removeItem(PLACE_KEY);
			if (v.restart || view.restart) await restartAndOpen(editor);
			else location.href = editor;
		} catch (e) {
			setError((e as Error).message);
			setBusy(false);
		}
	};
	// The simple style asks for nothing more than the apps: its pages are made once they are known.
	const makes = screens && level === "simple" && step === "apps";
	const next = async (keep: boolean, to?: Step) => {
		aim.current = to;
		if (keep && (makes || (BUILDS.includes(step) && starts !== "keep")) && mine && (!applied.current || owned.ask) && !confirmed.current) return setAsking(true);
		setBusy(true);
		setError(null);
		try {
			let after: ReturnType<typeof effectiveStart> = starts;
			if (keep && pending.current) await pending.current();
			else if (BUILDS.includes(step)) after = release();
			// Skipped, the desktop stays as it was.
			else if (step === "desktop" && !now!.on) setPlace("screens");
			pending.current = null;
			const choice = JSON.stringify(["simple", makes && (await getSettings()).settings.apps, makes && [...enabledPlugins.peek()].sort(), autos]);
			if (makes && (keep || !mine)) {
				if (applied.current !== choice) {
					await build(FIRST_PROFILE.simple, [], autos);
					Object.assign(applied, { current: choice, picks: NO_PICKS, start: null });
					owned.ask = false;
				}
				await saved();
			}
			const steps = stepsFor(after);
			const nextIndex = STEPS.indexOf(to && steps.includes(to) ? to : steps[steps.indexOf(step) + 1]);
			setIndex(nextIndex);
			setReached(Math.max(reached, nextIndex));
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const last = step === visibleSteps[visibleSteps.length - 1];
	const todo = step === "settings" ? settings.needed.filter(lacks).length : 0;
	// Leaving before the search ends would lose what it finds.
	const searching = step === "apps" && !(results && programs);
	return (
		<div class={`ed su${preview ? "" : " no-hub"}`}>
			<nav class="su-rail" aria-label={t("setup.steps")}>
				<div class="su-brand">
					<Logo size={30} intro />
					DashHub
				</div>
				<ol ref={rail}>
					{visibleSteps.map((s, n) => {
						const i = STEPS.indexOf(s);
						return (
							<li key={s}>
								<button
									type="button"
									class={`su-stepbtn${i === index ? " on" : ""}`}
									aria-current={i === index ? "step" : undefined}
									disabled={busy || (i > reached && visibleSteps[n - 1] !== step) || (i > index && searching)}
									onClick={() => (i > index ? void next(true, s) : go(s))}>
									<span class="su-num">{i < index ? <Icon name="check" size={14} /> : n + 1}</span>
									{t(LABELS[s])}
								</button>
							</li>
						);
					})}
				</ol>
				<a class="btn ghost su-help" href="https://discord.gg/M5Wr5Np6JK" target="_blank" rel="noreferrer" title={t("setup.help_on_discord")}>
					<Icon name="discord" size={16} />
					<span>{t("setup.help_on_discord")}</span>
				</a>
				{!last && (
					<button
						type="button"
						class="btn ghost su-skipall"
						disabled={busy}
						onClick={() => {
							const end = step !== "desktop" && visibleSteps.includes("desktop") ? "desktop" : visibleSteps[visibleSteps.length - 1];
							if (step === "desktop" && !now!.on) setPlace("screens");
							go(end);
							setReached(STEPS.indexOf(end));
						}}>
						{t("setup.skip_setup")}
					</button>
				)}
			</nav>

			<main class="su-main">
				<div class="su-step" key={`${step}-${lang.value}`} inert={busy}>
					{step === "welcome" && <Welcome ctx={ctx} />}
					{step === "style" && <StyleStep w={wants} level={level} setLevel={setLevel} />}
					{step === "linux" && linux && <LinuxStep deps={linux} setDeps={setLinux} />}
					{step === "macos" && mac.macos && <MacStep status={mac} setStatus={setMac} />}
					{step === "device" && <DeviceStep ctx={ctx} />}
					{step === "apps" && <AppsStep ctx={ctx} w={wants} onReady={onReady} />}
					{step === "profiles" && <ProfilesStep ctx={ctx} w={wants} known={catalogue} onReady={onReady} onData={learn} />}
					{step === "pages" && <PagesStep ctx={ctx} w={wants} known={catalogue} onReady={onReady} onData={learn} />}
					{step === "settings" && <SettingsStep list={settings} macos={mac.macos} />}
					{step === "look" && <LookStep onReady={onReady} nav={screens} />}
					{step === "desktop" && place && <DesktopStep ctx={ctx} pick={deskPick} setPick={setDeskPick} laid={laid} onReady={onReady} />}
					{step === "connect" && <Connect ctx={ctx} onReady={onReady} onGrid={(grid, first) => (keys.current = { grid, first })} />}
				</div>
				<footer class="su-foot">
					{BUILDS.includes(step) ? (
						<span class={`su-count su-picked${starts === "catalogue" ? " on" : ""}`} role="status">
							<Icon name={starts === "keep" ? "grid" : starts === "blank" ? "plus" : "layers"} size={16} />
							{starts === "catalogue"
								? picksLine(picks, catalogue)
								: starts === "blank"
									? t("setup.starts_blank")
									: mine
										? t("setup.starts_keep")
										: t("setup.want_none")}
						</span>
					) : (
						<span class="su-count">{t("setup.step_n_of_total", { n: visibleSteps.indexOf(step) + 1, total: visibleSteps.length })}</span>
					)}
					{todo > 0 && (
						<button type="button" class="su-todo" onClick={() => {
								const first = document.querySelector<HTMLElement>("[data-todo]");
								first?.click();
								first?.scrollIntoView({ behavior: glide(), block: "nearest" });
							}}>
							<Icon name="settings" size={16} />
							{t(todo === 1 ? "setup.settings_to_do_one" : "setup.settings_to_do_n", { n: todo })}
						</button>
					)}
					{error && (
						<span class="su-error" role="alert">
							{error}
						</span>
					)}
					{step !== "welcome" && !last && (
						<button type="button" class="btn su-next" disabled={busy} onClick={() => void next(false)}>
							{t("setup.skip")}
						</button>
					)}
					{last ? (
						<button type="button" class={`btn${onScreen || mode === "deck" || !screens ? " primary" : ""}`} disabled={busy} onClick={() => void finish(true)}>
							{busy ? t("setup.opening") : t("setup.open_the_editor")}
							<Icon name="chevron-right" size={16} />
						</button>
					) : (
						<button type="button" class={`btn su-next${step === "device" && !mode ? "" : " primary"}`} disabled={busy || searching} onClick={() => void next(true)}>
							{step === "welcome" ? t("setup.get_started") : t("hub.continue")}
							<Icon name="chevron-right" size={16} />
						</button>
					)}
				</footer>
			</main>

			{preview && <HubPreview ctx={ctx} step={step} />}
			{asking && (
				<Modal
					title={t("setup.replace_title")}
					onClose={() => setAsking(false)}
					footer={
						<>
							<button type="button" class="btn ghost" onClick={() => setAsking(false)}>
								{t("setup.cancel")}
							</button>
							<button
								type="button"
								class="btn primary"
								onClick={() => {
									confirmed.current = true;
									setAsking(false);
									void next(true, aim.current);
								}}>
								{t("setup.replace_confirm")}
							</button>
						</>
					}>
					<p class="su-hint su-replace">{t(starts === "blank" ? "setup.replace_copy_blank" : "setup.replace_copy")}</p>
				</Modal>
			)}
			<Toast />
		</div>
	);
}
