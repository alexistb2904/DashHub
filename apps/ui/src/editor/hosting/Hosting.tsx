import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, hosting, say } from "../../core/store";
import { GRANT_HINT, GRANT_LABEL, Screens, type Device, type Grants, type Overview, type ScreensTab } from "../screens/DeviceMap";
import { Group, Setting, Switch } from "../controls/ui";

type Rights = Record<string, boolean>;
type Entry = { at: number; do: string; result: string; name?: string; detail?: string };
type Screen = Device & { pages: "server" | "pc"; own: boolean };
type LinkedPC = {
	id: string;
	name: string;
	os: string;
	online: boolean;
	lastSeen?: number;
	permissions: Rights;
	preset: string;
	commands: { name: string }[];
	pending?: { what: string; at: number } | null;
	actions: number;
	allowed: number;
	grants: Grants;
	version?: string | null;
};
type Code = { code: string; link: string; left: number };
const AGAIN_MS = 5_000;
type ServerView = {
	mode: "server";
	name: string;
	filled: boolean;
	shared: string | null;
	timezone: { name: string; offset: string; set: boolean };
	address: string;
	port: number;
	tls_port: number;
	addresses: string[];
	display_url: string;
	editor_url: string;
	fingerprint: string;
	version: string;
	pcs: LinkedPC[];
	sessions: number;
	scope: string;
	log: Entry[];
	docker: boolean;
	grants: string[];
	overview: Overview;
	roles: Record<string, Grants>;
	start: { timezone: boolean; dismissed: boolean };
};
type LinkView = {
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
const PRESET_LABEL: Record<string, string> = {
	recommended: "hosting.preset_recommended",
	none: "hosting.preset_none",
	all: "hosting.preset_all",
	custom: "hosting.preset_custom",
};
const RESULT_LABEL: Record<string, string> = {
	ok: "hosting.result_ok",
	failed: "hosting.result_failed",
	offline: "hosting.result_offline",
	refused: "hosting.result_refused",
	timeout: "hosting.result_timeout",
	paired: "hosting.result_paired",
	scheduled: "hosting.result_scheduled",
	dry_run: "hosting.result_dry_run",
	cancelled_pc: "hosting.result_cancelled",
	cancelled_server: "hosting.result_cancelled",
	refused_device: "hosting.result_refused_device",
	edited: "hosting.result_edited",
};
const ROLE_LABEL: Record<string, string> = {
	screens: "hosting.role_screens",
	editor: "hosting.role_editor",
	admin: "hosting.role_admin",
	custom: "hosting.role_custom",
};
const ROLE_HINT: Record<string, string> = {
	screens: "hosting.role_screens_hint",
	editor: "hosting.role_editor_about",
	admin: "hosting.role_admin_about",
	custom: "hosting.role_custom_hint",
};
const POWER_LABEL: Record<string, string> = { shutdown: "hosting.power_shutdown", restart: "hosting.power_restart", sleep: "hosting.power_sleep" };
const ERROR_LABEL: Record<string, string> = { revoked: "hosting.error_revoked", certificate: "hosting.error_certificate", unreachable: "hosting.error_unreachable" };
const SCOPE_LABEL: Record<string, string> = { lan: "hosting.scope_lan", any: "hosting.scope_any", local: "hosting.scope_local" };
const SYSTEM_RIGHTS = ["status", "sleep", "shutdown", "restart"];

function reason(e: unknown) {
	const text = (e as Error).message ?? String(e);
	try {
		const parsed = JSON.parse(text);
		return typeof parsed?.error === "string" ? parsed.error : text;
	} catch {
		return text;
	}
}

function roleOf(roles: Record<string, Grants> | undefined, grants: Grants) {
	return Object.entries(roles ?? {}).find(([, set]) => Object.keys(set).every((g) => !!grants[g] === set[g]))?.[0] ?? "custom";
}

function allows(name: string, preset: string, n: number) {
	const shown = t(PRESET_LABEL[preset] ?? "hosting.preset_custom");
	return n ? t("hosting.pc_allows", { name, preset: shown, n }) : t("hosting.pc_allows_plain", { name, preset: shown });
}

function older(mine?: string | null, server?: string) {
	const parts = (v: string) =>
		v
			.replace(/^v/, "")
			.split(/[.-]/)
			.map((n) => Number.parseInt(n, 10) || 0);
	if (!mine || !server) return false;
	const [a, b] = [parts(mine), parts(server)];
	for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return (a[i] ?? 0) < (b[i] ?? 0);
	return false;
}

function when(at?: number) {
	if (!at) return t("hosting.never");
	return new Date(at * 1000).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" });
}

function Copy({ value, label }: { value: string; label: string }) {
	const [copied, setCopied] = useState(false);
	const copy = async () => {
		try {
			await navigator.clipboard.writeText(value);
			setCopied(true);
			setTimeout(() => setCopied(false), 1600);
		} catch {
			say(t("hosting.copy_failed"));
		}
	};
	return (
		<div class="row access-url">
			<input readOnly value={value} aria-label={label} onFocus={(e) => e.currentTarget.select()} />
			<button type="button" class="btn" onClick={() => void copy()}>
				<Icon name={copied ? "check" : "copy"} size={16} />
				{copied ? t("access.copied") : t("access.copy")}
			</button>
		</div>
	);
}

function Status({ online, text }: { online: boolean; text: string }) {
	return (
		<span class={`host-status${online ? " on" : ""}`}>
			<span class="host-dot" aria-hidden="true" />
			{text}
		</span>
	);
}

function Log({ entries, server }: { entries: Entry[]; server: boolean }) {
	if (!entries.length) return <p class="hint">{t("hosting.log_empty")}</p>;
	return (
		<ul class="host-log">
			{entries.slice(0, 12).map((e, i) => (
				<li key={`${e.at}-${i}`} class={`host-log-row ${e.result}`}>
					<time>{when(e.at)}</time>
					<span class="host-log-what">{[server && e.name, e.do].filter(Boolean).join(" · ")}</span>
					<span class="host-log-result">{t(RESULT_LABEL[e.result] ?? "hosting.result_failed")}</span>
					{e.detail && <span class="hint host-log-detail">{e.detail}</span>}
				</li>
			))}
		</ul>
	);
}

function Fold({ id, title, hint, count, children }: { id?: string; title: string; hint?: string; count?: number; children: ComponentChildren }) {
	return (
		<details class="host-fold" id={id && `set-${id}`}>
			<summary>
				<span class="host-fold-text">
					<b>
						{title}
						{count !== undefined && <span class="host-count">{count}</span>}
					</b>
					{hint && <span class="hint">{hint}</span>}
				</span>
				<Icon name="chevron-down" size={16} />
			</summary>
			<div class="host-fold-body">{children}</div>
		</details>
	);
}

function WhereToShow({ view, address, onScreens }: { view: ServerView; address: boolean; onScreens?: (tab?: ScreensTab) => void }) {
	const cast: [string, string, string] = ["broadcast", "hosting.show_cast", view.shared ? "hosting.show_cast_shared_hint" : "hosting.show_cast_hint"];
	const others: [string, string, string][] = [
		["smartphone", "hosting.show_phone", "hosting.show_phone_hint"],
		["globe", "hosting.show_browser", "hosting.show_browser_hint"],
		["keyboard", "hosting.show_streamdeck", "hosting.show_streamdeck_hint"],
	];
	// Behind a Docker bridge the screens at home go through a linked PC: it comes first, and Cast, which cannot see them, last.
	const ways = view.shared ? [["computer", "hosting.show_relay", "hosting.show_relay_hint"] as [string, string, string], ...others, cast] : [cast, ...others];
	return (
		<Group id="where-show" title={t("hosting.where_show")} hint={t(view.shared ? "hosting.where_show_shared_hint" : "hosting.where_show_hint")}>
			<ul class="host-show">
				{ways.map(([icon, title, hint]) => (
					<li key={icon} class={view.shared && icon === "broadcast" ? "host-show-muted" : undefined}>
						<Icon name={icon} size={18} />
						<div>
							<b>{t(title)}</b>
							<span class="hint">{t(hint)}</span>
							{icon === "broadcast" && onScreens && (
								<button type="button" class="btn host-show-go" onClick={() => onScreens()}>
									{t("settings.devices")}
								</button>
							)}
						</div>
					</li>
				))}
			</ul>
			{address && <Copy value={view.display_url} label={t("hosting.display_address")} />}
		</Group>
	);
}

function GrantList({ order, grants, label, onChange }: { order: string[]; grants: Grants; label: string; onChange: (grant: string, on: boolean) => void }) {
	return (
		<div class="host-grants" role="group" aria-label={label}>
			{order.map((g) => (
				<Setting key={g} label={t(GRANT_LABEL[g] ?? g)} hint={t(GRANT_HINT[g] ?? g)}>
					<Switch checked={!!grants[g]} label={t(GRANT_LABEL[g] ?? g)} onChange={(on) => onChange(g, on)} />
				</Setting>
			))}
		</div>
	);
}

function Roles({
	order,
	roles,
	grants,
	label,
	onRole,
	onGrant,
}: {
	order: string[];
	roles: Record<string, Grants>;
	grants: Grants;
	label: string;
	onRole: (role: string) => void;
	onGrant: (grant: string, on: boolean) => void;
}) {
	const role = roleOf(roles, grants);
	return (
		<div class="host-roles">
			<div class="chips" role="radiogroup" aria-label={label}>
				{Object.keys(roles).map((r) => (
					<button key={r} type="button" role="radio" aria-checked={role === r} class={`chip${role === r ? " on" : ""}`} onClick={() => role !== r && onRole(r)}>
						{t(ROLE_LABEL[r])}
					</button>
				))}
				{role === "custom" && (
					<span class="chip on" aria-current="true">
						{t("hosting.role_custom")}
					</span>
				)}
			</div>
			<p class="hint" role="status">
				{t(ROLE_HINT[role])}
			</p>
			<details class="advanced host-advanced">
				<summary>
					{t("hosting.role_detail")}
					<Icon name="chevron-down" size={14} />
				</summary>
				<div class="host-advanced-body">
					<GrantList order={order} grants={grants} label={label} onChange={onGrant} />
				</div>
			</details>
		</div>
	);
}

function PairCode({ pair, steps, onAgain, onClose }: { pair: Code; steps: string; onAgain: () => void; onClose: () => void }) {
	const [left, setLeft] = useState(pair.left);
	const again = useRef(onAgain);
	again.current = onAgain;
	useEffect(() => {
		const until = Date.now() + pair.left * 1000;
		let next = 0;
		const tick = () => {
			setLeft(Math.max(0, Math.round((until - Date.now()) / 1000)));
			if (Date.now() < until || Date.now() < next || document.hidden) return;
			next = Date.now() + AGAIN_MS;
			again.current();
		};
		tick();
		const id = setInterval(tick, 1000);
		return () => clearInterval(id);
	}, [pair]);
	return left ? (
		<>
			<p>{steps}</p>
			<Copy value={pair.link} label={t("hosting.pair_link")} />
			<p class="hint" role="timer">
				{t("hosting.pair_code", { code: pair.code })} · {t("hosting.pair_left", { minutes: Math.floor(left / 60), seconds: String(left % 60).padStart(2, "0") })}
			</p>
			<div class="row">
				<button type="button" class="btn" onClick={onClose}>
					{t("hosting.pair_done")}
				</button>
			</div>
		</>
	) : (
		<>
			<p class="hint" role="status">
				{t("hosting.pair_expired")}
			</p>
			<div class="row">
				<button type="button" class="btn ghost" onClick={onClose}>
					{t("hosting.cancel")}
				</button>
			</div>
		</>
	);
}

function PairPC({ order, roles, first, onDone }: { order: string[]; roles: Record<string, Grants>; first: boolean; onDone: () => void }) {
	const [step, setStep] = useState<"idle" | "rights" | "link">("idle");
	const [grants, setGrants] = useState<Grants>(first ? roles.editor : roles.screens);
	const [pair, setPair] = useState<Code | null>(null);
	const create = async (byItself = false) => {
		try {
			setPair(await api("POST", "/api/admin/hosting/pair", { grants }));
			setStep("link");
		} catch (e) {
			if (!byItself) say(reason(e));
		}
	};
	const close = () => {
		setStep("idle");
		setPair(null);
		onDone();
	};
	if (step === "idle") {
		return (
			<div class="row">
				<button
					type="button"
					class="btn primary"
					onClick={() => {
						setGrants(first ? roles.editor : roles.screens);
						setStep("rights");
					}}>
					<Icon name="plus" size={16} />
					{t("hosting.pair_pc")}
				</button>
			</div>
		);
	}
	return (
		<div class="host-pair" role="region" aria-label={t("hosting.pair_pc")}>
			<ol class="host-steps">
				<li class={step === "rights" ? "on" : "done"}>{t("hosting.pair_step_rights")}</li>
				<li class={step === "link" ? "on" : ""}>{t("hosting.pair_step_link")}</li>
			</ol>
			{step === "rights" ? (
				<>
					<p class="hint">{t("hosting.pair_choose")}</p>
					<Roles
						order={order}
						roles={roles}
						grants={grants}
						label={t("hosting.pair_step_rights")}
						onRole={(r) => setGrants(roles[r])}
						onGrant={(g, on) => setGrants({ ...grants, [g]: on })}
					/>
					<div class="row">
						<button type="button" class="btn primary" onClick={() => void create()}>
							{t("hosting.pair_create")}
						</button>
						<button type="button" class="btn ghost" onClick={close}>
							{t("hosting.cancel")}
						</button>
					</div>
				</>
			) : (
				pair && <PairCode pair={pair} steps={t("hosting.pair_steps")} onAgain={() => void create(true)} onClose={close} />
			)}
		</div>
	);
}

function PCRow({ pc, order, roles, version, onChange }: { pc: LinkedPC; order: string[]; roles: Record<string, Grants>; version: string; onChange: () => void }) {
	const [renaming, setRenaming] = useState(false);
	const [again, setAgain] = useState<Code | null>(null);
	const relink = async (byItself = false) => {
		try {
			setAgain(await api("POST", "/api/admin/hosting/pair", { pc: pc.id }));
		} catch (e) {
			if (!byItself) say(reason(e));
		}
	};
	const [grants, setGrants] = useState(false);
	const [name, setName] = useState(pc.name);
	const [asking, setAsking] = useState(false);
	const rename = async () => {
		try {
			await api("PATCH", `/api/admin/hosting/pcs/${pc.id}`, { name });
			setRenaming(false);
			onChange();
		} catch (e) {
			say(reason(e));
		}
	};
	const remove = async () => {
		try {
			await api("DELETE", `/api/admin/hosting/pcs/${pc.id}`);
			say(t("hosting.pc_removed", { name: pc.name }));
			onChange();
		} catch (e) {
			say(reason(e));
		}
	};
	const grant = async (body: object) => {
		try {
			await api("PUT", `/api/admin/hosting/pcs/${pc.id}/grants`, body);
			onChange();
		} catch (e) {
			say(reason(e));
		}
	};
	const status = pc.online ? t("hosting.online") : t("hosting.offline_since", { when: when(pc.lastSeen) });
	const role = roleOf(roles, pc.grants ?? {});
	return (
		<li class={`host-pc${pc.online ? "" : " off"}`} id={`set-pc-${pc.id}`}>
			<div class="host-pc-head">
				<Icon name="computer" size={22} />
				{renaming ? (
					<form
						class="row host-pc-text"
						onSubmit={(e) => {
							e.preventDefault();
							void rename();
						}}>
						<input value={name} maxLength={40} aria-label={t("hosting.pc_name")} onInput={(e) => setName(e.currentTarget.value)} autoFocus />
						<button type="submit" class="btn primary">
							{t("hosting.save")}
						</button>
						<button
							type="button"
							class="btn ghost"
							onClick={() => {
								setRenaming(false);
								setName(pc.name);
							}}>
							{t("hosting.cancel")}
						</button>
					</form>
				) : (
					<div class="host-pc-text">
						<b>{pc.name}</b>
						<span class="hint">
							<Status online={pc.online} text={status} /> · {pc.os || "?"}
							{pc.version ? ` · ${pc.version}` : ""}
						</span>
						{older(pc.version, version) && <span class="hint host-warn">{t("hosting.pc_outdated", { name: pc.name, version })}</span>}
						<span class="hint">{allows(pc.name, pc.preset, pc.allowed)}</span>
						<span class="hint">{t("hosting.pc_role_here", { name: pc.name, role: t(ROLE_LABEL[role]) })}</span>
					</div>
				)}
				{!renaming && (
					<div class="row host-pc-actions">
						<button type="button" class="btn ghost" aria-expanded={grants} onClick={() => setGrants(!grants)}>
							{t("hosting.grants")}
							<Icon name={grants ? "chevron-up" : "chevron-down"} size={14} />
						</button>
						<button type="button" class="btn ghost" onClick={() => setRenaming(true)}>
							{t("hosting.rename")}
						</button>
						<button type="button" class="btn ghost" aria-expanded={!!again} onClick={() => void relink()}>
							{t("hosting.relink")}
						</button>
						<button type="button" class="mini danger" aria-label={t("hosting.remove")} title={t("hosting.remove")} onClick={() => setAsking(true)}>
							<Icon name="trash" size={16} />
						</button>
					</div>
				)}
			</div>
			{pc.pending && <p class="hint host-warn">{t("hosting.pc_pending", { what: t(POWER_LABEL[pc.pending.what] ?? "hosting.power_shutdown") })}</p>}
			{asking && (
				<div class="host-confirm" role="alert">
					<span>{t("hosting.remove_confirm", { name: pc.name })}</span>
					<div class="row">
						<button type="button" class="btn danger" onClick={() => void remove()}>
							{t("hosting.remove")}
						</button>
						<button type="button" class="btn ghost" onClick={() => setAsking(false)}>
							{t("hosting.cancel")}
						</button>
					</div>
				</div>
			)}
			{again && (
				<div class="host-pair" role="region" aria-label={t("hosting.relink")}>
					<PairCode
						pair={again}
						steps={t("hosting.relink_steps", { name: pc.name })}
						onAgain={() => void relink(true)}
						onClose={() => {
							setAgain(null);
							onChange();
						}}
					/>
				</div>
			)}
			{grants && (
				<Roles
					order={order}
					roles={roles}
					grants={pc.grants ?? {}}
					label={t("hosting.grants_of", { name: pc.name })}
					onRole={(r) => void grant({ role: r })}
					onGrant={(g, on) => void grant({ grants: { [g]: on } })}
				/>
			)}
		</li>
	);
}

function Security({ view, onChange }: { view: ServerView; onChange: () => void }) {
	const [current, setCurrent] = useState("");
	const [next, setNext] = useState("");
	const [open, setOpen] = useState(false);
	const change = async () => {
		try {
			await api("POST", "/api/admin/hosting/password", { current, password: next });
			setCurrent("");
			setNext("");
			setOpen(false);
			say(t("hosting.password_changed"));
			onChange();
		} catch (e) {
			say(reason(e));
		}
	};
	const closeAll = async () => {
		await api("POST", "/api/admin/hosting/sessions/close").catch(() => {});
		location.href = "/login";
	};
	const logout = async () => {
		await api("POST", "/api/logout").catch(() => {});
		location.href = "/login";
	};
	return (
		<Group id="server-security" title={t("hosting.security")} hint={t("hosting.security_hint")}>
			<Setting label={t("hosting.admin_from")} hint={t(SCOPE_LABEL[view.scope] ?? "hosting.scope_lan")}>
				<span />
			</Setting>
			<Setting label={t("hosting.fingerprint")} hint={t("hosting.fingerprint_hint")} stack>
				<code class="host-fp">{view.fingerprint}</code>
			</Setting>
			<Setting label={t("hosting.sessions")} hint={t("hosting.sessions_count", { n: view.sessions })}>
				<div class="row">
					<button type="button" class="btn" onClick={() => void logout()}>
						{t("hosting.logout")}
					</button>
					<button type="button" class="btn danger" onClick={() => void closeAll()}>
						{t("hosting.close_sessions")}
					</button>
				</div>
			</Setting>
			<Setting label={t("hosting.password")} hint={t("hosting.password_hint")} stack={open}>
				{open ? (
					<form
						class="host-password"
						onSubmit={(e) => {
							e.preventDefault();
							void change();
						}}>
						<input
							type="password"
							autoComplete="current-password"
							placeholder={t("hosting.password_current")}
							aria-label={t("hosting.password_current")}
							value={current}
							onInput={(e) => setCurrent(e.currentTarget.value)}
							required
						/>
						<input
							type="password"
							autoComplete="new-password"
							minLength={10}
							placeholder={t("hosting.password_new")}
							aria-label={t("hosting.password_new")}
							value={next}
							onInput={(e) => setNext(e.currentTarget.value)}
							required
						/>
						<div class="row">
							<button type="submit" class="btn primary">
								{t("hosting.save")}
							</button>
							<button type="button" class="btn ghost" onClick={() => setOpen(false)}>
								{t("hosting.cancel")}
							</button>
						</div>
					</form>
				) : (
					<button type="button" class="btn" onClick={() => setOpen(true)}>
						{t("hosting.password_change")}
					</button>
				)}
			</Setting>
		</Group>
	);
}

function startSteps(view: ServerView, screens: number) {
	return { link: view.pcs.length > 0 && view.filled, screen: screens > 0, timezone: view.start.timezone };
}

function Checklist({ view, screens, refresh }: { view: ServerView; screens: number; refresh: () => void }) {
	const offset = view.timezone.offset.replace(/^([+-]\d\d)(\d\d)$/, "UTC$1:$2");
	const done = startSteps(view, screens);
	const tick = async (body: object) => {
		try {
			await api("PUT", "/api/admin/hosting/start", body);
			refresh();
		} catch (e) {
			say(reason(e));
		}
	};
	const steps: { done: boolean; title: string; children: ComponentChildren }[] = [
		{ done: done.link, title: t("hosting.start_link"), children: <span class="hint">{t(view.pcs.length ? "hosting.start_link_copy" : "hosting.start_link_hint")}</span> },
		{
			done: done.screen,
			title: t("hosting.start_screen"),
			children: (
				<div class="host-start-screen">
					<img src={`/api/admin/qr?ip=${encodeURIComponent(view.address)}`} width={96} height={96} alt={t("hosting.start_screen_qr")} />
					<div>
						<span class="hint">{t("hosting.start_screen_hint")}</span>
						<Copy value={view.display_url} label={t("hosting.display_address")} />
					</div>
				</div>
			),
		},
		{
			done: done.timezone,
			title: t("hosting.start_timezone"),
			children: (
				<>
					<span class="hint">{t("hosting.start_timezone_hint", { zone: `${view.timezone.name} (${offset})` })}</span>
					{!done.timezone && (
						<div class="row">
							<button type="button" class="btn" onClick={() => void tick({ timezone: true })}>
								<Icon name="check" size={16} />
								{t("hosting.start_timezone_ok")}
							</button>
						</div>
					)}
				</>
			),
		},
	];
	return (
		<Group id="server-start" title={t("hosting.start")} hint={t("hosting.start_hint_all")}>
			<ol class="host-start">
				{steps.map((s, i) => (
					<li key={s.title} class={s.done ? "done" : ""}>
						<span class="host-start-mark" aria-hidden="true">
							{s.done ? <Icon name="check" size={14} /> : i + 1}
						</span>
						<div>
							<b>
								{s.title}
								{s.done && <span class="hint"> · {t("hosting.result_ok")}</span>}
							</b>
							{!s.done && s.children}
						</div>
					</li>
				))}
			</ol>
			<div class="row">
				<button type="button" class="btn ghost" onClick={() => void tick({ dismissed: true })}>
					{t("hosting.start_dismiss")}
				</button>
			</div>
		</Group>
	);
}

function ServerName({ view, onChange }: { view: ServerView; onChange: () => void }) {
	const [name, setName] = useState<string | null>(null);
	const save = async () => {
		try {
			await api("PUT", "/api/admin/hosting/name", { name });
			setName(null);
			onChange();
		} catch (e) {
			say(reason(e));
		}
	};
	return (
		<Setting label={t("hosting.server_name")} hint={t("hosting.server_name_hint")} stack={name !== null}>
			{name === null ? (
				<div class="row">
					<b>{view.name}</b>
					<button type="button" class="btn ghost" onClick={() => setName(view.name)}>
						{t("hosting.rename")}
					</button>
				</div>
			) : (
				<form
					class="row"
					onSubmit={(e) => {
						e.preventDefault();
						void save();
					}}>
					<input value={name} maxLength={40} aria-label={t("hosting.server_name")} onInput={(e) => setName(e.currentTarget.value)} autoFocus />
					<button type="submit" class="btn primary">
						{t("hosting.save")}
					</button>
					<button type="button" class="btn ghost" onClick={() => setName(null)}>
						{t("hosting.cancel")}
					</button>
				</form>
			)}
		</Setting>
	);
}

function ServerPanel({ view, refresh, onScreens }: { view: ServerView; refresh: () => void; onScreens?: (tab?: ScreensTab) => void }) {
	const screens = view.overview.server.devices.length + view.overview.pcs.reduce((n, pc) => n + pc.devices.length, 0);
	const starting = !view.start.dismissed && !Object.values(startSteps(view, screens)).every(Boolean);
	return (
		<>
			{view.shared && (
				<div class="host-note host-topology" role="note">
					<Icon name="computer" size={20} />
					<span>
						<b>{t("hosting.topology_relay")}</b>
						<span class="hint">{t("hosting.topology_relay_hint", { ip: view.shared })}</span>
					</span>
				</div>
			)}
			{starting && <Checklist view={view} screens={screens} refresh={refresh} />}
			<Group id="linked-pcs" title={t("hosting.pcs")} hint={t("hosting.pcs_hint")}>
				<ServerName view={view} onChange={refresh} />
				{view.pcs.length ? (
					<ul class="host-pcs">
						{view.pcs.map((pc) => (
							<PCRow key={pc.id} pc={pc} order={view.grants} roles={view.roles} version={view.version} onChange={refresh} />
						))}
					</ul>
				) : (
					<p class="hint host-empty">{t("hosting.pcs_empty")}</p>
				)}
				<PairPC order={view.grants} roles={view.roles} first={!view.pcs.length} onDone={refresh} />
			</Group>
			<WhereToShow view={view} address={!starting} onScreens={onScreens} />
			<Group id="server-screens" title={t("access.screens_title")} hint={t("access.screens_hint")}>
				<Screens adder go={(tab) => onScreens?.(tab)} />
			</Group>
			<Fold id="server-log" title={t("hosting.log")} hint={t("hosting.log_hint")} count={view.log.length}>
				<Log entries={view.log} server />
			</Fold>
			<Security view={view} onChange={refresh} />
		</>
	);
}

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

function LinkPanel({ view, refresh, onScreens }: { view: LinkView; refresh: () => void; onScreens?: (tab?: ScreensTab) => void }) {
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

export function Hosting({ onScreens }: { onScreens?: (tab?: ScreensTab) => void }) {
	const [view, setView] = useState<ServerView | { mode: "local"; link: LinkView } | null>(null);
	const [failed, setFailed] = useState<string | null>(null);
	const [tick, setTick] = useState(0);
	const refresh = () => setTick((n) => n + 1);
	useEffect(() => {
		let alive = true;
		const load = () =>
			api("GET", "/api/admin/hosting").then(
				(v) => {
					if (alive) {
						setView(v);
						setFailed(null);
					}
				},
				(e) => alive && setFailed(reason(e))
			);
		void load();
		const id = setInterval(() => document.visibilityState === "visible" && void load(), 4000);
		return () => {
			alive = false;
			clearInterval(id);
		};
	}, [tick]);
	if (failed && !view)
		return (
			<p class="host-error" role="alert">
				{failed}
			</p>
		);
	if (!view)
		return (
			<p class="hint" role="status">
				{t("hosting.loading")}
			</p>
		);
	return view.mode === "server" ? <ServerPanel view={view} refresh={refresh} onScreens={onScreens} /> : <LinkPanel view={view.link} refresh={refresh} onScreens={onScreens} />;
}

export const hostingTab = () => (hosting.value === "server" ? "hosting.tab_server" : "hosting.tab_linked");
