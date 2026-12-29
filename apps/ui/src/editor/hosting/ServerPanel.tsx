import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say } from "../../core/store";
import { GRANT_HINT, GRANT_LABEL, Screens, type Grants, type Overview, type ScreensTab } from "../screens/DeviceMap";
import { Group, Setting, Switch } from "../ui";
import { allows, Fold, Log, POWER_LABEL, reason, ROLE_LABEL, roleOf, Status, when, type Entry, type Rights } from "./shared";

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
export type ServerView = {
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

const ROLE_HINT: Record<string, string> = {
	screens: "hosting.role_screens_hint",
	editor: "hosting.role_editor_about",
	admin: "hosting.role_admin_about",
	custom: "hosting.role_custom_hint",
};

const SCOPE_LABEL: Record<string, string> = { lan: "hosting.scope_lan", any: "hosting.scope_any", local: "hosting.scope_local" };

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

export function ServerPanel({ view, refresh, onScreens }: { view: ServerView; refresh: () => void; onScreens?: (tab?: ScreensTab) => void }) {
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
