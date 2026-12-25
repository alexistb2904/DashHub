import { useEffect, useId, useRef, useState } from "preact/hooks";
import { clockTime, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { appName, STATE_HOLD, type Profile, type Trigger } from "../core/profiles";
import { allWidgets } from "../core/registry";
import { actionMeta, api, deck, deckRev, editingServer, hosting, pageIndex, plugins, say, state, type Action, type Deck, type Widget } from "../core/store";
import { DayChips, Fields, TimeSelect } from "./Fields";
import { CondList } from "./Logic";
import { addFromCatalogue, Catalogue, CatalogueGhost, CatalogueState, useAdding, useCatalogue } from "./Catalogue";
import { autoLine } from "./machines";
import { dialog, machineOptions, mutate, tilesOf, uid } from "./model";
import { Modal, Select, Switch } from "./ui";

type Preview = {
	name: string;
	pages: { name: string; widgets: number }[];
	sequences: string[];
	automations: number;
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

function* walk(list?: Action[]): Generator<Action> {
	for (const a of list ?? []) {
		if (!a || typeof a !== "object") continue;
		yield a;
		for (const key of ["then", "else", "actions"]) yield* walk(a[key]);
		for (const branch of a.branches ?? []) yield* walk(branch?.then);
		for (const button of a.buttons ?? []) yield* walk(button?.actions);
	}
}

function pending(d: Deck, p: Profile) {
	const widgets = d.pages.filter((x) => p.pages.includes(x.id)).flatMap(tilesOf);
	const actions = widgets.flatMap((w) => [...walk(w.actions), ...walk(w.holdActions), ...walk(w.doubleActions), ...walk(w.leftActions), ...walk(w.rightActions)]);
	const called = new Set<string>();
	for (let i = 0; i < actions.length; i++) {
		const a = actions[i];
		const seq = a.do === "flow.call" && !called.has(a.sequence) && d.sequences?.find((s) => s.id === a.sequence);
		if (seq) {
			called.add(seq.id);
			actions.push(...walk(seq.actions));
		}
	}
	const read = JSON.stringify(widgets);
	const apis = (d.apis ?? []).filter((x) => x.review && read.includes(`api.${x.name}`));
	return { widgets: widgets.filter((w) => w.review), actions: actions.filter((a) => a.review), apis };
}

const readable = (id: string) => {
	const text = (id.split(".").pop() ?? id).replace(/[_-]+/g, " ").trim();
	return text.charAt(0).toUpperCase() + text.slice(1);
};

function Review({ p }: { p: Profile }) {
	const { widgets, actions, apis } = pending(deck.value!, p);
	const label = (w: Widget) => w.label || allWidgets().find((m) => m.type === w.type)?.label || w.type;
	const names = [...new Set([...widgets.map(label), ...actions.map((a) => actionMeta.value.get(a.do)?.label ?? readable(a.do)), ...apis.map((x) => `api.${x.name}`)])];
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
			const rest = pending(d, own);
			if (!rest.widgets.length && !rest.actions.length && !rest.apis.length) delete own.review;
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
const TRIGGERS: [Mode, string, string][] = [
	["manual", "profiles.trigger_manual", "user"],
	["hours", "profiles.trigger_hours", "clock"],
	["state", "profiles.trigger_state", "pulse"],
	["foreground", "profiles.trigger_foreground", "window"],
	["launch", "profiles.trigger_launch", "rocket"],
	["fullscreen", "profiles.trigger_fullscreen", "monitor"],
	["any", "profiles.trigger_any", "gamepad"],
];
const TRIGGER_HINTS = {
	foreground: "profiles.trigger_foreground_hint",
	fullscreen: "profiles.trigger_fullscreen_hint",
	launch: "profiles.trigger_launch_hint",
	manual: "profiles.trigger_manual_hint",
	any: "profiles.trigger_any_hint",
	hours: "profiles.trigger_hours_hint",
	state: "profiles.trigger_state_hint",
};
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

const pagesLine = (p: Profile) => t(p.pages.length === 1 ? "profiles.one_page" : "profiles.n_pages", { n: p.pages.length });

type DetailProps = { p: Profile; first: boolean; last: boolean; onMove: (by: number) => void; onChange: (p: Profile) => void; onRemove: () => void };

function Detail({ p, first, last, onMove, onChange, onRemove }: DetailProps) {
	const pages = deck.value!.pages.filter((x) => x.target !== "streamdeck");
	const [confirm, setConfirm] = useState(false);
	const mode = modeOf(p);
	const machines = machineOptions();
	const defaultId = useId();
	const own = pages.filter((x) => p.pages.includes(x.id));
	const togglePage = (id: string) =>
		onChange({ ...p, pages: p.pages.includes(id) ? p.pages.filter((x) => x !== id) : pages.filter((x) => x.id === id || p.pages.includes(x.id)).map((x) => x.id) });
	return (
		<div class="ext-detail prof-detail">
			<header class="prof-head">
				<input class="auto-name" value={p.name} aria-label={t("profiles.profile_name")} onInput={(e) => onChange({ ...p, name: e.currentTarget.value })} />
				{!(first && last) && (
					<>
						<button type="button" class="mini" disabled={first} aria-label={t("editor.photo_move_earlier")} title={t("editor.photo_move_earlier")} onClick={() => onMove(-1)}>
							<Icon name="chevron-up" size={16} />
						</button>
						<button type="button" class="mini" disabled={last} aria-label={t("editor.photo_move_later")} title={t("editor.photo_move_later")} onClick={() => onMove(1)}>
							<Icon name="chevron-down" size={16} />
						</button>
					</>
				)}
				<button type="button" class="btn small" onClick={() => void download(p.id).catch((e) => say(e.message))}>
					<Icon name="download" size={14} />
					{t("profiles.export")}
				</button>
				<button type="button" class="btn small danger" onClick={() => (confirm ? onRemove() : setConfirm(true))}>
					<Icon name="trash" size={14} />
					{confirm ? t("editor.confirm") : t("profiles.delete_profile")}
				</button>
			</header>
			{confirm && <span class="hint prof-confirm">{t("profiles.its_pages_stay_in_the_deck")}</span>}
			<Review p={p} />

			<section class="prof-card">
				<div class="prof-card-head">
					<h3>{t("editor.pages")}</h3>
					<span class="hint">
						{p.pages.length
							? t(p.pages.length === 1 ? "profiles.screens_on_this_profile_show_one" : "profiles.screens_on_this_profile_show_n", { n: p.pages.length })
							: t("profiles.no_page_yet_screens_show_all")}
					</span>
				</div>
				<span class="chips">
					{pages.map((page) => (
						<button
							type="button"
							key={page.id}
							class={`chip${p.pages.includes(page.id) ? " on" : ""}`}
							aria-pressed={p.pages.includes(page.id)}
							onClick={() => togglePage(page.id)}>
							<Icon name={page.icon} size={14} />
							{page.name}
						</button>
					))}
				</span>
				{own.length > 1 && (
					<div class="prof-sub">
						<div class="field inline">
							<label class="label" for={defaultId}>
								{t("profiles.default_page")}
							</label>
							<Select
								id={defaultId}
								label={t("profiles.default_page")}
								value={own.some((x) => x.id === p.defaultPage) ? p.defaultPage! : own[0].id}
								options={own.map((page) => ({ value: page.id, label: page.name, icon: page.icon }))}
								onChange={(defaultPage) => onChange({ ...p, defaultPage })}
							/>
						</div>
						<span class="hint" id={`${defaultId}-hint`}>
							{t("profiles.default_page_hint")}
						</span>
					</div>
				)}
			</section>

			<section class="prof-card">
				<div class="prof-card-head">
					<h3>{t("profiles.switch_mode")}</h3>
				</div>
				<div class="prof-triggers" role="radiogroup" aria-label={t("profiles.switch_mode")}>
					{TRIGGERS.map(([value, label, icon]) => (
						<button
							type="button"
							key={value}
							role="radio"
							aria-checked={mode === value}
							class={`prof-trigger choice${mode === value ? " on" : ""}`}
							onClick={() =>
								onChange({
									...p,
									trigger: value === "any" ? "fullscreen" : value,
									anyFullscreen: value === "any",
									...(value === "hours" ? { from: p.from ?? "06:00", to: p.to ?? "09:00", days: p.days ?? [] } : {}),
									...(value === "state" && !p.when?.conds.length ? { when: { conds: [{ path: "", op: "true" }], join: "and" as const } } : {}),
								})
							}>
							<Icon name={icon} size={18} />
							<span>
								<strong>{t(label)}</strong>
								<span class="hint">{t(TRIGGER_HINTS[value])}</span>
							</span>
						</button>
					))}
				</div>
				{mode === "hours" && <Hours p={p} onChange={onChange} />}
				{mode === "state" && (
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
				{mode !== "manual" && mode !== "hours" && mode !== "state" && (
					<>
						{mode === "any" ? (
							<div class="prof-sub">
								<h4>{t("profiles.apps_left_out")}</h4>
								<AppList apps={p.exclude ?? []} onChange={(exclude) => onChange({ ...p, exclude })} />
								<span class="hint">{t("profiles.apps_left_out_hint")}</span>
							</div>
						) : (
							<div class="prof-sub">
								<h4>{t("profiles.apps_that_switch_to_it")}</h4>
								<AppList apps={p.apps} onChange={(apps) => onChange({ ...p, apps })} />
								<span class="hint">{t("profiles.apps_hint")}</span>
							</div>
						)}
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
								<button
									type="button"
									class="btn dashed small prof-add"
									onClick={() => onChange({ ...p, only: { conds: [{ path: "", op: "true" }], join: "and" } })}>
									<Icon name="plus" size={14} />
									{t("editor.condition")}
								</button>
							)}
						</div>
					</>
				)}
			</section>

			<section class="prof-card">
				<div class="prof-card-head">
					<h3>{t("profiles.display")}</h3>
				</div>
				<Fields fields={[{ key: "icon", label: t("editor.icon_in_the_side_rail"), kind: "icon" }]} values={p} onChange={(patch) => onChange({ ...p, ...patch })} />
				<div class="prof-sub">
					<div class="field inline">
						<span class="label">{t("profiles.hide_navigation")}</span>
						<Switch checked={!!p.immersive} label={t("profiles.hide_navigation")} onChange={(immersive) => onChange({ ...p, immersive })} />
					</div>
					<span class="hint">{t("profiles.hide_navigation_hint")}</span>
				</div>
			</section>
		</div>
	);
}

function ImportPreview({ file, preview, onDone, onCancel }: { file: unknown; preview: Preview; onDone: (id: string) => void; onCancel: () => void }) {
	const [busy, setBusy] = useState(false);
	const run = async () => {
		setBusy(true);
		try {
			const out = await api<{ profile: string; deck: Deck; rev?: string | null }>("POST", editingServer ? "/api/admin/import?deck=server" : "/api/admin/import", file);
			deckRev.value = out.rev ?? null;
			deck.value = out.deck;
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
				{(preview.sequences.length > 0 || preview.automations > 0) && (
					<span class="hint">{t("profiles.also_n_sequences_n_automations", { s: preview.sequences.length, a: preview.automations })}</span>
				)}
			</section>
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

export function ProfilesBody({ start }: { start?: string }) {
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
	const replace = (p: Profile) => save(items.map((x) => (x.id === p.id ? p : x)));
	const add = (base: Partial<Profile> = {}) => {
		const p: Profile = { id: uid(), name: t("profiles.new_profile"), icon: "layers", pages: [], apps: [], ...base };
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
												? t(TRIGGERS.find(([m]) => m === modeOf(p))![1])
												: pagesLine(p) + (p.apps.length ? ` · ${appsLine(p.apps)}` : "")}
									</span>
								</span>
							</button>
						</li>
					))}
				</ul>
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
				<Detail
					key={selected.id}
					p={selected}
					first={selected === items[0]}
					last={selected === items[items.length - 1]}
					onMove={(by) => move(items.indexOf(selected), items.indexOf(selected) + by)}
					onChange={replace}
					onRemove={() => {
						save(items.filter((x) => x.id !== selected.id));
						setCurrent(undefined);
					}}
				/>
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
