import { useCallback, useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import {
	deviceAddress,
	deviceLabel,
	getAccess,
	getSettings,
	saveSettings,
	settleMoved,
	type AccessState,
	type Can,
	type Client,
	type Moved,
	type Network,
	type Others,
	type Settings,
	type SettingsView,
} from "../core/server";
import { api, deck, hosting, say } from "../core/store";
import { tilesOf } from "./model";
import { CAN_LABEL, openScreen, ScreenDialog, screenSummary } from "./ScreenDialog";
import { Select } from "./ui";

const sv = () => (hosting.value === "server" ? "_server" : "");

const OTHERS: { value: Others; label: string; hint: string }[] = [
	{ value: "none", label: "access.no_one", hint: "access.other_devices_get_an_error_page" },
	{ value: "view", label: CAN_LABEL.view, hint: "access.any_device_on_your_network_can_see" },
	{ value: "control", label: CAN_LABEL.control, hint: "access.any_device_on_your_network_can_press" },
];

export function useAccess(every = 2000, enabled = true) {
	const [state, setState] = useState<AccessState>({ refused: [], connected: [] });
	const [revision, setRevision] = useState(0);
	const refresh = useCallback(() => setRevision((n) => n + 1), []);
	useEffect(() => {
		if (!enabled) return;
		let alive = true;
		const poll = () =>
			getAccess()
				.then((s) => alive && setState(s))
				.catch(() => {});
		void poll();
		const id = setInterval(poll, every);
		return () => {
			alive = false;
			clearInterval(id);
		};
	}, [every, enabled, revision]);
	return [state, refresh] as const;
}

/** The right offered first to a new screen: its pages have buttons or controls, so a screen that only shows would press in vain.
 * On a server it starts at view: a screen there can reach every linked PC, its power keys included.
 * shortcut: looks at every page of the deck being edited, not the ones this screen will show, and only at buttons and sliders. */
function suggestedCan(): Can {
	if (hosting.value === "server") return "view";
	const pages = (deck.value?.pages ?? []).filter((p) => p.target !== "streamdeck");
	return pages.some((p) => tilesOf(p).some((w) => w.actions?.length || w.hold?.length || w.control)) ? "control" : "view";
}

export function Allow({ label, busy, onAllow }: { label: string; busy: boolean; onAllow: (can: Can) => void }) {
	const [can, setCan] = useState<Can>(suggestedCan);
	return (
		<span class="row access-allow">
			<button type="button" class="btn primary" disabled={busy} aria-label={t("access.allow_ip", { ip: label })} onClick={() => onAllow(can)}>
				<Icon name="plus" size={14} />
				{t("access.allow")}
			</button>
			<Select
				label={t("access.allow_can", { ip: label })}
				value={can}
				options={(["view", "control"] as const).map((c) => ({ value: c, label: t(CAN_LABEL[c]) }))}
				onChange={(c) => setCan(c as Can)}
			/>
		</span>
	);
}

function SameDevice({ device, onDone }: { device: Moved; onDone: () => void }) {
	const [busy, setBusy] = useState(false);
	const answer = async (same: boolean) => {
		setBusy(true);
		try {
			const { ok } = await settleMoved(device.ip, same);
			if (ok && same) say(t("access.moved_done", { name: device.name }));
			onDone();
		} catch (e) {
			say((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<>
			<span class="access-ask-text">
				<b>{t("access.moved_title", { name: device.name })}</b>
				<span class="hint">{t("access.moved_body", { ip: device.ip, old: device.from })}</span>
			</span>
			<div class="row">
				<button type="button" class="btn primary" disabled={busy} onClick={() => void answer(true)}>
					{t("access.moved_yes")}
				</button>
				<button type="button" class="btn ghost" disabled={busy} onClick={() => void answer(false)}>
					{t("access.moved_no")}
				</button>
			</div>
		</>
	);
}

const ignored = new Set<string>();

export function AccessAsks() {
	const [request, setRequest] = useState<{ ip: string; label: string } | null>(null);
	const [moved, setMoved] = useState<Moved | null>(null);
	const [busy, setBusy] = useState(false);
	useEffect(() => {
		let alive = true;
		const poll = () => {
			if (document.visibilityState !== "visible") return;
			getAccess()
				.then((s) => {
					const ip = s.refused.find((x) => !ignored.has(x) && x !== s.shared);
					if (alive) setMoved(s.moved?.[0] ?? null);
					if (alive) setRequest(ip ? { ip, label: deviceLabel(ip, s.names?.[ip]) } : null);
				})
				.catch(() => {});
		};
		poll();
		const id = setInterval(poll, 10000);
		document.addEventListener("visibilitychange", poll);
		return () => {
			alive = false;
			clearInterval(id);
			document.removeEventListener("visibilitychange", poll);
		};
	}, []);
	if (moved)
		return (
			<div class="access-ask" role="alert">
				<SameDevice key={moved.ip} device={moved} onDone={() => setMoved(null)} />
			</div>
		);
	if (!request) return null;
	const { ip, label } = request;
	const allow = async (can: Can) => {
		setBusy(true);
		try {
			const { settings } = await getSettings();
			await saveSettings({ clients: [...settings.clients.filter((c) => c.ip !== ip), { ip, can }] });
			say(t(can === "control" ? `access.ip_can_now_control${sv()}` : "access.ip_can_now_view", { ip: label }));
			setRequest(null);
		} catch (e) {
			say((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<div class="access-ask" role="alert">
			<span class="access-ask-text">
				<b>{t("access.ip_wants_to_connect", { ip: label })}</b>
				<span class="hint">{t(`access.shows_or_controls_short${sv()}`)}</span>
			</span>
			<div class="row">
				<Allow key={ip} label={label} busy={busy} onAllow={(can) => void allow(can)} />
				<button
					type="button"
					class="mini"
					aria-label={t("access.not_now")}
					title={t("access.not_now")}
					onClick={() => {
						ignored.add(ip);
						setRequest(null);
					}}>
					<Icon name="x" size={14} />
				</button>
			</div>
		</div>
	);
}

export function connections(net: Network | null, s: Settings) {
	const byName = new Map<string, string[]>();
	for (const i of net?.interfaces ?? []) byName.set(i.name, [...(byName.get(i.name) ?? []), i.ip]);
	const chosen = s.interfaces.length ? s.interfaces : s.pc_ip === "auto" ? [] : [...byName].filter(([, ips]) => ips.includes(s.pc_ip)).map(([n]) => n);
	for (const n of chosen) if (!byName.has(n)) byName.set(n, []);
	return { list: [...byName].map(([name, ips]) => ({ name, ips })), chosen };
}

export function usePhoneAddress(net: Network | null) {
	const [picked, pick] = useState("");
	const list = net?.addresses ?? [];
	const ip = list.includes(picked) ? picked : list.includes(location.hostname) ? location.hostname : list[0];
	const picker = list.length > 1 && (
		<div class="segmented small phone-address" role="radiogroup" aria-label={t("access.network_to_show")}>
			{list.map((a) => (
				<button type="button" key={a} role="radio" aria-checked={a === ip} class={a === ip ? "on" : ""} title={a} onClick={() => pick(a)}>
					{net?.interfaces.find((i) => i.ip === a)?.name ?? a}
				</button>
			))}
		</div>
	);
	return { ip, picker, qr: `/api/admin/qr${ip ? `?ip=${encodeURIComponent(ip)}` : ""}` };
}

export function pageAddress(view: SettingsView, detected?: string) {
	const s = view.settings;
	const ip = s.pc_ip === "auto" ? (detected ?? view.running.pc_ip) : s.pc_ip;
	return `http://${ip}:${s.port}/`;
}

export function WebAddress({ view, detected, bare }: { view: SettingsView; detected?: string; bare?: boolean }) {
	const url = pageAddress(view, detected);
	const [copied, setCopied] = useState(false);
	const copy = async () => {
		await navigator.clipboard.writeText(url);
		setCopied(true);
		setTimeout(() => setCopied(false), 1600);
	};
	const later = view.restart || view.settings.port !== view.running.port;
	return (
		<div class="field access-address">
			{!bare && <span class="label">{t("access.address_to_open")}</span>}
			<div class="row access-url">
				<input readOnly value={url} aria-label={t("access.address_to_open")} onFocus={(e) => e.currentTarget.select()} />
				<button type="button" class="btn" onClick={() => void copy()}>
					<Icon name={copied ? "check" : "copy"} size={16} />
					{copied ? t("access.copied") : t("access.copy")}
				</button>
			</div>
			<span class="hint">{later ? t("access.it_will_work_after_dashhub_restarts") : t(`access.open_it_in_the_browser_of${sv()}`)}</span>
		</div>
	);
}

type AccessProps = { settings: Settings; live: AccessState; onSave: (patch: Partial<Settings>) => Promise<unknown>; refresh: () => void };

function useClients(onSave: AccessProps["onSave"], refresh: () => void) {
	const [busy, setBusy] = useState(false);
	const put = async (next: (saved: Client[]) => Client[]) => {
		setBusy(true);
		try {
			const { settings: saved } = await getSettings();
			const ok = (await onSave({ clients: next(saved.clients) })) !== false;
			if (ok) refresh();
			return ok;
		} catch (e) {
			say((e as Error).message);
			return false;
		} finally {
			setBusy(false);
		}
	};
	const allow = (ip: string, can: Can = "view") => put((saved) => (saved.some((c) => c.ip === ip) ? saved : [...saved, { ip, can }]));
	return { busy, setBusy, put, allow };
}

export function AccessAsking({ settings, live, onSave, refresh, waiting }: AccessProps & { waiting?: boolean }) {
	const { busy, allow } = useClients(onSave, refresh);
	const clients = live.clients ?? settings.clients;
	const asking = live.refused.filter((ip) => !settings.casts.some((c) => c.ip === ip) && !clients.some((c) => c.ip === ip));
	const label = (ip: string) => deviceLabel(ip, live.names?.[ip]);
	return (
		<>
			{live.moved?.map((m) => (
				<div class="field access-asks" role="alert" key={m.ip}>
					<SameDevice device={m} onDone={refresh} />
				</div>
			))}
			{asking.length > 0 ? (
				<div class="field access-asks" aria-live="polite">
					<span class="label">{t("access.tried_to_connect")}</span>
					<ul class="access-asking">
						{asking.map((ip) => (
							<li key={ip} id={`set-device-${ip}`}>
								<b>{label(ip)}</b>
								<Allow label={label(ip)} busy={busy} onAllow={(can) => void allow(ip, can)} />
							</li>
						))}
					</ul>
					{asking.includes(live.shared ?? "") && (
						<p class="hint warn" role="note">
							{t("access.shared_address", { ip: live.shared! })}
						</p>
					)}
				</div>
			) : (
				waiting && (
					<p class="hint pair-waiting" role="status">
						<span class="pair-pulse" aria-hidden="true" />
						{t("settings.connect_waiting")}
					</p>
				)
			)}
		</>
	);
}

export function AccessList({
	settings,
	live,
	onSave,
	refresh,
	bare,
}: AccessProps & { bare?: boolean }) {
	const [draft, setDraft] = useState("");
	const { busy, setBusy, put, allow } = useClients(onSave, refresh);
	const [risky, setRisky] = useState(false);
	const [open, setOpen] = useState<string | null>(null);
	const clients: NonNullable<AccessState["clients"]> = live.clients ?? settings.clients;
	const label = (ip: string, name?: string) => deviceLabel(ip, name || live.names?.[ip]);
	const editing = clients.find((c) => c.ip === open);
	const asked = openScreen.value;
	useEffect(() => {
		const ip = asked?.startsWith("b:") && asked.slice(2);
		if (ip && clients.some((c) => c.ip === ip)) {
			setOpen(ip);
			openScreen.value = null;
		}
	}, [asked, clients]);
	const add = async () => {
		const ip = draft.trim().toLowerCase();
		if (!deviceAddress(ip)) return;
		if (clients.some((c) => c.ip === ip)) {
			setOpen(ip);
			setDraft("");
		} else if (await allow(ip)) setDraft("");
	};
	const others = OTHERS.find((o) => o.value === settings.others) ?? OTHERS[0];

	return (
		<div class="access">
			<div class="access-list" role="list">
				{!bare &&
					settings.casts.map((c) => (
						<div class="access-row" role="listitem" key={c.ip}>
							<span class={`access-dot${live.connected.includes(c.ip) ? " on" : ""}`} />
							<span class="access-ip">{label(c.ip, c.name)}</span>
							<span class="access-note">{t("access.cast_shows_and_controls")}</span>
						</div>
					))}
				{!bare &&
					clients.map((c) => {
						const on = live.connected.includes(c.ip);
						const name = label(c.ip, c.name);
						return (
							<div role="listitem" key={c.ip} id={`set-device-${c.ip}`} class="access-row cast-row">
								<button type="button" class="cast-open" aria-haspopup="dialog" onClick={() => setOpen(c.ip)}>
									<span class={`access-dot${on ? " ok" : ""}`} />
									<span class="cast-name">
										<strong>{name}</strong>
										<span>{screenSummary(c, c.companionId ? "companion" : "browser", c.companionId ? `a:${c.companionId}` : `b:${c.ip}`)}</span>
										{c.ip === live.shared && <span class="hint warn">{t("access.shared_address", { ip: c.ip })}</span>}
									</span>
								</button>
								<span class={`cast-link${on ? " ok" : ""}`} role="status">
									{t(on ? "access.connected" : "access.not_connected")}
								</span>
								<button
									type="button"
									class="mini"
									aria-label={t("settings.manage_name", { name })}
									title={t("settings.manage_name", { name })}
									onClick={() => setOpen(c.ip)}>
									<Icon name="settings" size={16} />
								</button>
							</div>
						);
					})}
				{!bare && !clients.length && !settings.casts.length && <p class="hint access-empty">{t("access.no_device_allowed_yet")}</p>}
			</div>

			{!bare && <AccessAsking settings={settings} live={live} onSave={onSave} refresh={refresh} />}

			<div class="field">
				<label class="label" for="access-ip">
					{t("access.device_address")}
				</label>
				<form
					class="row"
					onSubmit={(e) => {
						e.preventDefault();
						void add();
					}}>
					<input id="access-ip" placeholder="192.168.1.30" value={draft} onInput={(e) => setDraft(e.currentTarget.value)} />
					<button type="submit" class="btn" disabled={busy || !deviceAddress(draft.trim())}>
						<Icon name="plus" size={16} />
						{t("access.add")}
					</button>
				</form>
			</div>
			{editing && (
				<ScreenDialog
					key={`${editing.ip}:${editing.companionId ?? ""}`}
					kind={editing.companionId ? "companion" : "browser"}
					device={editing.companionId ? `a:${editing.companionId}` : `b:${editing.ip}`}
					title={label(editing.ip, editing.name)}
					value={editing}
					defaultBackup={settings.display_failover}
					suggest={live.names?.[editing.ip]}
					busy={busy}
					onClose={() => setOpen(null)}
					removeLabel={t("access.remove_ip", { ip: editing.ip })}
					onRemove={
						editing.companionId
							? undefined
							: () => {
									void put((saved) => saved.filter((x) => x.ip !== editing.ip)).then((ok) => {
										if (ok) setOpen(null);
									});
								}
					}
					onSave={async ({ name, ...patch }) => {
						if (editing.companionId) {
							setBusy(true);
							try {
								if (name) await api("PUT", "/api/admin/devices/name", { device: `a:${editing.companionId}`, name });
								await api("PATCH", `/api/admin/companion/${encodeURIComponent(editing.companionId)}`, { screen: patch });
								refresh();
								setOpen(null);
							} catch (e) {
								say((e as Error).message);
							} finally {
								setBusy(false);
							}
						} else if (await put((saved) => saved.map((x) => (x.ip === editing.ip ? { ...x, ...patch, name: name ?? x.name, can: patch.can ?? x.can } : x)))) {
							setOpen(null);
						}
					}}
				/>
			)}
			<ul class="hint access-cans">
				<li>
					<b>{t("access.can_label", { label: t(CAN_LABEL.view) })}</b> {t("access.view_means")}
				</li>
				<li>
					<b>{t("access.can_label", { label: t(CAN_LABEL.control) })}</b> {t(`access.control_means${sv()}`)}
				</li>
			</ul>

			<div class="field" id="set-others">
				<span class="label">{t("access.every_other_device_on_the_network")}</span>
				<div class="segmented" role="radiogroup" aria-label={t("access.every_other_device_on_the_network")}>
					{OTHERS.map((o) => (
						<button
							type="button"
							key={o.value}
							role="radio"
							aria-checked={settings.others === o.value}
							class={settings.others === o.value ? "on" : ""}
							disabled={busy}
							onClick={() => {
								setRisky(o.value === "control" && settings.others !== "control");
								if (o.value !== "control") void onSave({ others: o.value });
							}}>
							{t(o.label)}
						</button>
					))}
				</div>
				{risky ? (
					<div class="access-risk" role="alert">
						<span class="hint warn">{t(`access.any_device_on_your_network_can_press${sv()}`)}</span>
						<div class="row">
							<button type="button" class="btn danger" disabled={busy} onClick={() => void onSave({ others: "control" }).then(() => setRisky(false))}>
								{t(`access.let_every_device_control_this_pc${sv()}`)}
							</button>
							<button type="button" class="btn ghost" onClick={() => setRisky(false)}>
								{t("access.cancel")}
							</button>
						</div>
					</div>
				) : (
					<span class={`hint${settings.others === "control" ? " warn" : ""}`}>{t(others.value === "control" ? `${others.hint}${sv()}` : others.hint)}</span>
				)}
			</div>
		</div>
	);
}
