import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { restartAndOpen } from "../core/server";
import { api, editingServer, hosting, plugins, say, state, type PluginInfo } from "../core/store";
import { ActivityHistory } from "./ActivityHistory";
import { AgentHooks } from "./AgentHooks";
import { AgentPlaces } from "./AgentPlaces";
import { computerBrightness, editorPlugins } from "./catalog";
import { extensionUpdates, shareUpdates, UpdatesPane, type ExtensionUpdate } from "./ExtensionUpdates";
import { Fields } from "./Fields";
import { groupByCategory, type Grouped } from "./groups";
import { loadSetup, setupView } from "./machines";
import { Market } from "./Market";
import { dialog, machineList, relayedOf } from "./model";
import { fuzzy } from "./search";
import { SoundManager } from "./SoundManager";
import { openStreamDeck } from "./StreamDeck";
import { Modal, Switch } from "./ui";
import { themesWanted } from "./Themes";
import { ExtensionVision } from "./Vision";

const LOCAL_BASE = "/api/admin/plugin";
const SERVER_BASE = "/api/admin/server-plugins";
// The server's extensions: read-only unless this PC is an Admin there, and reloaded after each change since no event says so.
type ServerSide = { admin: boolean; reload: () => void };

function UpdateCheck({ p }: { p: PluginInfo }) {
	const [busy, setBusy] = useState(false);
	const [checked, setChecked] = useState(false);
	const [installed, setInstalled] = useState(false);
	const found = ((state.value.extension_updates ?? []) as ExtensionUpdate[]).find((u) => u.slug === p.id);
	const run = async (job: () => Promise<unknown>, failed: string) => {
		setBusy(true);
		try {
			await job();
		} catch {
			say(t(failed));
		} finally {
			setBusy(false);
		}
	};
	if (installed)
		return (
			<div class="ext-update">
				<p role="status">{t("editor.ext_updates_done")}</p>
				<button type="button" class="btn primary" onClick={() => restartAndOpen("/edit").catch((e) => say(e.message))}>
					{t("editor.market_restart")}
				</button>
			</div>
		);
	if (found)
		return (
			<div class="ext-update">
				<p>{t("editor.ext_update_available", { version: found.to.version })}</p>
				<button
					type="button"
					class="btn primary"
					disabled={busy}
					onClick={() =>
						run(async () => {
							await api("POST", "/api/admin/market/install", { slug: p.id, tag: found.to.tag });
							setInstalled(true);
						}, "editor.ext_updates_failed_one")
					}>
					{t(busy ? "editor.ext_updates_updating" : "editor.ext_update_install")}
				</button>
				<p class="hint warn" role="note">
					{t("editor.ext_updates_disclaimer")}
				</p>
			</div>
		);
	return (
		<div class="ext-update">
			{checked && (
				<p class="hint" role="status">
					{t("editor.ext_up_to_date")}
				</p>
			)}
			<button
				type="button"
				class="btn"
				disabled={busy}
				onClick={() =>
					run(async () => {
						await api("POST", "/api/admin/market/updates", { slug: p.id });
						setChecked(true);
					}, "editor.ext_check_failed")
				}>
				{t(busy ? "editor.ext_checking" : "editor.ext_check_updates")}
			</button>
		</div>
	);
}

const linked = (text: string) =>
	text.split(/(https?:\/\/[^\s"<>]+[^\s"<>.,;:!?)])/).map((part, i) =>
		i % 2 ? (
			<a key={i} href={part} target="_blank" rel="noopener noreferrer">
				{part}
			</a>
		) : (
			part
		)
	);

function useAutosave(p: PluginInfo, base = LOCAL_BASE, onSaved?: () => void) {
	const [draft, setDraft] = useState<Record<string, any>>(p.config ?? {});
	const [saved, setSaved] = useState(false);
	const [error, setError] = useState("");
	const timer = useRef(0);
	const latest = useRef(draft);
	const flush = () => {
		if (!timer.current) return;
		clearTimeout(timer.current);
		api<{ cleared?: string[] }>("PUT", `${base}/${p.id}`, { config: latest.current })
			.then((out) => {
				setSaved(true);
				setError(
					out?.cleared?.length
						? t("editor.ext_secret_cleared", {
								fields: (p.settings ?? [])
									.filter((f) => out.cleared!.includes(f.key))
									.map((f) => f.label)
									.join(", "),
							})
						: ""
				);
				onSaved?.();
			})
			.catch((e: Error) => {
				setSaved(false);
				setError(e.message);
			})
			.finally(() => {
				if (timer.current === -1) timer.current = 0;
			});
	};
	const config = JSON.stringify(p.config ?? {});
	useEffect(() => {
		if (timer.current) return;
		// The server never sends secrets back, so a secret being typed stays in the draft.
		const next = JSON.parse(config);
		for (const f of p.settings ?? []) if (f.kind === "secret" && latest.current[f.key]) next[f.key] = latest.current[f.key];
		latest.current = next;
		setDraft(next);
	}, [config]);
	useEffect(() => flush, []);
	const change = (patch: Record<string, any>) => {
		const next = { ...latest.current, ...patch };
		latest.current = next;
		setDraft(next);
		setSaved(false);
		clearTimeout(timer.current);
		timer.current = window.setTimeout(() => {
			timer.current = -1;
			flush();
		}, 600);
	};
	return { draft, change, saved, error };
}

function RelayedDetail({ p, provides, onStore }: { p: PluginInfo; provides: string[]; onStore?: (id: string) => void }) {
	const shared = relayedOf(p)!;
	const missing = shared.needs_install;
	return (
		<div class="ext-detail">
			<header class="ext-head">
				<span class="lib-key">
					<Icon name={p.icon} size={24} />
				</span>
				<div class="ext-title">
					<h3>
						{p.name}
						{p.version && <span class="ext-version">v{p.version.replace(/^v/, "")}</span>}
					</h3>
					<p>{p.description}</p>
				</div>
				<span class="tag">{t("editor.ext_from_pc")}</span>
			</header>
			<p class="plugin-status ext-relay">
				<Icon name="computer" size={16} />
				{t("editor.ext_runs_on", { list: machineList(shared.machines ?? []) })}
			</p>
			{missing && (
				<div class="ext-update">
					<p class="hint warn">{t(missing === "update" ? "editor.ext_update_on_server" : "editor.ext_install_on_server")}</p>
					{onStore ? (
						<button type="button" class="btn primary" onClick={() => onStore(p.id)}>
							<Icon name="store" size={16} />
							{t("editor.lib_open_store")}
						</button>
					) : (
						<p class="hint">{t("editor.ext_store_on_server")}</p>
					)}
				</div>
			)}
			<section>
				<h4>{t("editor.what_it_adds")}</h4>
				{provides.length ? (
					<span class="chips">
						{provides.map((x) => (
							<span key={x} class="chip static">
								{x}
							</span>
						))}
					</span>
				) : (
					<p class="hint">{t("editor.nothing_to_add_to_a_page")}</p>
				)}
			</section>
			<p class="hint">{t("editor.ext_relayed_hint")}</p>
		</div>
	);
}

function Detail({ p, server, onStore }: { p: PluginInfo; server?: ServerSide; onStore?: (id: string) => void }) {
	const local = !server;
	const { draft, change, saved, error } = useAutosave(p, local ? LOCAL_BASE : SERVER_BASE, server?.reload);
	const toggle = (on: boolean) =>
		api("PUT", `${local ? LOCAL_BASE : SERVER_BASE}/${p.id}`, { enabled: on })
			.then(server?.reload)
			.catch((e) => say(e.message));
	const brightness = local && p.id === "windows" ? computerBrightness.value : undefined;
	const here = (p.settings ?? []).filter((f) => local || !f.server_only).map((f) => (local || (f.kind !== "remote" && f.kind !== "devices") ? f : { ...f, url: SERVER_BASE + f.url }));
	const elsewhere = local ? [] : (p.settings ?? []).filter((f) => f.server_only);
	const { widgets, presets, actions, controls } = p.adds;
	const provides = [
		widgets && (widgets > 1 ? t("editor.n_widgets", { n: widgets }) : t("editor.n_widget", { n: widgets })),
		presets && (presets > 1 ? t("editor.n_ready_made_items", { n: presets }) : t("editor.n_ready_made_item", { n: presets })),
		actions && (actions > 1 ? t("editor.n_actions", { n: actions }) : t("editor.n_action", { n: actions })),
		controls && (controls > 1 ? t("editor.n_slider_settings", { n: controls }) : t("editor.n_slider_setting", { n: controls })),
	].filter(Boolean) as string[];
	if (relayedOf(p)) return <RelayedDetail p={p} provides={provides} onStore={onStore} />;
	if (p.load_error)
		return (
			<div class="ext-detail">
				<h3>{p.name}</h3>
				<p class="hint warn" role="alert">
					{t("editor.ext_load_error", { error: p.load_error })}
				</p>
				{p.removable && <Uninstall p={p} />}
			</div>
		);
	return (
		<div class="ext-detail">
			<header class="ext-head">
				<span class="lib-key">
					<Icon name={p.icon} size={24} />
				</span>
				<div class="ext-title">
					<h3>
						{p.name}
						{p.version && <span class="ext-version">v{p.version.replace(/^v/, "")}</span>}
					</h3>
					<p>{p.description}</p>
				</div>
				{p.builtin ? (
					<span class="tag">{t("editor.always_on")}</span>
				) : (
					(local || server.admin) && <Switch checked={p.enabled} label={t("editor.turn_on_name", { name: p.name })} onChange={toggle} />
				)}
			</header>
			{local && p.version && <UpdateCheck key={p.id} p={p} />}
			{p.enabled ? (
				p.status && (
					<p class={`plugin-status${p.status_level ? ` st-${p.status_level}` : ""}`}>
						{p.status_level && <span class="st-dot" aria-hidden="true" />}
						{local ? linked(p.status) : p.status}
					</p>
				)
			) : (
				<p class="plugin-off">{t("editor.off_it_does_nothing")}</p>
			)}
			{p.enabled && p.opens_here && <p class="hint">{t("editor.ext_set_on_server")}</p>}
			{p.enabled && p.on_call && <OnCall p={p} />}
			{!p.enabled && p.machines?.length ? (
				<p class="plugin-status ext-relay">
					<Icon name="computer" size={16} />
					<span>
						{t("editor.ext_runs_on", { list: machineList(p.machines) })}. {t("editor.ext_turn_on_here", { list: machineList(p.machines) })}
					</span>
				</p>
			) : null}
			{local && p.id === "agents" && (
				<section aria-label={t("hooks.agent_hooks")}>
					<AgentHooks />
					<AgentPlaces />
				</section>
			)}
			<section class={p.enabled ? undefined : "ext-off"}>
				<h4>{t("editor.what_it_adds")}</h4>
				{provides.length ? (
					<span class="chips">
						{provides.map((x) => (
							<span key={x} class="chip static">
								{x}
							</span>
						))}
					</span>
				) : p.id === "streamdeck" ? (
					<>
						<p class="hint">{t("editor.ext_adds_streamdeck")}</p>
						{local && p.enabled && (
							<div class="row">
								<button
									type="button"
									class="btn"
									onClick={() => {
										openStreamDeck();
										dialog.value = null;
									}}>
									<Icon name="grid" size={16} />
									{t("editor.ext_open_streamdeck")}
								</button>
							</div>
						)}
					</>
				) : (
					<p class="hint">{t("editor.nothing_to_add_to_a_page")}</p>
				)}
				{local && p.id === "activity" && p.enabled && (
					<p class="act-start">
						<Icon name="grid" size={16} />
						{t("activity.how_to_start")}
					</p>
				)}
			</section>
			{brightness && (
				<section>
					<h4>{brightness.name}</h4>
					<p class="hint">{brightness.description}</p>
				</section>
			)}
			{local && p.id === "activity" && p.enabled && <ActivityHistory />}
			{(local || server.admin) && (
				<section>
					<h4>{t("editor.settings")}</h4>
					{p.setup_help && !here.some((f) => f.help === p.setup_help) && <p class="hint">{p.setup_help}</p>}
					{!p.settings?.length ? (
						!p.setup_help && <p class="hint">{t("editor.this_extension_has_no_settings")}</p>
					) : (
						<>
							{elsewhere.map((f) => (
								<p key={f.key} class="hint">
									{f.label} : {t("editor.ext_set_on_server")}
								</p>
							))}
							<Fields
								fields={here.map((f) => ({ ...f, saved: p.secrets_set?.includes(f.key), ...(f.key === p.status_field && p.status_level === "error" && p.status ? { error: p.status } : {}) }))}
								values={draft}
								onChange={change}
							/>
							{p.secrets_set?.length ? <span class="hint">{t("editor.a_secret_is_already_saved_its")}</span> : null}
							{error ? (
								<p class="hint warn" role="alert">
									{error}
								</p>
							) : (
								<p class="hint ext-saved" role="status">
									{saved && (
										<>
											<Icon name="check" size={14} />
											{t("editor.saved")}
										</>
									)}
								</p>
							)}
						</>
					)}
				</section>
			)}
			{local && p.id === "soundboard" && p.enabled && (
				<section>
					<h4>{t("sounds.manager")}</h4>
					<p class="hint">{t("sounds.manage_hint")}</p>
					<ManageSounds />
				</section>
			)}
			{local && <ExtensionVision key={p.id} plugin={p.id} />}
			{p.credits?.length ? (
				<section>
					<h4>{t("editor.credits")}</h4>
					<p class="hint">{t("editor.this_extension_uses_data_from")}</p>
					<span class="chips">
						{p.credits.map((c) => (
							<a key={c.url} class="chip" href={c.url} target="_blank" rel="noopener noreferrer">
								{c.name}
							</a>
						))}
					</span>
				</section>
			) : null}
			{local && p.removable && <Uninstall p={p} />}
		</div>
	);
}

const PLACES = [
	["tiles", "editor.n_tile", "editor.n_tiles"],
	["automations", "editor.n_automation", "editor.n_automations"],
	["sequences", "editor.n_sequence", "editor.n_sequences"],
] as const;

function OnCall({ p }: { p: PluginInfo }) {
	const used = p.used ?? { tiles: 0, automations: 0, sequences: 0 };
	const parts = PLACES.filter(([k]) => used[k]).map(([k, one, many]) => t(used[k] > 1 ? many : one, { n: used[k] }));
	if (!parts.length) return p.running ? null : <p class="hint">{t("editor.ext_asleep_hint")}</p>;
	const list = new Intl.ListFormat(locale(), { type: "conjunction" }).format(parts);
	return <p class={`hint${p.missing?.length ? " warn" : ""}`}>{t(p.missing?.length ? "editor.ext_used_needs_setup" : "editor.ext_used_by", { list })}</p>;
}

type Group = Grouped<PluginInfo>;
type Sections = { mine: Group[]; relayed: Group[]; system: Group[] };

const isSystem = (p: PluginInfo) => (p.builtin || p.system) && !relayedOf(p);

// One entry per category among the user's extensions and among those a PC shares. DashHub's own keep one entry each.
function sections(list: PluginInfo[]): Sections {
	return {
		mine: groupByCategory(list.filter((p) => !isSystem(p) && !relayedOf(p))),
		relayed: groupByCategory(list.filter((p) => relayedOf(p))),
		system: list.filter(isSystem).map((p) => ({ id: p.id, head: p, members: [p] })),
	};
}

const everyGroup = (s: Sections) => [...s.mine, ...s.relayed, ...s.system];
const groupOf = (s: Sections, id?: string) => everyGroup(s).find((g) => g.members.some((p) => p.id === id));

// A merged entry looks on while one of its extensions is, and carries the worst of their statuses.
function summary(g: Group): PluginInfo {
	if (g.members.length === 1) return g.head;
	const on = g.members.filter((p) => p.enabled);
	const worst = on.find((p) => p.status_level === "error") ?? on.find((p) => p.status_level === "warn");
	return { ...g.head, enabled: on.length > 0, status: worst?.status ?? null, status_level: worst?.status_level ?? null, load_error: undefined, on_call: false };
}

function Row({ g, on, pick }: { g: Group; on: boolean; pick: (g: Group) => void }) {
	const p = summary(g);
	return (
		<li>
			<button type="button" aria-current={on ? "true" : undefined} class={`ext-row${on ? " on" : ""}${p.enabled ? "" : " off"}`} onClick={() => pick(g)}>
				<Icon name={p.icon} size={18} />
				<span class="ext-name">{p.name}</span>
				{p.enabled && p.status_level && p.status_level !== "ok" && <span class={`st-dot st-${p.status_level}`} role="img" aria-label={p.status ?? ""} />}
				{relayedOf(p)?.needs_install && <span class="st-dot st-warn" role="img" aria-label={t("editor.ext_install_on_server")} />}
				{!p.enabled && (
					<span class="tag">{t(p.load_error ? "editor.ext_error" : p.on_call ? (p.turned_off ? "editor.ext_blocked" : "editor.ext_on_first_use") : "editor.off_2")}</span>
				)}
				{p.enabled && p.on_call && !p.running && <span class="tag">{t("editor.ext_asleep")}</span>}
			</button>
		</li>
	);
}

type ServerList = { plugins: PluginInfo[]; admin: boolean; server: string };

function GroupDetail({ g, focus, server, onStore }: { g: Group; focus?: string; server?: ServerSide; onStore?: (id: string) => void }) {
	const box = useRef<HTMLDivElement>(null);
	useEffect(() => {
		if (focus && focus !== g.head.id) box.current?.querySelector(`[data-ext="${focus}"]`)?.scrollIntoView();
	}, [focus]);
	if (g.members.length === 1) return <Detail p={g.head} server={server} onStore={onStore} />;
	return (
		<div class="ext-detail ext-members" ref={box}>
			{g.members.map((p) => (
				<div key={p.id} class="ext-member" data-ext={p.id}>
					<Detail p={p} server={server} onStore={onStore} />
				</div>
			))}
		</div>
	);
}

function Groups({ list: { mine, relayed, system }, row }: { list: Sections; row: (g: Group) => any }) {
	return (
		<>
			{mine.map(row)}
			{relayed.length > 0 && (
				<li class="ext-group">
					<h4>{t("editor.ext_group_relayed")}</h4>
				</li>
			)}
			{relayed.map(row)}
			{system.length > 0 && (
				<li class="ext-group">
					<h4>{t("editor.ext_group_system")}</h4>
				</li>
			)}
			{system.map(row)}
		</>
	);
}

function ServerExtensions({ list, offline, reload }: { list: ServerList | null; offline: boolean; reload: () => void }) {
	const [current, setCurrent] = useState<string>();
	if (offline)
		return (
			<div class="ext-pane">
				<p class="hint warn" role="status">
					{t("editor.ext_server_offline")}
				</p>
				<div class="row">
					<button type="button" class="btn" onClick={reload}>
						{t("editor.retry")}
					</button>
				</div>
			</div>
		);
	if (!list)
		return (
			<div class="ext-pane">
				<p class="hint" role="status">
					{t("editor.loading")}
				</p>
			</div>
		);
	const all = sections(list.plugins);
	const selected = groupOf(all, current) ?? all.mine[0] ?? everyGroup(all)[0];
	const row = (g: Group) => <Row key={g.id} g={g} on={g === selected} pick={(g) => setCurrent(g.head.id)} />;
	return (
		<div class="ext">
			<div class="settings-side ext-side">
				{!list.admin && (
					<p class="hint" role="note">
						{t("editor.ext_server_read_only")}
					</p>
				)}
				<ul class="ext-list" aria-label={list.server}>
					<Groups list={all} row={row} />
				</ul>
			</div>
			{selected && <GroupDetail key={selected.id} g={selected} server={{ admin: list.admin, reload }} />}
		</div>
	);
}

function Uninstall({ p }: { p: PluginInfo }) {
	const [confirm, setConfirm] = useState(false);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState(false);
	const remove = async () => {
		setBusy(true);
		setError(false);
		try {
			await api("DELETE", `/api/admin/plugin/${encodeURIComponent(p.id)}`);
			plugins.value = plugins.value.filter((plugin) => plugin.id !== p.id);
			say(t("editor.ext_uninstalled", { name: p.name }));
		} catch {
			setError(true);
			setBusy(false);
		}
	};
	return (
		<section>
			{confirm && <p class="hint">{t("editor.ext_uninstall_confirm", { name: p.name })}</p>}
			{error && (
				<p class="hint warn" role="alert">
					{t("editor.ext_uninstall_failed")}
				</p>
			)}
			<div class="row">
				<button type="button" class="btn danger" disabled={busy} onClick={() => (confirm ? void remove() : setConfirm(true))}>
					{t(confirm ? "editor.ext_uninstall_now" : "editor.ext_uninstall")}
				</button>
				{confirm && (
					<button
						type="button"
						class="btn"
						disabled={busy}
						onClick={() => {
							setConfirm(false);
							setError(false);
						}}>
						{t("editor.market_cancel")}
					</button>
				)}
			</div>
		</section>
	);
}

export const LAST_EXTENSION = "dashhub.editor.lastExtension";
type Tab = "installed" | "store" | "updates";

export function Extensions({ onClose, install }: { onClose: () => void; install?: string }) {
	const catalog = editorPlugins.value.map((p) => (p.blocked ? { ...p, enabled: false, relayed: false } : editingServer && p.relayed ? { ...p, relayed: false } : p));
	const [tab, setTab] = useState<Tab>(install || themesWanted.peek() ? "store" : "installed");
	const [wanted, setWanted] = useState(install);
	const openStore =
		hosting.value === "server"
			? (id: string) => {
					setWanted(id);
					setTab("store");
				}
			: undefined;
	const [current, setCurrent] = useState(() => {
		let saved: string | null = null;
		try {
			saved = localStorage.getItem(LAST_EXTENSION);
		} catch {
			/* Storage may be unavailable. */
		}
		return (saved && (!catalog.length || catalog.some((p) => p.id === saved)) ? saved : undefined) ?? catalog.find((p) => !p.builtin)?.id ?? catalog[0]?.id;
	});
	const selectExtension = (id: string) => {
		setCurrent(id);
		try {
			localStorage.setItem(LAST_EXTENSION, id);
		} catch {
			/* Storage may be unavailable. */
		}
	};
	const [query, setQuery] = useState("");
	const all = sections(catalog);
	const selected = groupOf(all, current) ?? groupOf(all, catalog[0]?.id);
	const updates = extensionUpdates().length + shareUpdates().length;
	const searching = query.trim() !== "";
	const brightnessName = computerBrightness.value?.name ?? "";
	const scoreOf = (p: PluginInfo) =>
		fuzzy(query, `${p.name} ${p.description ?? ""} ${p.id} ${(p.settings ?? []).map((f) => f.label).join(" ")}`) + fuzzy(query, p.name) + (p.id === "windows" ? fuzzy(query, brightnessName) : 0);
	// A merged entry is found by any of its extensions, and opens on the one that matches best.
	const hits = new Map<Group, { id: string; score: number }>();
	if (searching)
		for (const g of everyGroup(all)) {
			const best = g.members.map((p) => ({ id: p.id, score: scoreOf(p) })).sort((a, b) => b.score - a.score)[0];
			if (best.score > 0) hits.set(g, best);
		}
	const found = (groups: Group[]) => (searching ? groups.filter((g) => hits.has(g)).sort((a, b) => hits.get(b)!.score - hits.get(a)!.score) : groups);
	const shown: Sections = { mine: found(all.mine), relayed: found(all.relayed), system: found(all.system) };
	const first = [...hits.values()].sort((a, b) => b.score - a.score)[0];
	const row = (g: Group) => <Row key={g.id} g={g} on={g === selected} pick={(g) => selectExtension(hits.get(g)?.id ?? g.head.id)} />;
	const view = setupView.value;
	const linkedPc = editingServer || (view?.mode === "local" && view.link.linked);
	const [scope, setScope] = useState<"pc" | "server">(editingServer && !install ? "server" : "pc");
	const [serverList, setServerList] = useState<ServerList | null>(null);
	const [offline, setOffline] = useState(false);
	const loadServer = () => {
		setOffline(false);
		api<ServerList>("GET", SERVER_BASE)
			.then(setServerList)
			.catch(() => setOffline(true));
	};
	useEffect(() => {
		if (!view) loadSetup();
	}, []);
	useEffect(() => {
		if (linkedPc) loadServer();
	}, [linkedPc]);
	const serverName = serverList?.server || t("editor.ext_scope_server");
	const onServerTab = linkedPc && scope === "server";
	const tabs: [Tab, string, number][] = [
		["installed", "editor.ext_tab_installed", 0],
		["store", "editor.ext_tab_store", 0],
		["updates", "editor.ext_tab_updates", updates],
	];
	return (
		<Modal title={t("editor.extensions")} wide onClose={onClose}>
			<div class="ext-shell">
				<div class="ext-bar">
					{linkedPc && (
						<div class="segmented ext-tabs ext-scope" role="tablist" aria-label={t("editor.extensions")}>
							{(["pc", "server"] as const).map((id) => (
								<button
									type="button"
									key={id}
									role="tab"
									id={`ext-scope-${id}`}
									aria-selected={scope === id}
									aria-controls="ext-scope-panel"
									class={scope === id ? "on" : ""}
									onClick={() => setScope(id)}>
									<Icon name={id === "pc" ? "computer" : "cloud"} size={16} />
									{id === "pc" ? t("editor.ext_scope_pc") : serverName}
								</button>
							))}
						</div>
					)}
					{!onServerTab && (
						<div class="segmented ext-tabs" role="tablist" aria-label={t("editor.extensions")}>
							{tabs.map(([id, label, n]) => (
								<button
									type="button"
									key={id}
									role="tab"
									id={`ext-tab-${id}`}
									aria-selected={tab === id}
									aria-controls="ext-panel"
									class={tab === id ? "on" : ""}
									onClick={() => setTab(id)}>
									{t(label)}
									{n > 0 && <span class="badge">{n}</span>}
								</button>
							))}
						</div>
					)}
				</div>
				{onServerTab ? (
					<div id="ext-scope-panel" role="tabpanel" aria-labelledby="ext-scope-server" class="ext-scope-panel">
						<ServerExtensions list={serverList} offline={offline} reload={loadServer} />
					</div>
				) : (
					<div id="ext-panel" role="tabpanel" aria-labelledby={`ext-tab-${tab}`} class={tab === "installed" ? "ext" : "ext-pane"}>
						{tab === "installed" ? (
							<>
								<div class="settings-side ext-side">
									<label class="settings-search">
										<Icon name="search" size={16} />
										<input
											type="search"
											value={query}
											placeholder={t("editor.search_extensions")}
											aria-label={t("editor.search_extensions")}
											onInput={(e) => setQuery(e.currentTarget.value)}
											onKeyDown={(e) => {
												if (e.key === "Enter" && first) {
													selectExtension(first.id);
													setQuery("");
												} else if (e.key === "Escape" && query) {
													e.preventDefault();
													e.stopPropagation();
													setQuery("");
												}
											}}
										/>
									</label>
									<ul class="ext-list" aria-label={t("editor.extensions")}>
										<Groups list={shown} row={row} />
										{searching && !first && (
											<li class="hint ext-none" role="status">
												{t("editor.no_extension_matches")}
											</li>
										)}
									</ul>
								</div>
								{selected && <GroupDetail key={selected.id} g={selected} focus={current} onStore={openStore} />}
							</>
						) : tab === "store" ? (
							<Market key={wanted} initial={wanted} />
						) : (
							<UpdatesPane />
						)}
					</div>
				)}
			</div>
		</Modal>
	);
}

export function ManageSounds() {
	const [open, setOpen] = useState(false);
	return (
		<>
			<button type="button" class="btn" onClick={() => setOpen(true)}>
				<Icon name="music" size={16} />
				{t("sounds.manage")}
			</button>
			{open && <SoundManager onClose={() => setOpen(false)} />}
		</>
	);
}

export function QuickSettings({ p, only, bare }: { p: PluginInfo; only?: string[]; bare?: boolean }) {
	const fields = (p.settings ?? [])
		.filter((f) => (only ? only.includes(f.key) : f.quick))
		.map((f) => (only && f.key === p.status_field && p.status_level && p.status_level !== "ok" && p.status ? { ...f, error: p.status } : f))
		.map((f) => (bare ? { ...f, help: undefined } : f))
		.map((f) => ({ ...f, saved: p.secrets_set?.includes(f.key) }))
		.map((f) => (p.missing?.includes(f.key) ? { ...f, advanced: false } : f));
	const { draft, change, error } = useAutosave(p);
	if (!fields.length) return null;
	return (
		<>
			<Fields fields={fields} values={draft} onChange={change} />
			{fields.some((f) => p.secrets_set?.includes(f.key)) && <span class="hint">{t("editor.a_secret_is_already_saved_its")}</span>}
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
		</>
	);
}
