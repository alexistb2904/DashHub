import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { checkPort, getNetwork, getSettings, restartAndOpen, saveSettings, type AccessState, type Network, type Settings, type SettingsView } from "../core/server";
import { api, deck, deckRev, editingServer, hosting, pageIndex, say, type Deck as DeckConfig } from "../core/store";
import { AccessAsking, AccessList, connections, usePhoneAddress, WebAddress } from "./Access";
import { CastScreens } from "./Cast";
import { reach, Screens, type ScreensTab } from "./DeviceMap";
import { mutate, saving, selected } from "./model";
import { PinCode } from "./Pin";
import { openScreen } from "./ScreenDialog";
import { Group, Select, Setting, Switch } from "./ui";
import { StarProject } from "./WhatsNew";

type Checks = { automations: number; system: number; focus: number };
type Speed = Checks & { id: "minimal" | "light" | "balanced" | "fast" | "custom"; profile?: string };

// Mirrors CHECKS and CUSTOM_RANGE in server/dashhub/deck.py and the screen's own check in deck/Deck.tsx.
const PRESETS: Speed[] = [
	{ id: "minimal", profile: "≈ 5", automations: 3, system: 5, focus: 2 },
	{ id: "light", profile: "≈ 2", automations: 1, system: 2, focus: 1 },
	{ id: "balanced", profile: "< 1", automations: 0.5, system: 1, focus: 0.25 },
	{ id: "fast", profile: "≈ 0.5", automations: 0.25, system: 0.5, focus: 0.1 },
];
const RANGE: Record<keyof Checks, [number, number]> = { automations: [0.1, 60], system: [0.25, 60], focus: [0.05, 60] };

const seconds = (n: number) => `${n.toLocaleString(locale())} s`;
const tick = (s: Checks) => Math.min(Math.max(s.focus * 1.5, 0.25), 3);

function profileTime(s: Speed) {
	if (s.profile) return s.profile.replace(/[\d.]+/, (n) => seconds(Number(n)));
	const guess = tick(s) * 1.5 + s.focus / 2;
	return guess < 1 ? `< ${seconds(1)}` : `≈ ${seconds(Math.round(guess))}`;
}

function load(s: Checks) {
	const busiest = Math.min(s.system, s.automations * 2, s.focus * 4);
	return busiest >= 4 ? 1 : busiest >= 2 ? 2 : busiest >= 1 ? 3 : 4;
}

function Seconds({ field, value, label }: { field: keyof Checks; value: number; label: string }) {
	const save = (input: HTMLInputElement) => {
		const n = Number(input.value.replace(",", "."));
		const [lo, hi] = RANGE[field];
		const next = input.value.trim() && Number.isFinite(n) ? Math.min(Math.max(n, lo), hi) : value;
		input.value = next.toLocaleString(locale());
		if (next !== value)
			mutate((d) => {
				d.checks_custom = { ...d.checks_custom, [field]: next };
			});
	};
	return (
		<label class="speed-input">
			<input
				type="text"
				inputMode="decimal"
				value={value.toLocaleString(locale())}
				aria-label={label}
				onChange={(e) => save(e.currentTarget)}
				onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
			/>
			<span aria-hidden="true">s</span>
		</label>
	);
}

export function CheckSpeed() {
	const now = deck.value?.checks ?? "balanced";
	const speeds: Speed[] = [...PRESETS, { ...PRESETS[2], ...deck.value?.checks_custom, id: "custom", profile: undefined }];
	const pick = (s: Speed["id"]) => {
		if (s !== now)
			mutate((d) => {
				if (s === "balanced") delete d.checks;
				else d.checks = s;
			});
	};
	const row = (label: string, cell: (s: Speed) => ComponentChildren, cls = "") => (
		<tr class={cls}>
			<th scope="row">{t(label)}</th>
			{speeds.map((s) => (
				<td key={s.id} class={now === s.id ? "on" : ""} onClick={() => pick(s.id)}>
					{cell(s)}
				</td>
			))}
		</tr>
	);
	const value = (field: keyof Checks, label: string) =>
		row(label, (s) => (s.id === "custom" && now === "custom" ? <Seconds field={field} value={s[field]} label={t(label)} /> : seconds(s[field])));
	return (
		<Setting id="speed" stack label={t("setup.check_speed")} hint={t(`setup.check_${now}_hint`)} info={t("setup.speed_events")}>
			<table class="speeds" aria-label={t("setup.check_speed")}>
				<thead>
					<tr>
						<td />
						{speeds.map((s) => (
							<th key={s.id} scope="col" class={now === s.id ? "on" : ""}>
								<button type="button" aria-pressed={now === s.id} onClick={() => pick(s.id)}>
									{t(`setup.check_${s.id}`)}
								</button>
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{row("setup.speed_profile", profileTime, "lead")}
					{row("setup.speed_checked_every", () => null, "group")}
					{value("automations", "setup.speed_automations")}
					{value("focus", "setup.speed_focus")}
					{value("system", hosting.value === "server" ? "setup.speed_stats_server" : "setup.speed_stats")}
					{row(
						hosting.value === "server" ? "setup.speed_load_server" : "setup.speed_load",
						(s) => (
							<span class="pips" role="img" aria-label={t("setup.speed_load_of", { n: load(s) })}>
								{[1, 2, 3, 4].map((i) => (
									<i key={i} class={i <= load(s) ? "lit" : ""} />
								))}
							</span>
						),
						"load"
					)}
				</tbody>
			</table>
		</Setting>
	);
}

type Save = (patch: Parameters<typeof saveSettings>[0]) => Promise<boolean>;

function useSettings() {
	const [view, setView] = useState<SettingsView | null>(null);
	useEffect(() => {
		void getSettings().then(setView);
	}, []);
	const save: Save = async (patch) => {
		try {
			setView(await saveSettings(patch));
			return true;
		} catch (e) {
			say((e as Error).message);
			return false;
		}
	};
	return { view, save };
}

function Previous() {
	const [kept, setKept] = useState<{ pages?: number; saved?: number } | null>(null);
	const [busy, setBusy] = useState(false);
	const load = () => void api<{ pages?: number; saved?: number }>("GET", "/api/admin/deck/backup").then(setKept, () => setKept(null));
	useEffect(load, []);
	if (!kept?.pages) return null;
	const when = new Date(kept.saved! * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" });
	const bring = async () => {
		setBusy(true);
		try {
			const out = await api<{ deck: DeckConfig; rev: string }>("POST", "/api/admin/deck/backup");
			deckRev.value = out.rev;
			deck.value = out.deck;
			pageIndex.value = 0;
			selected.value = null;
			saving.value = "saved";
			say(t("settings.previous_back"));
			load();
		} catch (e) {
			say((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<Setting
			id="previous"
			label={t("settings.previous_pages")}
			hint={t(kept.pages > 1 ? "settings.previous_pages_hint" : "settings.previous_page_hint", { n: kept.pages, when })}>
			<button type="button" class="btn" disabled={busy || saving.value === "saving"} onClick={() => void bring()}>
				<Icon name="history" size={16} />
				{t("settings.previous_bring")}
			</button>
		</Setting>
	);
}

function Reset() {
	const [confirm, setConfirm] = useState(false);
	const [restoring, setRestoring] = useState(false);
	async function restore() {
		setRestoring(true);
		try {
			const restored = await api<{ deck: DeckConfig; rev: string }>("POST", "/api/admin/deck/restore");
			deckRev.value = restored.rev;
			pageIndex.value = 0;
			selected.value = null;
			deck.value = restored.deck;
			saving.value = "saved";
			setConfirm(false);
			say(t("editor.default_layout_restored"));
		} catch (e) {
			say((e as Error).message);
		} finally {
			setRestoring(false);
		}
	}
	return (
		<Group icon="history" title={t("settings.start_over")}>
			{hosting.value !== "server" && (
				<Setting id="setup-again" label={t("setup.run_setup_again")} hint={editingServer ? t("editor.this_pc_only_hint") : t("setup.run_setup_again_hint")}>
					{!editingServer && (
						<a class="btn" href="/setup?step=apps">
							<Icon name="star" size={16} />
							{t("setup.run_setup_again")}
						</a>
					)}
				</Setting>
			)}
			<Setting id="restore" label={t("editor.restore_default_layout")} hint={editingServer ? t("editor.this_pc_only_hint") : t("editor.restore_default_layout_hint")}>
				{editingServer ? null : confirm ? (
					<div class="row">
						<button type="button" class="btn" disabled={restoring} onClick={() => setConfirm(false)}>
							{t("access.cancel")}
						</button>
						<button type="button" class="btn danger" disabled={restoring || saving.value === "saving"} onClick={() => void restore()}>
							{restoring ? t("editor.restoring_layout") : t("editor.confirm_restore_layout")}
						</button>
					</div>
				) : (
					<button type="button" class="btn" onClick={() => setConfirm(true)}>
						<Icon name="refresh" size={16} />
						{t("settings.restore")}
					</button>
				)}
			</Setting>
			{!editingServer && <Previous />}
		</Group>
	);
}

export function General({ onTutorials }: { onTutorials: () => void }) {
	const { view, save } = useSettings();
	if (!view) return null;
	const s = view.settings;
	return (
		<>
			<Group>
				<Setting label={t("tour.title")} hint={t("settings.about_tutorials")}>
					<button type="button" class="btn" aria-label={`${t("editor.open_hub")}: ${t("tour.title")}`} onClick={onTutorials}>
						<Icon name="play" size={16} />
						{t("editor.open_hub")}
					</button>
				</Setting>
			</Group>
			<Group icon="globe" title={t("settings.language_keyboard")}>
				<Setting id="language" label={t("setup.language")}>
					<Select
						label={t("setup.language")}
						value={s.language}
						options={[
							{ value: "auto", label: t("setup.same_as_the_system_lang", { lang: view.languages[view.system_language] ?? view.system_language }) },
							...Object.entries(view.languages).map(([value, label]) => ({ value, label })),
						]}
						onChange={(language) => void save({ language })}
					/>
				</Setting>
				<Setting id="time-format" label={t("setup.time_format")}>
					<Select
						label={t("setup.time_format")}
						value={s.time_format}
						options={[
							{ value: "auto", label: t("setup.time_format_auto") },
							{ value: "24", label: t("hub.24_hour") },
							{ value: "12", label: t("hub.12_hour") },
						]}
						onChange={(time_format) => void save({ time_format: time_format as Settings["time_format"] })}
					/>
				</Setting>
				<Setting id="keyboard" label={t("setup.screen_keyboard")} hint={t("setup.screen_keyboard_hint")}>
					<Select
						label={t("setup.screen_keyboard")}
						value={s.keyboard}
						options={[
							{ value: "auto", label: t("setup.keyboard_auto") },
							{ value: "azerty", label: "AZERTY", hint: t("setup.keyboard_french") },
							{ value: "qwerty", label: "QWERTY", hint: t("setup.keyboard_english") },
							{ value: "qwertz", label: "QWERTZ", hint: t("setup.keyboard_german") },
						]}
						onChange={(keyboard) => void save({ keyboard: keyboard as Settings["keyboard"] })}
					/>
				</Setting>
			</Group>
			{view.managed && (
				<Group icon="power" title={t("settings.startup")}>
					<Setting id="autostart" label={t("setup.start_dashhub_when_you_sign_in")} hint={t("settings.autostart_hint")}>
						<Switch checked={s.autostart} label={t("setup.start_dashhub_when_you_sign_in")} onChange={(autostart) => void save({ autostart })} />
					</Setting>
				</Group>
			)}
			<PinCode />
			<Reset />
			<StarProject />
		</>
	);
}

function Address({ view, net }: { view: SettingsView; net: Network | null }) {
	const phone = usePhoneAddress(net);
	return (
		<div class="set-address" id="set-address">
			<img src={phone.qr} width={148} height={148} alt={t("setup.qr_code_of_the_page_address")} />
			<ol class="howto">
				<li>
					<span>{t("settings.connect_open")}</span>
					{phone.picker}
					<WebAddress view={view} detected={phone.ip ?? net?.detected} bare />
				</li>
				{view.settings.others === "none" && (
					<li>
						<span>{t("settings.connect_allow")}</span>
					</li>
				)}
			</ol>
		</div>
	);
}

function Network({ view, save, net, setNet }: { view: SettingsView; save: Save; net: Network | null; setNet: (net: Network) => void }) {
	const [port, setPort] = useState(String(view.settings.port));
	const peer = view.settings.display_failover ?? "";
	const [backup, setBackup] = useState(peer);
	const [savingBackup, setSavingBackup] = useState(false);
	useEffect(() => setBackup(peer), [peer]);
	const saveBackup = async () => {
		setSavingBackup(true);
		try {
			await save({ display_failover: backup.trim() });
		} finally {
			setSavingBackup(false);
		}
	};
	const [portFree, setPortFree] = useState<boolean | null>(null);
	const [busy, setBusy] = useState(false);
	const s = view.settings;
	useEffect(() => {
		if (port === String(view.running.port)) return setPortFree(null);
		const id = setTimeout(() => void checkPort(Number(port) || 0).then((r) => setPortFree(r.free)), 300);
		return () => clearTimeout(id);
	}, [port, view]);
	const apply = async () => {
		setBusy(true);
		try {
			if (await save({ port: Number(port) })) await restartAndOpen("/edit");
		} catch (e) {
			say((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	const changed = Number(port) !== s.port || view.restart;
	const { list, chosen } = connections(net, s);
	const auto = !chosen.length;
	const pick = async (interfaces: string[]) => {
		if (await save({ interfaces, pc_ip: "auto" })) setNet(await getNetwork());
	};
	const first = list.find((c) => net && c.ips.includes(net.detected)) ?? list[0];
	return (
		<Group>
			<details class="advanced set-more" id="set-network">
				<summary>
					<Icon name="chevron-down" size={14} />
					{t("settings.network")}
				</summary>
				<Setting
					id="pc-address"
					label={t("setup.this_pcs_address")}
					hint={auto ? t("setup.automatic_ip", { ip: net?.detected ?? view.running.pc_ip }) : t("settings.pc_address_hint")}>
					<div class="segmented small" role="radiogroup" aria-label={t("setup.this_pcs_address")}>
						<button type="button" role="radio" aria-checked={auto} class={auto ? "on" : ""} onClick={() => !auto && void pick([])}>
							{t("setup.automatic")}
						</button>
						<button type="button" role="radio" aria-checked={!auto} class={auto ? "" : "on"} disabled={!first} onClick={() => auto && first && void pick([first.name])}>
							{t("settings.choose_networks")}
						</button>
					</div>
				</Setting>
				{!auto &&
					list.map((c) => (
						<Setting key={c.name} label={c.name} hint={c.ips.join(", ") || t("settings.disconnected")}>
							<Switch
								checked={chosen.includes(c.name)}
								label={c.name}
								disabled={chosen.length === 1 && chosen[0] === c.name}
								onChange={(on) => void pick(on ? [...chosen, c.name] : chosen.filter((n) => n !== c.name))}
							/>
						</Setting>
					))}
				<Setting id="display-failover" for="conn-display-failover" label={t("settings.display_failover")} hint={t("settings.display_failover_hint")}>
					<div class="row">
						<input id="conn-display-failover" type="text" inputMode="url" spellcheck={false} autoComplete="off" maxLength={160}
							placeholder="http://192.168.1.20:8770" value={backup} onInput={(e) => setBackup(e.currentTarget.value)} />
						<button type="button" class="btn" disabled={savingBackup || backup.trim() === peer} onClick={() => void saveBackup()}>
							{t("settings.display_failover_save")}
						</button>
					</div>
				</Setting>
				<Setting
					id="port"
					for="conn-port"
					label={t("setup.port")}
					hint={portFree === false ? <span class="hint warn">{t("setup.another_app_already_uses_this_port_2")}</span> : t("settings.port_hint")}>
					<div class="row">
						<input id="conn-port" inputMode="numeric" value={port} onInput={(e) => setPort(e.currentTarget.value.replace(/\D/g, ""))} />
						<button type="button" class="btn" onClick={() => void checkPort("random").then((r) => setPort(String(r.port)))}>
							<Icon name="star" size={16} />
							{t("setup.random")}
						</button>
					</div>
				</Setting>
				<div class="row end">
					<button type="button" class={changed ? "btn primary" : "btn"} disabled={busy || portFree === false} onClick={() => void apply()}>
						{busy ? t("setup.restarting") : changed ? t("setup.save_and_restart") : t("setup.restart_the_server")}
					</button>
				</div>
			</details>
		</Group>
	);
}

export function Devices({ live, refresh, go }: { live: AccessState; refresh: () => void; go: (tab: ScreensTab) => void }) {
	const { view, save } = useSettings();
	const [net, setNet] = useState<Network | null>(null);
	useEffect(() => {
		void getNetwork().then(setNet);
	}, []);
	if (!view) return null;
	const s = view.settings;
	return (
		<>
			<Group id="connect" icon="plus" title={t("settings.connect_title")} hint={t("settings.connect_hint")}>
				<Address view={view} net={net} />
				<AccessAsking settings={s} live={live} onSave={save} refresh={refresh} waiting={s.others === "none"} />
				<div class="connect-other">
					<button
						type="button"
						class="cast-choice"
						onClick={() => {
							openScreen.value = "pair";
							go("companions");
						}}>
						<Icon name="smartphone" size={20} />
						<span class="cast-choice-text">
							<strong>{t("settings.connect_android")}</strong>
							<span class="wrap">{t("settings.connect_android_hint")}</span>
						</span>
						<Icon name="chevron-right" size={16} />
					</button>
					<button type="button" class="cast-choice" onClick={() => reach("set-screens", "cast-search")}>
						<Icon name="broadcast" size={20} />
						<span class="cast-choice-text">
							<strong>{t("settings.connect_cast")}</strong>
							<span class="wrap">{t("settings.connect_cast_hint")}</span>
						</span>
						<Icon name="chevron-down" size={16} />
					</button>
				</div>
			</Group>
			<Group id="screen-table" icon="devices" title={t("settings.your_screens")} hint={t("settings.your_screens_hint")}>
				<Screens go={go} />
			</Group>
			<Group id="screens" icon="broadcast" title={t("settings.connect_cast")} hint={t("settings.cast_hint")}>
				<CastScreens settings={s} onSave={save} names={live.names} />
			</Group>
			<Group id="browsers" icon="shield" title={t("settings.who_title")} hint={t("settings.who_hint")}>
				<AccessList settings={s} live={live} onSave={save} refresh={refresh} bare />
			</Group>
			<Network view={view} save={save} net={net} setNet={setNet} />
		</>
	);
}
