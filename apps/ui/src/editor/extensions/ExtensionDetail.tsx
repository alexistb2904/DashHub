import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, plugins, say, type Field, type PluginInfo } from "../../core/store";
import { ActivityHistory } from "./ActivityHistory";
import { AgentHooks } from "./AgentHooks";
import { AgentPlaces } from "./AgentPlaces";
import { DiscordGuide } from "./DiscordGuide";
import { LOCAL_BASE, SERVER_BASE, type ServerSide } from "./ExtensionMenu";
import { ExtensionUpdate } from "./ExtensionUpdates";
import { Fields } from "../fields/Fields";
import { listText } from "../format";
import { machineList } from "../machines";
import { dialog, relayedOf } from "../model";
import { SoundManager } from "./SoundManager";
import { openStreamDeck } from "../StreamDeck";
import { Switch } from "../ui";
import { ExtensionVision } from "../vision/Vision";

// A running extension writes these texts, so an http:// address is one to open here, not an example as in the help of a field.
export const linked = (text: string) =>
	text.split(/(https?:\/\/[^\s"<>]+[^\s"<>.,;:!?)])/).map((part, i) =>
		i % 2 ? (
			<a key={i} href={part} target="_blank" rel="noopener noreferrer">
				{part}
			</a>
		) : (
			part
		)
	);

export function useAutosave(p: PluginInfo, base = LOCAL_BASE, onSaved?: () => void) {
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

export function Detail({ p, server, onStore }: { p: PluginInfo; server?: ServerSide; onStore?: (id: string) => void }) {
	// The steps stay on screen after the ID is pasted: the last one happens in Discord.
	const [guided] = useState(() => p.id === "discord" && !p.config?.client_id);
	const local = !server;
	const { draft, change, saved, error } = useAutosave(p, local ? LOCAL_BASE : SERVER_BASE, server?.reload);
	const toggle = (on: boolean) =>
		api("PUT", `${local ? LOCAL_BASE : SERVER_BASE}/${p.id}`, { enabled: on })
			.then(server?.reload)
			.catch((e) => say(e.message));
	const here = (p.settings ?? [])
		.filter((f) => local || (!f.server_only && f.kind !== "installs" && f.kind !== "manager"))
		.map((f) => (local || !["remote", "devices", "levels", "screens"].includes(f.kind) ? f : { ...f, url: SERVER_BASE + f.url }));
	// These ask the extension itself: off, it has nothing to answer.
	const asks = (f: Field) => f.kind === "correction" || (!!f.url && !(local && f.kind === "remote"));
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
								fields={here
									.filter((f) => p.enabled || !asks(f))
									.map((f) => ({
										...f,
										saved: p.secrets_set?.includes(f.key),
										...(f.key === p.status_field && p.status_level === "error" && p.status ? { error: p.status } : {}),
									}))}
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
	return <p class={`hint${p.missing?.length ? " warn" : ""}`}>{t(p.missing?.length ? "editor.ext_used_needs_setup" : "editor.ext_used_by", { list: listText(parts) })}</p>;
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
		.map((f) => (p.missing?.includes(f.key) || (only && f.error) ? { ...f, advanced: false } : f));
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
