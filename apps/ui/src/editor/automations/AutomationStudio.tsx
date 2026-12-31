import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, deck, editingServer, say, type PluginInfo, type Sequence } from "../../core/store";
import { Apis } from "./Apis";
import { studioJump } from "../CommandPalette";
import { reopen } from "../settings/Settings";
import { ago } from "../fields/time";
import { onServer } from "../machines";
import { dialog, mutate, saving, uid } from "../model";
import { ProfilesBody } from "../profiles/Profiles";
import { AutomationsTab, begin, Empty, guide, list, save, tplName, type Activity } from "./Automations";
import { Sequences } from "./Sequences";
import { blocking, CATEGORIES, TEMPLATES, usesOf, type Category, type Template } from "./templates";
import type { Automation, Trigger } from "./Triggers";
import { RadioBar, Toast } from "../ui";
import { usePolling } from "../usePolling";
import { Webhooks } from "./Webhooks";
import { WidgetSetup } from "../extensions/WidgetSetup";

type Tab = "automations" | "sequences" | "apis" | "webhooks" | "profiles" | "templates" | "history";

export const studioStart: { tab: Tab } = { tab: "automations" };

/** Creates an automation with this trigger and opens it in the guide. */
export function automate(trigger: Trigger) {
	studioJump.value = { tab: "automations", id: begin(trigger), guided: { vision: trigger.kind === "vision" } };
	reopen("automations");
}

function useActivity() {
	const [activity, setActivity] = useState<Activity>({ runs: [], running: [] });
	const load = () =>
		api<Activity>("GET", "/api/admin/automations/activity")
			.then(setActivity)
			.catch(() => {});
	usePolling(load, 3000);
	return { activity, reload: load };
}

const fold = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase(locale());

function TemplateCard({ tpl, uses, onUse, onSetup }: { tpl: Template; uses: PluginInfo[]; onUse: () => void; onSetup: (p: PluginInfo) => void }) {
	const blocked = blocking(uses);
	const first = blocked[0];
	const installed = first && !!first.actions;
	return (
		<li class={`tpl${first ? " blocked" : ""}`}>
			<div class="tpl-body">
				<div class="tpl-top">
					<span class="tpl-icon" aria-hidden="true">
						<Icon name={tpl.icon} size={18} />
					</span>
					<span class="tpl-kind">
						<Icon name={tpl.kind === "automation" ? "bolt" : "play"} size={12} />
						{t(tpl.kind === "automation" ? "automate.kind_label_automation" : "automate.kind_label_sequence")}
					</span>
				</div>
				<h4>{tplName(tpl)}</h4>
				<p>{t(`automate.tpl_${tpl.id}_desc`)}</p>
			</div>
			{uses.length > 0 && (
				<ul class="tpl-uses" role="list">
					{uses.map((p) => {
						const off = blocked.includes(p);
						return (
							<li
								key={p.id}
								class={`tpl-ext${off ? " off" : ""}`}
								title={off ? t(p.enabled ? "automate.ext_needs_setup" : "automate.ext_off", { name: p.name }) : undefined}>
								<Icon name={p.icon || "puzzle"} size={12} />
								{off ? t("automate.needs", { names: p.name }) : p.name}
							</li>
						);
					})}
				</ul>
			)}
			<div class="tpl-foot">
				{!first ? (
					<button type="button" class="btn small" onClick={onUse}>
						<Icon name="plus" size={14} />
						{t("automate.use_this_template")}
					</button>
				) : installed ? (
					<button type="button" class="btn small" onClick={() => onSetup(first)}>
						<Icon name={first.enabled ? "settings" : "power"} size={14} />
						{t(first.enabled ? "automate.set_up_name" : "automate.turn_on_name", { name: first.name })}
					</button>
				) : (
					<button type="button" class="btn small" onClick={() => (dialog.value = "plugins")}>
						<Icon name="store" size={14} />
						{t("automate.get_the_extension")}
					</button>
				)}
			</div>
		</li>
	);
}

function Templates({ onUse }: { onUse: (tpl: Template) => void }) {
	const [only, setOnly] = useState<"all" | Template["kind"]>("all");
	const [query, setQuery] = useState("");
	const [cat, setCat] = useState<"all" | Category>("all");
	const [setup, setSetup] = useState<PluginInfo>();
	const words = fold(query).split(/\s+/).filter(Boolean);
	const all = TEMPLATES.map((tpl) => ({ tpl, uses: usesOf(tpl) }));
	const pool = all.filter(({ tpl, uses }) => {
		if (only !== "all" && tpl.kind !== only) return false;
		const text = fold(`${tplName(tpl)} ${t(`automate.tpl_${tpl.id}_desc`)} ${t(`automate.tpl_group_${tpl.cat}`)} ${uses.map((p) => p.name).join(" ")}`);
		return words.every((w) => text.includes(w));
	});
	const count = (c: Category) => pool.filter((x) => x.tpl.cat === c).length;
	const shown = pool.filter((x) => cat === "all" || x.tpl.cat === cat);
	const sections = CATEGORIES.filter((c) => cat === "all" || c.id === cat)
		.map((c) => ({ ...c, items: shown.filter((x) => x.tpl.cat === c.id).sort((a, b) => Math.sign(blocking(a.uses).length) - Math.sign(blocking(b.uses).length)) }))
		.filter((s) => s.items.length);
	return (
		<div class="studio-page tpl-page">
			<header class="studio-page-head">
				<div>
					<h2>{t("automate.templates")}</h2>
					<p>{t("automate.templates_intro")}</p>
				</div>
				<p class="tpl-count" role="status">
					{shown.length === TEMPLATES.length
						? t("automate.n_templates", { n: TEMPLATES.length })
						: t("automate.n_of_total", { n: shown.length, total: TEMPLATES.length })}
				</p>
			</header>
			<div class="tpl-tools">
				<div class="tpl-search" role="search">
					<Icon name="search" size={16} />
					<input
						type="search"
						value={query}
						spellcheck={false}
						autoComplete="off"
						aria-label={t("automate.search_templates")}
						placeholder={t("automate.search_templates")}
						onInput={(e) => setQuery(e.currentTarget.value)}
					/>
				</div>
				<RadioBar
					small
					label={t("automate.templates")}
					value={only}
					options={[
						{ value: "all", label: t("automate.show_all") },
						{ value: "automation", label: t("automate.show_automation") },
						{ value: "sequence", label: t("automate.show_sequence") },
					]}
					onChange={setOnly}
				/>
			</div>
			<div class="chips tpl-cats" role="group" aria-label={t("automate.template_category")}>
				<button type="button" class={`chip${cat === "all" ? " on" : ""}`} aria-pressed={cat === "all"} onClick={() => setCat("all")}>
					{t("automate.show_all")}
					<span class="chip-sub">{pool.length}</span>
				</button>
				{CATEGORIES.map((c) => (
					<button type="button" key={c.id} class={`chip${cat === c.id ? " on" : ""}`} aria-pressed={cat === c.id} disabled={!count(c.id)} onClick={() => setCat(c.id)}>
						<Icon name={c.icon} size={14} />
						{t(`automate.tpl_group_${c.id}`)}
						<span class="chip-sub">{count(c.id)}</span>
					</button>
				))}
			</div>
			{!sections.length && (
				<div class="tpl-none">
					<p class="hint">{t("automate.no_matching_templates")}</p>
					<button
						type="button"
						class="btn small"
						onClick={() => {
							setQuery("");
							setCat("all");
							setOnly("all");
						}}>
						<Icon name="refresh" size={14} />
						{t("automate.show_all_templates")}
					</button>
				</div>
			)}
			{sections.map((s) => (
				<section key={s.id} class="tpl-section" aria-labelledby={`tpl-${s.id}`}>
					<h3 id={`tpl-${s.id}`}>
						<Icon name={s.icon} size={16} />
						{t(`automate.tpl_group_${s.id}`)}
						<span>{s.items.length}</span>
					</h3>
					<ul class="tpl-grid" role="list">
						{s.items.map(({ tpl, uses }) => (
							<TemplateCard key={tpl.id} tpl={tpl} uses={uses} onUse={() => onUse(tpl)} onSetup={setSetup} />
						))}
					</ul>
				</section>
			))}
			{setup && <WidgetSetup plugin={setup} type="" close={() => setSetup(undefined)} done={() => say(t("automate.ext_ready", { name: setup.name }))} />}
		</div>
	);
}

function ActivityTab({ activity, onOpen }: { activity: Activity; onOpen: (id: string) => void }) {
	if (!activity.runs.length) return <Empty icon="pulse" title={t("automate.nothing_ran_yet")} text={t("automate.activity_intro")} />;
	return (
		<div class="studio-page">
			<header class="studio-page-head">
				<div>
					<h2>{t("automate.history")}</h2>
					<p>{t("automate.activity_intro")}</p>
				</div>
			</header>
			<ol class="runs">
				{activity.runs.map((r, i) => (
					<li key={`${r.at}-${i}`} class={`run${r.errors.length ? " bad" : ""}`}>
						<span class={`dot ${r.errors.length ? "bad" : "on"}`} />
						<button type="button" class="run-name" onClick={() => onOpen(r.id)}>
							{list().find((a) => a.id === r.id)?.name ?? r.name}
						</button>
						<span class="run-meta">
							{t(r.source === "manual" ? "automate.run_by_hand" : "automate.run_by_trigger")} · {(r.times ?? 0) > 1 && `${t("logic.n_rounds", { n: r.times! })} · `}
							{r.ms < 1000 ? `${r.ms} ms` : `${(r.ms / 1000).toFixed(1)} s`}
						</span>
						<time class="run-time" dateTime={new Date(r.at * 1000).toISOString()} title={new Date(r.at * 1000).toLocaleString(locale())}>
							{ago(r.at)}
						</time>
						{r.errors.length > 0 && <p class="run-error">{r.errors.join(" · ")}</p>}
					</li>
				))}
			</ol>
		</div>
	);
}

export function AutomationStudio({ onClose }: { onClose: () => void }) {
	const [jump] = useState(() => {
		const j = studioJump.peek();
		studioJump.value = null;
		if (j?.guided) guide.value = { id: j.id, step: 1, ...j.guided };
		return j;
	});
	const [tab, setTab] = useState<Tab>(() => {
		const first = (jump?.tab as Tab | undefined) ?? studioStart.tab;
		studioStart.tab = "automations";
		return first;
	});
	const [pick, setPick] = useState<string | undefined>(jump?.id);
	const { activity, reload } = useActivity();
	useEffect(() => {
		history.replaceState(null, "", "#automations");
		return () => history.replaceState(null, "", location.pathname + location.search);
	}, []);
	useEffect(() => () => void (guide.value = null), []);
	const go = (next: Tab, id?: string) => {
		guide.value = null;
		setTab(next);
		setPick(id);
	};
	const use = (tpl: Template) => {
		const { actions, ...rest } = tpl.make();
		const name = tplName(tpl);
		if (tpl.kind === "sequence") {
			const s: Sequence = { id: uid(), name, actions };
			mutate((d) => (d.sequences = [...(d.sequences ?? []), s]));
			go("sequences", s.id);
			say(t("automate.sequence_added"));
		} else {
			const a = { id: uid(), name, enabled: false, review: true, trigger: { kind: "time" }, ...rest, actions } as Automation;
			save([...list(), a]);
			go("automations", a.id);
			say(t("automate.automation_added_paused"));
		}
	};
	const failed = activity.runs.filter((r) => r.errors.length && Date.now() / 1000 - r.at < 86400).length;
	const tabs: { id: Tab; icon: string; label: string; count?: number; alert?: boolean }[] = [
		{ id: "automations", icon: "bolt", label: "automate.tab_automations", count: list().length },
		{ id: "sequences", icon: "play", label: "automate.tab_sequences", count: deck.value?.sequences?.length ?? 0 },
		{ id: "apis", icon: "api", label: "automate.tab_apis", count: deck.value?.apis?.length ?? 0 },
		...(editingServer ? [] : [{ id: "webhooks" as Tab, icon: "send", label: "automate.tab_webhooks" }]),
		{ id: "profiles", icon: "layers", label: "profiles.profiles", count: deck.value?.profiles?.length ?? 0 },
		{ id: "templates", icon: "sparkle", label: "automate.tab_templates" },
		{ id: "history", icon: "pulse", label: "automate.tab_history", alert: failed > 0 },
	];
	const status = { saved: t("editor.saved"), saving: t("editor.saving"), error: t("editor.not_saved") }[saving.value];
	return (
		<div class="studio">
			<header class="studio-top">
				<button type="button" class="btn ghost" onClick={onClose}>
					<Icon name="chevron-left" size={16} />
					{t("automate.back_to_the_editor")}
				</button>
				<h1 class="studio-title">
					<Icon name="bolt" size={18} />
					{t("automate.studio_title")}
				</h1>
				<span class={`save ${saving.value}`}>
					<span class="save-dot" />
					{status}
				</span>
			</header>
			<nav class="studio-nav" aria-label={t("automate.studio_title")}>
				{tabs.map((x) => (
					<button
						type="button"
						key={x.id}
						data-tab={x.id}
						class={`studio-tab${tab === x.id ? " on" : ""}`}
						aria-current={tab === x.id ? "page" : undefined}
						onClick={() => go(x.id)}>
						<Icon name={x.icon} size={18} />
						<span>{t(x.label)}</span>
						{x.count ? <span class="studio-count">{x.count}</span> : null}
						{x.alert && <span class="dot bad" title={t("automate.n_failed_today", { n: failed })} />}
					</button>
				))}
				<p class="studio-note">
					<Icon name={onServer() ? "cloud" : "cpu"} size={14} />
					{t(onServer() ? "automate.runs_on_server" : "automate.runs_in_the_background")}
				</p>
			</nav>
			<main class="studio-main">
				{tab === "automations" && <AutomationsTab activity={activity} reload={reload} pick={pick} setPick={setPick} onTemplate={use} onTemplates={() => go("templates")} />}
				{tab === "sequences" && (
					<Sequences
						pick={pick}
						setPick={setPick}
						onOpen={(id) => go("automations", id)}
						onTemplates={() => go("templates")}
						onAutomate={(actions) => {
							go("automations");
							guide.value = { step: 0, actions };
						}}
					/>
				)}
				{tab === "apis" && <Apis pick={pick} setPick={setPick} />}
				{tab === "webhooks" && <Webhooks />}
				{tab === "profiles" && (
					<div class="studio-page studio-profiles">
						<ProfilesBody start={pick} onOpen={go} />
					</div>
				)}
				{tab === "templates" && <Templates onUse={use} />}
				{tab === "history" && <ActivityTab activity={activity} onOpen={(id) => go("automations", id)} />}
			</main>
			<Toast />
		</div>
	);
}
