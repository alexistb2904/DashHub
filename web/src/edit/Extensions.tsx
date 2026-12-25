import { Fragment } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { api, editingServer, hosting, plugins, practicing, say, state, type PluginInfo } from "../core/store";
import { ActivityHistory } from "./ActivityHistory";
import { AgentHooks } from "./AgentHooks";
import { AgentPlaces } from "./AgentPlaces";
import { DiscordGuide } from "./DiscordGuide";
import { ExtensionUpdate, updateCount, UpdatesPane } from "./ExtensionUpdates";
import { Fields } from "./Fields";
import { alphabetical, groupByCategory, type Grouped } from "./groups";
import { loadSetup, setupView } from "./machines";
import { Market } from "./Market";
import { dialog, machineList, relayedOf } from "./model";
import { fuzzy } from "./search";
import { SoundManager } from "./SoundManager";
import { openStreamDeck } from "./StreamDeck";
import { useStored } from "./stored";
import { Modal, PointMenu, Switch } from "./ui";
import { themesWanted } from "./Themes";
import { ExtensionVision } from "./Vision";

const LOCAL_BASE = "/api/admin/plugin";
const SERVER_BASE = "/api/admin/server-plugins";
// The server's extensions: read-only unless this PC is an Admin there, and reloaded after each change since no event says so.
type ServerSide = { admin: boolean; reload: () => void };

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
	const unsaved = useRef<Record<string, any>>({});
	const typedSecrets = () => Object.fromEntries((p.settings ?? []).filter((f) => f.kind === "secret" && latest.current[f.key]).map((f) => [f.key, latest.current[f.key]]));
	const flush = () => {
		if (!timer.current) return;
		clearTimeout(timer.current);
		// Only what changed here, so a setting changed elsewhere in the meantime stays.
		const sent = unsaved.current;
		api<{ cleared?: string[] }>("PUT", `${base}/${p.id}`, { config: { ...typedSecrets(), ...sent } })
			.then((out) => {
				unsaved.current = Object.fromEntries(Object.entries(unsaved.current).filter(([key, value]) => sent[key] !== value));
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
		// The server never sends secrets back, so a secret being typed stays in the draft.
		const next = { ...JSON.parse(config), ...typedSecrets(), ...unsaved.current };
		latest.current = next;
		setDraft(next);
	}, [config]);
	useEffect(() => flush, []);
	const change = (patch: Record<string, any>) => {
		const next = { ...latest.current, ...patch };
		latest.current = next;
		unsaved.current = { ...unsaved.current, ...patch };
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
	// The steps stay on screen after the ID is pasted: the last one happens in Discord.
	const [guided] = useState(() => p.id === "discord" && !p.config?.client_id);
	const local = !server;
	const { draft, change, saved, error } = useAutosave(p, local ? LOCAL_BASE : SERVER_BASE, server?.reload);
	const toggle = (on: boolean) =>
		api("PUT", `${local ? LOCAL_BASE : SERVER_BASE}/${p.id}`, { enabled: on })
			.then(server?.reload)
			.catch((e) => say(e.message));
	const here = (p.settings ?? []).filter((f) => local || (!f.server_only && f.kind !== "installs" && f.kind !== "manager")).map((f) => (local || !["remote", "devices", "levels", "screens"].includes(f.kind) ? f : { ...f, url: SERVER_BASE + f.url }));
	const elsewhere = local ? [] : (p.settings ?? []).filter((f) => f.server_only || f.kind === "manager");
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
					{p.experimental && <span class="tag ext-experimental">{t("editor.experimental")}</span>}
					<p>{p.description}</p>
				</div>
				{p.id.startsWith("pc-") ? (
					<span class="tag">{t("editor.always_on")}</span>
				) : (
					(local || server.admin) && <Switch checked={p.enabled} label={t("editor.turn_on_name", { name: p.name })} onChange={toggle} />
				)}
			</header>
			{local && p.version && <ExtensionUpdate key={p.id} slug={p.id} />}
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
			{local && p.id === "activity" && p.enabled && <ActivityHistory />}
			{(local || server.admin) && (
				<section>
					<h4>{t("editor.settings")}</h4>
					{p.experimental && <p class="hint">{t("editor.experimental_hint")}</p>}
					{local && guided && <DiscordGuide />}
					{p.setup_help && !(local && p.id === "discord") && !here.some((f) => f.help === p.setup_help) && <p class="hint">{p.setup_help}</p>}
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
type Sections = { favorites: Group[]; system: Group[]; mine: Group[]; relayed: Group[]; off: Group[] };

// An extension that starts when a page uses it is not off, and one that failed to load stays in sight.
const isOff = (p: PluginInfo) => !p.enabled && !p.load_error && !(p.on_call && !p.turned_off);
const isOn = (g: Group) => !g.members.every(isOff);
const byName = (groups: Group[]) => alphabetical(groups.map((g) => ({ g, name: g.head.name, off: !isOn(g) })), locale()).map((x) => x.g);

// One entry per category, except for the built-in ones. The system ones come first and stay there when they are off, the others go to the end.
function sections(list: PluginInfo[], favorites: string[]): Sections {
	const own = list.filter((p) => !relayedOf(p));
	const builtin = own.filter((p) => p.builtin).map((p) => ({ id: p.id, head: p, members: [p] }));
	const others = groupByCategory(own.filter((p) => !p.builtin));
	const liked = (g: Group) => favorites.includes(g.id);
	const rest = (groups: Group[]) => byName(groups.filter((g) => !liked(g)));
	const mine = rest(others.filter((g) => !g.head.system));
	const relayed = groupByCategory(list.filter((p) => relayedOf(p)));
	return {
		favorites: byName([...builtin, ...others, ...relayed].filter(liked)),
		system: rest([...builtin, ...others.filter((g) => g.head.system)]),
		mine: mine.filter(isOn),
		relayed: rest(relayed),
		off: mine.filter((g) => !isOn(g)),
	};
}

const everyGroup = (s: Sections) => [...s.favorites, ...s.system, ...s.mine, ...s.relayed, ...s.off];
const groupOf = (s: Sections, id?: string) => everyGroup(s).find((g) => g.members.some((p) => p.id === id));

// A merged entry looks on while one of its extensions is, and carries the worst of their statuses.
function summary(g: Group): PluginInfo {
	if (g.members.length === 1) return g.head;
	const on = g.members.filter((p) => p.enabled);
	const worst = on.find((p) => p.status_level === "error") ?? on.find((p) => p.status_level === "warn");
	return { ...g.head, enabled: on.length > 0, status: worst?.status ?? null, status_level: worst?.status_level ?? null, load_error: undefined, on_call: false };
}

const FAVORITES = "dashhub.extensions.favorites";
type MenuAt = { x: number; y: number; g: Group };

// Right click on an extension of the list. Turning it on or off takes a second click, the favorites are kept in this browser.
function useRowMenu(favorites: string[], save: (next: string[]) => void, server?: ServerSide) {
	const [at, setAt] = useState<MenuAt | null>(null);
	const open = (e: MouseEvent, g: Group) => {
		e.preventDefault();
		setAt({ x: e.clientX, y: e.clientY, g });
	};
	const menu = at && <RowMenu key={at.g.id} at={at} liked={favorites.includes(at.g.id)} like={(on) => save(on ? [...favorites, at.g.id] : favorites.filter((id) => id !== at.g.id))} server={server} onClose={() => setAt(null)} />;
	return [menu, open] as const;
}

function RowMenu({ at, liked, like, server, onClose }: { at: MenuAt; liked: boolean; like: (on: boolean) => void; server?: ServerSide; onClose: () => void }) {
	const { g } = at;
	const [sure, setSure] = useState(false);
	// The same extensions the switch of the panel is there for. A merged entry turns off whole, and on by its main extension.
	const able = server && !server.admin ? [] : g.members.filter((p) => !p.id.startsWith("pc-") && !relayedOf(p) && !p.load_error);
	const on = able.filter((p) => p.enabled);
	const change = on.length ? on : able.slice(0, 1);
	const toggle = () =>
		Promise.all(change.map((p) => api("PUT", `${server ? SERVER_BASE : LOCAL_BASE}/${p.id}`, { enabled: !on.length })))
			.catch((e) => say(e.message))
			.then(server?.reload);
	return (
		<PointMenu at={at} label={g.head.name} onClose={onClose}>
			{(close) => (
				<>
					{change.length > 0 && (
						<button
							type="button"
							role="menuitem"
							class={`select-opt${sure ? " danger" : ""}`}
							onClick={() => {
								if (!sure) return setSure(true);
								close();
								void toggle();
							}}>
							<Icon name={sure ? "check" : "power"} size={16} />
							<span class="select-text">{sure ? t("editor.confirm") : on.length ? t("editor.turn_off") : t("editor.turn_on")}</span>
						</button>
					)}
					<button
						type="button"
						role="menuitem"
						class="select-opt"
						onClick={() => {
							close();
							like(!liked);
						}}>
						<Icon name="star" size={16} />
						<span class="select-text">{liked ? t("editor.remove_from_favorites") : t("editor.add_to_favorites")}</span>
					</button>
				</>
			)}
		</PointMenu>
	);
}

function Row({ g, on, pick, menu }: { g: Group; on: boolean; pick: (g: Group) => void; menu: (e: MouseEvent, g: Group) => void }) {
	const p = summary(g);
	return (
		<li>
			<button type="button" data-ids={g.members.map((m) => m.id).join(" ")} aria-current={on ? "true" : undefined} class={`ext-row${on ? " on" : ""}${p.enabled ? "" : " off"}`} onClick={() => pick(g)} onContextMenu={(e) => menu(e, g)}>
				<Icon name={p.icon} size={18} />
				<span class="ext-name">
					{p.name}
					{p.experimental && <span class="tag ext-experimental">{t("editor.experimental")}</span>}
				</span>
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

const HEADS = [["favorites", "editor.favorites"], ["system", "editor.ext_group_system"], ["mine", "editor.ext_tab_installed"], ["relayed", "editor.ext_group_relayed"], ["off", "editor.ext_group_off"]] as const;

function Groups({ list, row }: { list: Sections; row: (g: Group) => any }) {
	return (
		<>
			{HEADS.filter(([id]) => list[id].length).map(([id, label]) => (
				<Fragment key={id}>
					<li class="ext-group">
						<h4>{t(label)}</h4>
					</li>
					{list[id].map(row)}
					{id === "favorites" && (
						<li class="ext-line" role="presentation">
							<hr />
						</li>
					)}
				</Fragment>
			))}
		</>
	);
}

function ServerExtensions({ list, offline, reload }: { list: ServerList | null; offline: boolean; reload: () => void }) {
	const [current, setCurrent] = useState<string>();
	const [favorites, setFavorites] = useStored(FAVORITES);
	const [menu, openMenu] = useRowMenu(favorites, setFavorites, { admin: !!list?.admin, reload });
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
	const all = sections(list.plugins, favorites);
	const selected = groupOf(all, current) ?? all.mine[0] ?? everyGroup(all)[0];
	const row = (g: Group) => <Row key={g.id} g={g} on={g === selected} pick={(g) => setCurrent(g.head.id)} menu={openMenu} />;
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
				{menu}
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
	const catalog = plugins.value.map((p) => ({ ...p, enabled: p.here ?? p.enabled })).map((p) => (p.blocked ? { ...p, enabled: false, relayed: false } : editingServer && p.relayed ? { ...p, relayed: false } : p));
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
	const [favorites, setFavorites] = useStored(FAVORITES);
	const [menu, openMenu] = useRowMenu(favorites, setFavorites);
	const all = sections(catalog, favorites);
	const selected = groupOf(all, current) ?? groupOf(all, catalog[0]?.id);
	const updates = updateCount();
	const searching = query.trim() !== "";
	const scoreOf = (p: PluginInfo) =>
		fuzzy(query, `${p.name} ${p.keywords?.join(" ") ?? ""} ${p.description ?? ""} ${p.id} ${(p.settings ?? []).map((f) => f.label).join(" ")}`) + fuzzy(query, p.name);
	// A merged entry is found by any of its extensions, and opens on the one that matches best.
	const hits = new Map<Group, { id: string; score: number }>();
	if (searching)
		for (const g of everyGroup(all)) {
			const best = g.members.map((p) => ({ id: p.id, score: scoreOf(p) })).sort((a, b) => b.score - a.score)[0];
			if (best.score > 0) hits.set(g, best);
		}
	const found = (groups: Group[]) => (searching ? groups.filter((g) => hits.has(g)).sort((a, b) => hits.get(b)!.score - hits.get(a)!.score) : groups);
	const shown: Sections = { favorites: found(all.favorites), system: found(all.system), mine: found(all.mine), relayed: found(all.relayed), off: found(all.off) };
	const first = [...hits.values()].sort((a, b) => b.score - a.score)[0];
	const row = (g: Group) => <Row key={g.id} g={g} on={g === selected} pick={(g) => selectExtension(hits.get(g)?.id ?? g.head.id)} menu={openMenu} />;
	const view = setupView.value;
	const linkedPc = editingServer || (view?.mode === "local" && view.link.linked);
	const [scope, setScope] = useState<"pc" | "server">(editingServer && !install && !practicing ? "server" : "pc");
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
									{menu}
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
