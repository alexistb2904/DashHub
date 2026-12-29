import { useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say } from "../../core/store";
import type { Device, Grants, Overview, ScreensTab } from "../screens/DeviceMap";
import { Group, Setting, Switch } from "../ui";
import { allows, Fold, Log, POWER_LABEL, PRESET_LABEL, reason, ROLE_LABEL, roleOf, Status, type Entry, type Rights } from "./shared";

type Screen = Device & { pages: "server" | "pc"; own: boolean };

export type LinkView = {
	linked: boolean;
	status: "off" | "connecting" | "online" | "offline";
	error: string | null;
	server: string | null;
	editor: string | null;
	name: string | null;
	permissions: Rights;
	preset: string;
	presets: Record<string, Rights>;
	rights: string[];
	sensitive: string[];
	commands: { name: string; cmd: string }[];
	delay: number;
	delays: number[];
	pending: { what: string; at: number; delay: number } | null;
	recent: Entry[];
	summary: Record<string, { on: boolean; count: number }>;
	after: boolean;
	roles?: Record<string, Grants>;
	pages: "server" | "pc";
	pages_set: boolean;
	server_filled: boolean | null;
	pc_filled: boolean;
	screens: Screen[];
	mirroring: boolean;
	grants: Grants;
	overview: Overview | null;
};

// Written out so the catalog checks can see every key.
const RIGHT_LABEL: Record<string, string> = {
	control: "hosting.right_control",
	status: "hosting.right_status",
	sleep: "hosting.right_sleep",
	advanced: "hosting.right_advanced",
	shutdown: "hosting.right_shutdown",
	restart: "hosting.right_restart",
	commands: "hosting.right_commands",
	extensions: "hosting.right_extensions",
	pages: "hosting.right_pages",
};
const RIGHT_HINT: Record<string, string> = {
	control: "hosting.right_control_hint",
	status: "hosting.right_status_hint",
	sleep: "hosting.right_sleep_hint",
	advanced: "hosting.right_advanced_hint",
	shutdown: "hosting.right_shutdown_hint",
	restart: "hosting.right_restart_hint",
	commands: "hosting.right_commands_hint",
	extensions: "hosting.right_extensions_hint",
	pages: "hosting.right_pages_hint",
};

const ERROR_LABEL: Record<string, string> = { revoked: "hosting.error_revoked", certificate: "hosting.error_certificate", unreachable: "hosting.error_unreachable" };
const SYSTEM_RIGHTS = ["status", "sleep", "shutdown", "restart"];

export function serverEditor(text: string) {
	const raw = text.trim();
	if (!raw) return null;
	try {
		const url = new URL(raw.includes("://") ? raw : `https://${raw}`);
		if (url.protocol !== "https:" && url.protocol !== "http:") return null;
		const port = raw.includes("://") || /:\d+$/.test(url.host) ? url.port : "8771";
		return `https://${url.hostname.includes(":") ? `[${url.hostname}]` : url.hostname}${port ? `:${port}` : ""}/edit`;
	} catch {
		return null;
	}
}

function Presets({ view, preset, onChoose }: { view: LinkView; preset: string; onChoose: (preset: string) => void }) {
	const [confirmAll, setConfirmAll] = useState(false);
	const rights = view.presets[preset] ?? view.permissions;
	const choose = (p: string) => {
		if (p === "all" && preset !== "all") return setConfirmAll(true);
		setConfirmAll(false);
		onChoose(p);
	};
	return (
		<>
			<div class="chips" role="radiogroup" aria-label={t("hosting.permissions")}>
				{["recommended", "none", "all"].map((p) => (
					<button key={p} type="button" role="radio" aria-checked={preset === p} class={`chip${preset === p ? " on" : ""}`} onClick={() => choose(p)}>
						{t(PRESET_LABEL[p])}
					</button>
				))}
				{preset === "custom" && (
					<span class="chip on" aria-current="true">
						{t("hosting.preset_custom")}
					</span>
				)}
			</div>
			{confirmAll && (
				<div class="host-confirm" role="alert">
					<b>{t("hosting.all_title")}</b>
					<ul class="host-summary">
						{view.rights.map((r) => (
							<li key={r}>
								<Icon name="check" size={14} />
								{t(RIGHT_LABEL[r] ?? r)}
							</li>
						))}
					</ul>
					<p class="hint">{t("hosting.all_hint")}</p>
					<div class="row">
						<button
							type="button"
							class="btn primary"
							onClick={() => {
								setConfirmAll(false);
								onChoose("all");
							}}>
							{t("hosting.all_confirm")}
						</button>
						<button type="button" class="btn ghost" onClick={() => setConfirmAll(false)}>
							{t("hosting.cancel")}
						</button>
					</div>
				</div>
			)}
			<p class="hint host-recap" role="status">
				{t("hosting.recap", {
					list:
						view.rights
							.filter((r) => rights[r])
							.map((r) => t(RIGHT_LABEL[r] ?? r))
							.join(", ") || t("hosting.recap_nothing"),
				})}
			</p>
		</>
	);
}

function Permissions({ view, set }: { view: LinkView; set: (body: object, url?: string) => Promise<void> }) {
	const toggle = (right: string, on: boolean) => void set({ permissions: { ...view.permissions, [right]: on } });
	const everyday = view.rights.filter((r) => !view.sensitive.includes(r));
	const row = (right: string) => (
		<Setting
			key={right}
			id={`right-${right}`}
			label={t(RIGHT_LABEL[right] ?? right)}
			hint={
				SYSTEM_RIGHTS.includes(right)
					? t(RIGHT_HINT[right] ?? right)
					: [
							t(RIGHT_HINT[right] ?? right),
							view.summary[right]?.count && t(right === "extensions" ? "hosting.right_extensions_n" : "hosting.right_actions", { n: view.summary[right].count }),
						]
							.filter(Boolean)
							.join(" ")
			}>
			<Switch checked={!!view.permissions[right]} label={t(RIGHT_LABEL[right] ?? right)} onChange={(on) => toggle(right, on)} />
		</Setting>
	);
	return (
		<Group id="link-permissions" title={t("hosting.permissions")} hint={t("hosting.permissions_hint")}>
			<Presets view={view} preset={view.preset} onChoose={(preset) => void set({ preset })} />
			<details class="advanced host-advanced">
				<summary>
					{t("hosting.more_rights")}
					<Icon name="chevron-down" size={14} />
				</summary>
				<div class="host-advanced-body">
					{everyday.map(row)}
					<h5 class="host-sub">{t("hosting.sensitive")}</h5>
					{view.sensitive.map(row)}
					{(view.permissions.shutdown || view.permissions.restart) && (
						<Setting label={t("hosting.delay")} hint={t("hosting.delay_hint")} stack>
							<div class="chips" role="radiogroup" aria-label={t("hosting.delay")}>
								{view.delays.map((d) => (
									<button
										key={d}
										type="button"
										role="radio"
										aria-checked={view.delay === d}
										class={`chip${view.delay === d ? " on" : ""}`}
										onClick={() => void set({ delay: d }, "/api/admin/link/delay")}>
										{d ? t("hosting.seconds", { n: d }) : t("hosting.delay_none")}
									</button>
								))}
							</div>
						</Setting>
					)}
					{view.permissions.commands && <Commands view={view} set={set} />}
				</div>
			</details>
		</Group>
	);
}

function Commands({ view, set }: { view: LinkView; set: (body: object, url?: string) => Promise<void> }) {
	const [name, setName] = useState("");
	const [cmd, setCmd] = useState("");
	const save = (commands: { name: string; cmd: string }[]) => set({ commands }, "/api/admin/link/commands");
	return (
		<Setting label={t("hosting.commands")} hint={t("hosting.commands_hint")} stack>
			{view.commands.length ? (
				<ul class="host-commands">
					{view.commands.map((c) => (
						<li key={c.name}>
							<b>{c.name}</b>
							<code>{c.cmd}</code>
							<button
								type="button"
								class="mini danger"
								aria-label={t("hosting.remove")}
								title={t("hosting.remove")}
								onClick={() => void save(view.commands.filter((x) => x.name !== c.name))}>
								<Icon name="trash" size={16} />
							</button>
						</li>
					))}
				</ul>
			) : (
				<p class="hint">{t("hosting.commands_empty")}</p>
			)}
			<form
				class="row wrap host-command-add"
				onSubmit={(e) => {
					e.preventDefault();
					if (!name.trim() || !cmd.trim()) return;
					void save([...view.commands.filter((x) => x.name !== name.trim()), { name: name.trim(), cmd: cmd.trim() }]).then(() => {
						setName("");
						setCmd("");
					});
				}}>
				<input value={name} maxLength={40} placeholder={t("hosting.command_name")} aria-label={t("hosting.command_name")} onInput={(e) => setName(e.currentTarget.value)} />
				<input value={cmd} placeholder={t("hosting.command_line")} aria-label={t("hosting.command_line")} onInput={(e) => setCmd(e.currentTarget.value)} />
				<button type="submit" class="btn" disabled={!name.trim() || !cmd.trim()}>
					<Icon name="plus" size={16} />
					{t("hosting.command_add")}
				</button>
			</form>
		</Setting>
	);
}

function PagesChoice({ value, shared, label, onPick }: { value: "server" | "pc"; shared: boolean; label: string; onPick: (pages: "server" | "pc") => void }) {
	return (
		<span class="segmented small host-pages" role="radiogroup" aria-label={label}>
			{(["server", "pc"] as const).map((p) => (
				<button
					key={p}
					type="button"
					role="radio"
					aria-checked={value === p}
					class={value === p ? "on" : ""}
					disabled={p === "server" && !shared}
					onClick={() => value !== p && onPick(p)}>
					<Icon name={p === "server" ? "cloud" : "computer"} size={14} />
					{t(p === "server" ? "hosting.short_server" : "hosting.edit_this_pc")}
				</button>
			))}
		</span>
	);
}

function Pages({ view, set, onScreens }: { view: LinkView; set: (body: object, url?: string) => Promise<void>; onScreens?: () => void }) {
	const shared = !!view.grants.show;
	const pick = (pages: "server" | "pc") => void set({ pages }, "/api/admin/link/pages");
	return (
		<Group id="link-pages" title={t("hosting.pages")} hint={t("hosting.pages_hint")}>
			{!shared && (
				<p class="hint host-note" role="status">
					{t("hosting.pages_not_shared")}
				</p>
			)}
			{shared && view.status !== "online" && !view.mirroring && view.pages === "server" && (
				<p class="hint host-note" role="status">
					{t("hosting.pages_waiting")}
				</p>
			)}
			<Setting label={t("hosting.pages_default")} hint={t("hosting.pages_default_hint")}>
				<PagesChoice value={shared ? view.pages : "pc"} shared={shared} label={t("hosting.pages_default")} onPick={(p) => pick(p)} />
			</Setting>
			<p class="hint host-note" role="note">
				{t("hosting.screens_stay_on")}
			</p>
			{view.screens.length > 0 && (
				<div class="row host-screens-go">
					<span class="hint">{t("access.screens_set_in_devices")}</span>
					{onScreens && (
						<button type="button" class="btn" onClick={() => onScreens()}>
							{t("settings.devices")}
						</button>
					)}
				</div>
			)}
		</Group>
	);
}

function LinkForm({ view, refresh }: { view: LinkView; refresh: () => void }) {
	const [link, setLink] = useState("");
	const [name, setName] = useState("");
	const [preset, setPreset] = useState("recommended");
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const pair = async () => {
		setBusy(true);
		setError(null);
		try {
			await api("POST", "/api/admin/link/pair", { link, name, preset });
			setLink("");
			say(t("hosting.linked_ok"));
			refresh();
		} catch (e) {
			setError(reason(e));
		} finally {
			setBusy(false);
		}
	};
	const editor = serverEditor(link);
	return (
		<form
			class="host-link-form"
			onSubmit={(e) => {
				e.preventDefault();
				void pair();
			}}>
			<label class="field">
				<span class="label">{t("hosting.link_label")}</span>
				<input value={link} placeholder="https://192.168.1.20:8771/link#ca=…&code=…" spellcheck={false} onInput={(e) => setLink(e.currentTarget.value)} />
				<span class="hint">{link.trim() && !link.includes("code=") ? t("hosting.link_no_code") : t("hosting.link_hint")}</span>
			</label>
			<label class="field">
				<span class="label">{t("hosting.pc_name")}</span>
				<input value={name} maxLength={40} placeholder={t("hosting.pc_name_placeholder")} onInput={(e) => setName(e.currentTarget.value)} />
			</label>
			<div class="field">
				<span class="label">{t("hosting.permissions")}</span>
				<span class="hint">{t("hosting.permissions_hint")}</span>
				<Presets view={view} preset={preset} onChoose={setPreset} />
			</div>
			{error && (
				<p class="host-error" role="alert">
					{error}
				</p>
			)}
			<div class="row wrap">
				<button type="submit" class="btn primary" disabled={busy || !link.includes("code=")}>
					{t(busy ? "hosting.linking" : "hosting.link_pc")}
				</button>
				{editor && (
					<a class="btn ghost" href={editor} target="_blank" rel="noreferrer">
						<Icon name="globe" size={16} />
						{t("hosting.open_editor")}
					</a>
				)}
			</div>
		</form>
	);
}

function useSendPages(refresh: () => void, server: string) {
	const [busy, setBusy] = useState(false);
	const send = async () => {
		setBusy(true);
		try {
			const { review } = await api<{ review: number }>("POST", "/api/admin/link/send-pages");
			if (review) {
				say(t(review === 1 ? "hosting.send_pages_review_one" : "hosting.send_pages_review", { server, n: review }), {
					label: t("hosting.send_pages_review_go"),
					run: () => {
						location.href = "/edit?deck=server#profiles";
					},
				});
			} else {
				say(t("hosting.send_pages_done", { server }));
			}
			refresh();
			return true;
		} catch (e) {
			say(reason(e));
			return false;
		} finally {
			setBusy(false);
		}
	};
	return { busy, send };
}

const serverOf = (view: LinkView) => view.overview?.server.name ?? (view.server ? new URL(view.server).hostname : "");

function AfterLink({ view, refresh }: { view: LinkView; refresh: () => void }) {
	const server = serverOf(view);
	const onDone = () => void api("POST", "/api/admin/link/after-done").then(refresh, (e) => say(reason(e)));
	const editable = !!view.grants.show && !!view.grants.edit;
	const { busy, send } = useSendPages(refresh, server);
	const pick = async (pages: "server" | "pc") => {
		try {
			await api("PUT", "/api/admin/link/pages", { pages });
			refresh();
		} catch (e) {
			say(reason(e));
		}
	};
	if (!view.grants.show) return null;
	return (
		<section class="host-after" aria-label={t("hosting.after_title")}>
			{view.server_filled === null ? (
				<p class="hint" role="status">
					{t("hosting.after_waiting", { server })}
				</p>
			) : view.server_filled ? (
				<>
					<b>{t("hosting.after_filled", { server })}</b>
					<div class="host-choices" role="radiogroup" aria-label={t("hosting.after_filled", { server })}>
						{(
							[
								["pc", "computer", "hosting.after_keep_pc", "hosting.after_keep_pc_hint"],
								["server", "cloud", "hosting.after_take_server", "hosting.after_take_server_hint"],
							] as const
						).map(([id, icon, title, hint]) => (
							<button
								key={id}
								type="button"
								role="radio"
								aria-checked={view.pages === id}
								class={`host-choice${view.pages === id ? " on" : ""}`}
								onClick={() => view.pages !== id && void pick(id)}>
								<Icon name={icon} size={22} />
								<b>{t(title)}</b>
								<span class="hint">{t(hint, { server })}</span>
							</button>
						))}
					</div>
				</>
			) : (
				<>
					<b>{t(view.pc_filled ? "hosting.after_empty" : "hosting.after_both_empty")}</b>
					<span class="hint">{t(!view.pc_filled ? "hosting.after_both_empty_hint" : editable ? "hosting.after_empty_hint" : "hosting.edit_server_off")}</span>
				</>
			)}
			<div class="row wrap">
				{view.server_filled === false && editable && view.pc_filled && (
					<button type="button" class="btn primary" disabled={busy} onClick={() => void send()}>
						<Icon name="upload" size={16} />
						{t("hosting.send_pages")}
					</button>
				)}
				<button type="button" class="btn ghost" onClick={onDone}>
					{t(view.server_filled === false && view.pc_filled ? "hosting.after_later" : "hosting.pair_done")}
				</button>
			</div>
		</section>
	);
}

function ServerCard({ view, refresh }: { view: LinkView; refresh: () => void }) {
	const [asking, setAsking] = useState(false);
	const [sending, setSending] = useState(false);
	const unlink = async () => {
		try {
			await api("DELETE", "/api/admin/link");
			say(t("hosting.unlinked"));
			refresh();
		} catch (e) {
			say(reason(e));
		}
	};
	const online = view.status === "online";
	const statusText = online ? t("hosting.link_online") : view.status === "connecting" ? t("hosting.link_connecting") : t(ERROR_LABEL[view.error ?? ""] ?? "hosting.link_offline");
	const server = serverOf(view);
	const editable = !!view.grants.show && !!view.grants.edit;
	const { busy, send } = useSendPages(refresh, server);
	const me = view.name ?? t("hosting.edit_this_pc");
	const allowed = view.rights.filter((r) => view.permissions[r]).reduce((n, r) => n + (view.summary[r]?.count ?? 0), 0);
	return (
		<section class={`host-server${online ? " on" : ""}`} id="set-where-host" aria-label={t("hosting.host_server")}>
			<div class="host-server-head">
				<span class="host-server-icon">
					<Icon name="cloud" size={22} />
				</span>
				<div class="host-server-text">
					<b>{server}</b>
					<span class="hint">
						<Status online={online} text={statusText} />
						{view.name && ` · ${t("hosting.linked_as", { name: view.name })}`}
					</span>
					<span class="hint">{allows(me, view.preset, allowed)}</span>
					<span class="hint">{t("hosting.pc_role_on", { name: me, server, role: t(ROLE_LABEL[roleOf(view.roles, view.grants)]) })}</span>
				</div>
			</div>
			<div class="row wrap host-server-actions">
				{editable && (
					<a class="btn primary" href="/edit?deck=server">
						<Icon name="layers" size={16} />
						{t("hosting.edit_server_pages")}
					</a>
				)}
				{editable && !view.after && view.server_filled !== null && view.pc_filled && (
					<button type="button" class="btn" disabled={busy} onClick={() => setSending(true)}>
						<Icon name="upload" size={16} />
						{t("hosting.send_pages")}
					</button>
				)}
				{view.editor && (
					<a class="btn" href={view.editor} target="_blank" rel="noreferrer">
						<Icon name="globe" size={16} />
						{t("hosting.open_editor")}
					</a>
				)}
				<button type="button" class="btn ghost" onClick={() => setAsking(true)}>
					{t("hosting.unlink")}
				</button>
			</div>
			{!editable && online && <p class="hint">{t("hosting.edit_server_off")}</p>}
			{sending && (
				<div class="host-confirm" role="alert">
					<span>{t("hosting.send_pages_confirm", { server })}</span>
					<div class="row">
						<button type="button" class="btn primary" disabled={busy} onClick={() => void send().then(() => setSending(false))}>
							{t("hosting.send_pages")}
						</button>
						<button type="button" class="btn ghost" onClick={() => setSending(false)}>
							{t("hosting.cancel")}
						</button>
					</div>
				</div>
			)}
			{asking && (
				<div class="host-confirm" role="alert">
					<span>{t("hosting.unlink_confirm", { server })}</span>
					<div class="row">
						<button type="button" class="btn danger" onClick={() => void unlink()}>
							{t("hosting.unlink")}
						</button>
						<button type="button" class="btn ghost" onClick={() => setAsking(false)}>
							{t("hosting.cancel")}
						</button>
					</div>
				</div>
			)}
		</section>
	);
}

export function LinkPanel({ view, refresh, onScreens }: { view: LinkView; refresh: () => void; onScreens?: (tab?: ScreensTab) => void }) {
	const [where, setWhere] = useState<"here" | "server">(view.linked || view.error === "revoked" ? "server" : "here");
	const set = async (body: object, url = "/api/admin/link/permissions") => {
		try {
			await api("PUT", url, body);
			refresh();
		} catch (e) {
			say(reason(e));
		}
	};
	const cancel = async () => {
		try {
			await api("POST", "/api/admin/link/cancel");
			refresh();
		} catch (e) {
			say(reason(e));
		}
	};
	if (!view.linked) {
		return (
			<Group id="where-host" title={t("hosting.where_host")} hint={t("hosting.where_host_keeps")}>
				{view.error === "revoked" && (
					<p class="host-error" role="alert">
						{t("hosting.error_revoked")}
					</p>
				)}
				<div class="host-choices" role="radiogroup" aria-label={t("hosting.where_host")}>
					{(
						[
							["here", "computer", "hosting.host_here", "hosting.host_here_hint"],
							["server", "cloud", "hosting.host_server", "hosting.host_server_relay_hint"],
						] as const
					).map(([id, icon, title, hint]) => (
						<button key={id} type="button" role="radio" aria-checked={where === id} class={`host-choice${where === id ? " on" : ""}`} onClick={() => setWhere(id)}>
							<Icon name={icon} size={22} />
							<b>{t(title)}</b>
							<span class="hint">{t(hint)}</span>
						</button>
					))}
				</div>
				{where === "server" && <LinkForm view={view} refresh={refresh} />}
			</Group>
		);
	}
	return (
		<>
			{view.pending && (
				<div class="host-pending" role="alert">
					<Icon name="power" size={20} />
					<span>
						{t("hosting.pending_here", {
							what: t(POWER_LABEL[view.pending.what] ?? "hosting.power_shutdown"),
							time: new Date(view.pending.at * 1000).toLocaleTimeString(locale()),
						})}
					</span>
					<button type="button" class="btn primary" onClick={() => void cancel()}>
						{t("hosting.pending_cancel")}
					</button>
				</div>
			)}
			<ServerCard view={view} refresh={refresh} />
			{view.after && <AfterLink view={view} refresh={refresh} />}
			<Pages view={view} set={set} onScreens={onScreens} />
			<Permissions view={view} set={set} />
			<Fold id="link-log" title={t("hosting.recent")} hint={t("hosting.recent_hint")} count={view.recent.length}>
				<Log entries={view.recent} server={false} />
			</Fold>
		</>
	);
}
