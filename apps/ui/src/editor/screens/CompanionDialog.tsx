import { useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api } from "../../core/store";
import { companionScreen, ScreenDialog, type ScreenPrefs } from "./ScreenDialog";
import { dateTimeText } from "../format";
import { Group, Select, Setting, Switch, Track } from "../ui";

export const ENDPOINT = "/api/admin/companion";
type Ringer = "normal" | "vibrate" | "silent";
type Preferences = {
	fullScreen: boolean;
	awake: "system" | "charging" | "always";
	idleMinutes: number;
	activeBrightness: number;
	idleBrightness: number;
	idleStyle: "black" | "clock" | "page";
	dimOffline: boolean;
	pinScreen: boolean;
	oled: boolean;
	batteryProtection: boolean;
	thermalProtection: boolean;
	sleepOffline: boolean;
	sleepIdle: boolean;
	batteryFloor: number;
	ringer: Ringer | null;
	mediaVolume: number | null;
};
type ActionKind = "open_companion_settings" | "open_android_settings";
type DeviceAction = { id: string; kind: ActionKind; status: "pending" | "opened" | "blocked" | "expired"; expires: number };
type Diagnostics = { android?: string; sdk?: number; appVersion?: string; uptimeSeconds?: number };
type BatteryHealth = {
	present?: boolean | null;
	plugged?: boolean | null;
	actuallyCharging?: boolean | null;
	status?: number | null;
	temperatureDeciC?: number | null;
	voltageMv?: number | null;
	currentUa?: number | null;
	averageCurrentUa?: number | null;
	chargeCounterUah?: number | null;
	cycleCount?: number | null;
	health?: number | null;
	thermalStatus?: number | null;
	thermalLevel?: number | null;
	externalControl?: { mode: "shelly" | "monitor"; low?: number; high?: number; status?: string } | null;
	history?: {
		levelSamples?: number | null;
		above80Samples?: number | null;
		above90Samples?: number | null;
		above95Samples?: number | null;
		temperatureSamples?: number | null;
		hotSamples?: number | null;
		maxTemperatureDeciC?: number | null;
		hourlyMaxDeciC?: (number | null)[] | null;
	} | null;
};
export type Device = {
	transport?: "wifi" | "usb" | "adb-wifi" | "bluetooth";
	usbWake?: boolean;
	address?: string;
	connectedSince?: number | null;
	action?: DeviceAction | null;
	id: string;
	name: string;
	model: string;
	lastSeen?: number;
	online: boolean;
	state?: {
		battery?: number | null;
		charging?: boolean | null;
		internet?: boolean | null;
		batteryHealth?: BatteryHealth | null;
		network?: "wifi" | "mobile" | "ethernet" | "vpn" | "offline" | "other" | null;
		ringer?: Ringer | null;
		mediaVolume?: number | null;
		diagnostics?: Diagnostics | null;
	};
	settings?: Partial<Preferences>;
	screen?: ScreenPrefs;
	revision: number;
	ack?: number | null;
};

export const label = (key: string) => t(`android.${key}`);
export const endpointFor = (device: Device) => `${ENDPOINT}/${encodeURIComponent(device.id)}`;
export const nameOf = (device: Device) => device.name || device.model || label("unnamed");
export const percent = (n: unknown) =>
	typeof n === "number" && Number.isFinite(n)
		? (Math.min(100, Math.max(0, n)) / 100).toLocaleString(locale(), { style: "percent", maximumFractionDigits: 0 })
		: label("unavailable");
const choices = (group: string, values: readonly string[]) => values.map((value) => ({ value, label: label(`${group}_${value}`) }));
const IDLE = [0, 1, 3, 5, 15, 30, 60];
const DEFAULTS: Preferences = {
	fullScreen: true,
	awake: "charging",
	idleMinutes: 3,
	activeBrightness: 65,
	idleBrightness: 4,
	idleStyle: "black",
	dimOffline: true,
	pinScreen: false,
	oled: true,
	batteryProtection: true,
	thermalProtection: true,
	sleepOffline: false,
	sleepIdle: false,
	batteryFloor: 30,
	ringer: null,
	mediaVolume: null,
};

function lastSeen(device: Device) {
	return typeof device.lastSeen === "number" && Number.isFinite(device.lastSeen) && device.lastSeen > 0 ? dateTimeText(device.lastSeen) : label("unknown");
}

function batteryTemperature(value?: number | null) {
	return typeof value === "number" ? new Intl.NumberFormat(locale(), { style: "unit", unit: "celsius", maximumFractionDigits: 1 }).format(value / 10) : label("unavailable");
}

function BatteryDetails({ health }: { health: BatteryHealth }) {
	const state =
		health.present === false
			? label("battery_absent")
			: health.status != null && health.status >= 2 && health.status <= 5
				? label("battery_status_" + health.status)
				: label("unavailable");
	const history = health.history;
	const hourly = history?.hourlyMaxDeciC;
	const observed = history?.levelSamples ?? 0;
	const warning = health.thermalLevel != null && health.thermalLevel >= 2;
	const current = health.currentUa;
	const number = (value: number | null | undefined, unit: string, scale = 1) =>
		typeof value === "number" ? new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 }).format(value / scale) + " " + unit : label("unavailable");
	return (
		<>
			<dl class="companion-telemetry">
				<div>
					<dt>{label("battery_temperature")}</dt>
					<dd class={warning ? "warn" : ""}>{batteryTemperature(health.temperatureDeciC)}</dd>
				</div>
				<div>
					<dt>{label("battery_status")}</dt>
					<dd>{state}</dd>
				</div>
				<div>
					<dt>{label("battery_current")}</dt>
					<dd>{number(current, "mA", 1000)}</dd>
				</div>
				<div>
					<dt>{label("battery_voltage")}</dt>
					<dd>{number(health.voltageMv, "mV")}</dd>
				</div>
				<div>
					<dt>{label("battery_cycles")}</dt>
					<dd>{health.cycleCount ?? label("unavailable")}</dd>
				</div>
				<div>
					<dt>{label("battery_thermal")}</dt>
					<dd>{health.thermalLevel == null ? label("unavailable") : label("thermal_" + health.thermalLevel)}</dd>
				</div>
			</dl>
			{warning && (
				<p class="hint warn" role="status">
					{label("battery_heat_warning")}
				</p>
			)}
			<p class="hint">{label("charge_limit_not_verified")}</p>
			{health.externalControl?.mode === "shelly" && (
				<p class="hint">
					{label("shelly_experimental")} · {percent(health.externalControl.low)} – {percent(health.externalControl.high)} ·{" "}
					{label("shelly_" + (health.externalControl.status || "waiting"))}
				</p>
			)}
			{history && (observed > 0 || (history.temperatureSamples ?? 0) > 0) && (
				<>
					<dl class="companion-telemetry">
						<div>
							<dt>{label("battery_max_24h")}</dt>
							<dd>{batteryTemperature(history.maxTemperatureDeciC)}</dd>
						</div>
						<div>
							<dt>{label("battery_above90_24h")}</dt>
							<dd>{observed > 0 && history.above90Samples != null ? percent((100 * history.above90Samples) / observed) : label("unavailable")}</dd>
						</div>
					</dl>
					{hourly?.some((v) => v != null) && (
						<svg viewBox="0 0 240 60" width="100%" height="60" role="img" aria-label={label("battery_history_graph")}>
							<title>{label("battery_history_graph")}</title>
							{[350, 400, 450].map((v) => (
								<line key={v} x1={0} x2={240} y1={60 - v / 10} y2={60 - v / 10} stroke="currentColor" opacity={0.14} stroke-dasharray="3 3" />
							))}
							{hourly.map((v, i) => (v == null ? null : <circle key={i} cx={5 + i * 10} cy={Math.max(3, Math.min(57, 60 - v / 10))} r={2.5} fill="currentColor" />))}
						</svg>
					)}
					{health.plugged && (history.above90Samples ?? 0) >= 12 && (
						<p class="hint warn" role="status">
							{label("battery_high_charge_warning")}
						</p>
					)}
					<p class="hint">{label("battery_history_hint")}</p>
				</>
			)}
		</>
	);
}

function Telemetry({ device }: { device: Device }) {
	const { battery, charging, network, internet, ringer, mediaVolume, batteryHealth } = device.state ?? {};
	if (!device.online) return <p class="hint">{t("android.last_seen", { time: lastSeen(device) })}</p>;
	const batteryLabel = [percent(battery), charging === true ? label("battery_plugged") : ""].filter(Boolean).join(" · ");
	const networkLabel = network ? label(`network_${network}`) : label("unavailable");
	const internetLabel = internet == null ? "" : ` · ${label(internet ? "internet" : "no_internet")}`;
	return (
		<>
			<dl class="companion-telemetry">
				<div>
					<dt>{label("battery")}</dt>
					<dd>{batteryLabel}</dd>
				</div>
				<div>
					<dt>{label("network")}</dt>
					<dd>
						{networkLabel}
						{internetLabel}
					</dd>
				</div>
				<div>
					<dt>{label("ringer")}</dt>
					<dd>{ringer ? label(`ringer_${ringer}`) : label("unavailable")}</dd>
				</div>
				<div>
					<dt>{label("mediaVolume")}</dt>
					<dd>{percent(mediaVolume)}</dd>
				</div>
			</dl>
			{batteryHealth && <BatteryDetails health={batteryHealth} />}
		</>
	);
}

function formatDuration(seconds?: number | null) {
	if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds < 0) return label("unavailable");
	const values = [Math.floor(seconds / 86400), Math.floor((seconds % 86400) / 3600), Math.floor((seconds % 3600) / 60), Math.floor(seconds % 60)];
	const units = ["day", "hour", "minute", "second"] as const;
	const first = Math.max(
		0,
		values.findIndex((value, i) => value > 0 || i === units.length - 1)
	);
	return values
		.slice(first, first + 2)
		.flatMap((value, i) => (value || !i ? [new Intl.NumberFormat(locale(), { style: "unit", unit: units[first + i], unitDisplay: "short" }).format(value)] : []))
		.join(" ");
}

function DeviceDiagnostics({ device }: { device: Device }) {
	const data = device.state?.diagnostics;
	const since = device.connectedSince;
	const facts = [
		[label("diagnostics_os"), data?.android || label("unavailable")],
		[label("diagnostics_sdk"), data?.sdk != null ? String(data.sdk) : label("unavailable")],
		[label("diagnostics_app"), data?.appVersion || label("unavailable")],
		[label("diagnostics_uptime"), formatDuration(data?.uptimeSeconds)],
		[label("diagnostics_session"), formatDuration(device.online && typeof since === "number" && since > 0 ? Math.max(0, Date.now() / 1000 - since) : null)],
		[label("diagnostics_seen"), lastSeen(device)],
		[label("diagnostics_transport"), device.transport ? label(`transport_${device.transport}`) : label("unavailable")],
	];
	return (
		<details class="advanced set-more companion-diagnostics">
			<summary>
				<Icon name="chevron-down" size={14} />
				{label("diagnostics")}
			</summary>
			<dl class="companion-telemetry">
				{facts.map(([name, value]) => (
					<div key={name}>
						<dt>{name}</dt>
						<dd>{value}</dd>
					</div>
				))}
			</dl>
		</details>
	);
}

function DeviceStatus({ device, onAction }: { device: Device; onAction: (action: DeviceAction) => void }) {
	const [sending, setSending] = useState(false);
	const [actionError, setActionError] = useState(false);
	const action = device.action;
	const canOpen = device.online && !sending && action?.status !== "pending";
	async function openSettings(kind: ActionKind) {
		if (!canOpen) return;
		setSending(true);
		setActionError(false);
		try {
			onAction(await api<DeviceAction>("POST", `${endpointFor(device)}/action`, { kind }));
		} catch {
			setActionError(true);
		} finally {
			setSending(false);
		}
	}
	return (
		<section class="cast-status companion-status-card" aria-label={label("status")}>
			<div class="cast-status-head">
				<span class={`access-dot${device.online ? " ok" : ""}`} />
				<span class="label">{label(device.online ? "online" : "device_offline")}</span>
				{device.transport && <span class="hint">{label(`transport_${device.transport}`)}</span>}
			</div>
			<Telemetry device={device} />
			<div class="row companion-phone-actions">
				{(["open_companion_settings", "open_android_settings"] as const).map((kind) => (
					<button type="button" class="btn small" key={kind} disabled={!canOpen} title={label("phone_settings_hint")} onClick={() => void openSettings(kind)}>
						<Icon name="settings" size={14} />
						{label(kind)}
					</button>
				))}
			</div>
			{actionError ? (
				<p class="hint warn" role="alert">
					{label("action_error")}
				</p>
			) : action ? (
				<p class="hint" role="status">
					{label(`action_${action.status}`)}
				</p>
			) : (
				!device.online && <p class="hint">{label("action_offline")}</p>
			)}
			<DeviceDiagnostics device={device} />
		</section>
	);
}

function NativeSettings({ pref, set }: { pref: Preferences; set: <K extends keyof Preferences>(key: K, value: Preferences[K]) => void }) {
	const flag = (key: "fullScreen" | "dimOffline" | "pinScreen" | "oled" | "batteryProtection" | "thermalProtection" | "sleepOffline" | "sleepIdle") => (
		<Setting label={label(key)} hint={label(`${key}_hint`)}>
			<Switch label={label(key)} checked={pref[key]} onChange={(v) => set(key, v)} />
		</Setting>
	);
	const level = (key: "activeBrightness" | "idleBrightness" | "batteryFloor" | "mediaVolume", min: number, max: number, step: number) => (
		<Setting label={label(key)} hint={label(`${key}_hint`)}>
			<div class="row companion-level">
				<Track
					label={label(key)}
					value={pref[key] ?? min}
					min={min}
					max={max}
					step={step}
					onChange={(v) => set(key, Math.round(Math.min(max, Math.max(min, v)) / step) * step)}
				/>
				<output>{pref[key] == null ? label("system_value") : percent(pref[key])}</output>
			</div>
		</Setting>
	);
	return (
		<>
			<Group icon="monitor" title={label("display")}>
				{flag("fullScreen")}
				<Setting label={label("awake")} hint={label(`awake_${pref.awake}_hint`)}>
					<Select
						label={label("awake")}
						value={pref.awake}
						options={choices("awake", ["system", "charging", "always"])}
						onChange={(v) => set("awake", v as Preferences["awake"])}
					/>
				</Setting>
				{level("activeBrightness", 5, 100, 5)}
				{flag("pinScreen")}
			</Group>
			<Group icon="moon" title={label("standby")}>
				<Setting label={label("idleMinutes")} hint={label("idleMinutes_hint")}>
					<Select
						label={label("idleMinutes")}
						value={String(pref.idleMinutes)}
						options={IDLE.map((n) => ({ value: String(n), label: n ? t("android.minutes", { n }) : label("never") }))}
						onChange={(v) => set("idleMinutes", Number(v))}
					/>
				</Setting>
				{level("idleBrightness", 1, 20, 1)}
				<Setting label={label("idleStyle")} hint={label("idleStyle_hint")}>
					<Select
						label={label("idleStyle")}
						value={pref.idleStyle}
						options={choices("idle", ["black", "clock", "page"])}
						onChange={(v) => set("idleStyle", v as Preferences["idleStyle"])}
					/>
				</Setting>
				{flag("dimOffline")}
				{flag("oled")}
			</Group>
			<Group icon="battery" title={label("battery")}>
				{flag("thermalProtection")}
				{flag("sleepOffline")}
				{flag("sleepIdle")}
				{flag("batteryProtection")}
				{pref.batteryProtection && level("batteryFloor", 5, 95, 5)}
			</Group>
			<Group icon="volume" title={label("sound")}>
				<Setting label={label("ringer")} hint={label("ringer_hint")}>
					<Select
						label={label("ringer")}
						value={pref.ringer ?? "leave"}
						options={choices("ringer", ["leave", "normal", "vibrate", "silent"])}
						onChange={(v) => set("ringer", v === "leave" ? null : (v as Ringer))}
					/>
				</Setting>
				{level("mediaVolume", 0, 100, 5)}
			</Group>
		</>
	);
}

export function DeviceDialog({
	device,
	onClose,
	onSaved,
	onForgot,
	onAction,
}: {
	device: Device;
	onClose: () => void;
	onSaved: (d: Device) => void;
	onForgot: (id: string) => void;
	onAction: (action: DeviceAction) => void;
}) {
	const [change, setChange] = useState<Partial<Preferences>>({});
	const [wake, setWake] = useState(!!device.usbWake);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<"save" | "forget" | null>(null);
	const pref = { ...DEFAULTS, ...device.settings, ...change };
	const pending = device.revision > 0 && device.revision > (device.ack ?? -1);
	const set = <K extends keyof Preferences>(key: K, value: Preferences[K]) => setChange((old) => ({ ...old, [key]: value }));
	async function save({ name, ...screen }: ScreenPrefs) {
		setBusy(true);
		setError(null);
		try {
			if (name !== undefined && name !== device.name) await api("PUT", "/api/admin/devices/name", { device: `a:${device.id}`, name });
			onSaved(await api<Device>("PATCH", endpointFor(device), { ...change, screen: companionScreen(screen), ...(wake !== !!device.usbWake ? { usbWake: wake } : {}) }));
			setChange({});
			onClose();
		} catch {
			setError("save");
		} finally {
			setBusy(false);
		}
	}
	async function forget() {
		setBusy(true);
		try {
			await api("DELETE", endpointFor(device));
			onForgot(device.id);
			onClose();
		} catch {
			setError("forget");
			setBusy(false);
		}
	}
	return (
		<ScreenDialog
			kind="companion"
			device={`a:${device.id}`}
			title={nameOf(device)}
			value={{ ...device.screen, name: device.name }}
			suggest={device.model}
			busy={busy}
			dirty={Object.keys(change).length > 0 || wake !== !!device.usbWake}
			status={<DeviceStatus device={device} onAction={onAction} />}
			removeLabel={label("forget")}
			onSave={(screen) => void save(screen)}
			onRemove={() => void forget()}
			onClose={onClose}
			note={
				error ? (
					<span class="hint warn" role="alert">
						{label(error === "save" ? "save_failed" : "forget_failed")}
					</span>
				) : pending ? (
					<span class="hint" role="status">
						{label("waiting")}
					</span>
				) : null
			}>
			{device.transport === "usb" && (
				<Setting label={label("usbWake")} hint={label("usbWake_hint")}>
					<Switch label={label("usbWake")} checked={wake} onChange={setWake} />
				</Setting>
			)}
			<NativeSettings pref={pref} set={set} />
		</ScreenDialog>
	);
}
