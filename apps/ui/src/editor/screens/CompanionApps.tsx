import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deviceLabel, saveSettings } from "../../core/server";
import { api, hosting } from "../../core/store";
import { UsbGuide, WirelessDebug } from "./AndroidCompanion";
import { DirectConnection } from "./DirectConnection";
import { ReportProblem } from "../help/ReportProblem";
import { CAN_LABEL, companionScreen, openScreen, ScreenDialog, type ScreenPrefs, screenSummary } from "./ScreenDialog";
import { Group, Modal, Select, Setting, Switch, Track, Waiting } from "../controls/ui";

const ENDPOINT = "/api/admin/companion";
const RELEASES = "https://github.com/alexistb2904/DashHub/releases/latest";
type Ringer = "normal" | "vibrate" | "silent";
type Preferences = {
	fullScreen: boolean;
	awake: "system" | "charging" | "always";
	idleMinutes: number;
	activeBrightness: number;
	idleBrightness: number;
	idleStyle: "black" | "clock";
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
type Device = {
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
// `until` is on this device's clock, which may be far from the server's.
type Pairing = { url: string; until: number };
const AGAIN_MS = 5_000;

const label = (key: string) => t(`android.${key}`);
const endpointFor = (device: Device) => `${ENDPOINT}/${encodeURIComponent(device.id)}`;
const nameOf = (device: Device) => device.name || device.model || label("unnamed");
const percent = (n: unknown) =>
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

function Steps({ at }: { at: number }) {
	return (
		<ol class="pair-steps" aria-label={label("pair_progress")}>
			{["pair_step_install", "pair_step_scan", "pair_step_rights"].map((key, i) => (
				<li key={key} class={i < at ? "done" : i === at ? "now" : ""} aria-current={i === at ? "step" : undefined}>
					<span class="pair-mark" aria-hidden="true">
						{i < at ? <Icon name="check" size={14} /> : i + 1}
					</span>
					<span>{label(key)}</span>
				</li>
			))}
		</ol>
	);
}

function PairCode({ kind, children }: { kind: "download" | "pair"; children: ComponentChildren }) {
	return (
		<figure class={`pair-code ${kind}`}>
			<figcaption>
				<strong>
					<Icon name={kind === "download" ? "download" : "smartphone"} size={16} />
					{label(`code_${kind}`)}
				</strong>
				<span>{label(`code_${kind}_hint`)}</span>
			</figcaption>
			{children}
		</figure>
	);
}

export type Way = "browser" | "app" | "direct" | "usb" | "old";
const WAY_ICONS: Record<Way, string> = { browser: "globe", app: "smartphone", direct: "wifi", usb: "plug", old: "history" };
const waysHere = () => (hosting.value === "server" ? (["browser", "app"] as const) : (["browser", "app", "direct", "usb", "old"] as const));

export function Ways({ value, onChange, only, children }: { value: Way; onChange: (way: Way) => void; only?: Way[]; children?: ComponentChildren }) {
	const here: readonly Way[] = waysHere();
	const ways = only ? only.filter((way) => here.includes(way)) : here;
	if (ways.length < 2) return null;
	return (
		<div class="ways" role="group" aria-label={t("setup.way_ask")}>
			{ways.map((way) => (
				<button
					type="button"
					key={way}
					id={way === "direct" ? "set-direct" : undefined}
					class={`cast-choice${value === way ? " on" : ""}`}
					aria-pressed={value === way}
					onClick={() => onChange(way)}>
					<Icon name={WAY_ICONS[way]} size={24} />
					<span class="cast-choice-text">
						<strong>{t(`setup.way_${way}`)}</strong>
						<span class="wrap">{t(`setup.way_${way}_hint`)}</span>
					</span>
				</button>
			))}
			{children}
		</div>
	);
}

export function WayBody({ way, onLinked, iphone }: { way: Way; onLinked: (name: string) => void; iphone?: boolean }) {
	if (way === "direct") return <DirectConnection onLinked={onLinked} iphone={iphone} />;
	if (way === "app") return <CompanionApps onLinked={onLinked} />;
	if (way === "usb") return <UsbGuide onOpen={onLinked} />;
	return way === "old" ? <OldTablets /> : null;
}

type PairStep = "start" | "ask" | "usb" | "old" | "install" | "scan" | "rights";
const PAIR_STEPS: PairStep[] = ["install", "scan", "rights"];

function PairWizard({
	inline,
	bluetooth,
	first = "start",
	linked,
	onRights,
	onClose,
}: {
	inline?: boolean;
	bluetooth?: boolean;
	first?: PairStep;
	linked?: Device;
	onRights: (device: Device, can: "view" | "control") => Promise<boolean>;
	onClose: () => void;
}) {
	const [step, setStep] = useState<PairStep>(inline ? "ask" : first);
	const [pairing, setPairing] = useState<Pairing | null>(null);
	const [timestamp, setTimestamp] = useState(Date.now());
	const [challenge, setChallenge] = useState(0);
	const [busy, setBusy] = useState(false);
	const [failed, setFailed] = useState("");
	const [copied, setCopied] = useState(false);
	const [showUrl, setShowUrl] = useState(false);
	const [qrFailed, setQrFailed] = useState(false);
	const request = useRef<AbortController | null>(null);
	const nextTry = useRef(0);
	const manual = useRef<HTMLInputElement>(null);

	const start = () => {
		request.current?.abort();
		const controller = new AbortController();
		request.current = controller;
		nextTry.current = Date.now() + AGAIN_MS;
		setBusy(true);
		void api<{ url: string; left: number }>("POST", `${ENDPOINT}/pair${bluetooth ? "?way=bluetooth" : ""}`, {}, controller.signal)
			.then((out) => {
				if (controller.signal.aborted) return;
				if (typeof out.url !== "string" || !out.url || !Number.isFinite(out.left)) throw new Error("invalid pairing");
				const now = Date.now();
				setTimestamp(now);
				setChallenge((n) => n + 1);
				setFailed("");
				setQrFailed(false);
				setCopied(false);
				setPairing({ url: out.url, until: now + out.left * 1000 });
			})
			.catch((e: Error) => {
				if (!controller.signal.aborted) setFailed(e.message || e.name);
			})
			.finally(() => {
				if (!controller.signal.aborted) setBusy(false);
			});
	};
	useEffect(() => {
		const timer = window.setInterval(() => setTimestamp(Date.now()), 1000);
		return () => {
			request.current?.abort();
			clearInterval(timer);
		};
	}, []);
	useEffect(() => {
		// The cable always gives control, so its guide has no rights to ask about.
		if (linked && step !== "usb") {
			setFailed("");
			setStep("rights");
		}
	}, [linked]);
	const right = linked?.screen?.can;
	const remaining = pairing ? Math.max(0, Math.ceil((pairing.until - timestamp) / 1000)) : 0;
	useEffect(() => {
		// Nobody has to ask for the next code. A hidden page waits: its code would replace the one another page shows.
		if (step === "scan" && !linked && !remaining && !busy && !document.hidden && Date.now() >= nextTry.current) start();
	}, [step, linked, timestamp, busy]);
	const time = `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}`;
	async function copy() {
		if (!pairing || !remaining) return;
		try {
			await navigator.clipboard.writeText(pairing.url);
			setCopied(true);
		} catch {
			setShowUrl(true);
			requestAnimationFrame(() => {
				manual.current?.focus();
				manual.current?.select();
			});
		}
	}
	async function grant(can: "view" | "control") {
		if (!linked || busy || can === right) return;
		setBusy(true);
		setFailed((await onRights(linked, can)) ? "" : "rights not saved");
		setBusy(false);
	}

	const choice = (to: PairStep, icon: string, title: string, hint: string) => (
		<button type="button" class="cast-choice" onClick={() => setStep(to)}>
			<Icon name={icon} size={20} />
			<span class="cast-choice-text">
				<strong>{title}</strong>
				<span class="wrap">{hint}</span>
			</span>
			<Icon name="chevron-right" size={16} />
		</button>
	);
	const body: Record<PairStep, ComponentChildren> = {
		start: (
			<>
				<p class="pair-ask">{t("setup.way_ask")}</p>
				<div class="pair-rights" role="group" aria-label={t("setup.way_ask")}>
					{waysHere()
						.filter((way) => way !== "browser" && way !== "direct")
						.map((way) => choice(way === "app" ? "ask" : (way as PairStep), WAY_ICONS[way], t(`setup.way_${way}`), t(`setup.way_${way}_hint`)))}
				</div>
			</>
		),
		usb: <UsbGuide />,
		ask: (
			<>
				<p class="pair-ask">{label("start_ask")}</p>
				<div class="pair-rights" role="group" aria-label={label("start_ask")}>
					{choice("install", "download", label("start_no"), label("start_no_hint"))}
					{choice("scan", "check", label("start_yes"), label("start_yes_hint"))}
				</div>
				<p class="hint">{label("start_version")}</p>
			</>
		),
		old: <OldTablets />,
		install: (
			<div class="pair-layout">
				<PairCode kind="download">
					<img class="companion-qr" width={200} height={200} src={`${ENDPOINT}/download-qr`} alt={label("download_qr_alt")} />
				</PairCode>
				<div class="companion-qr-alt">
					<ol class="howto">
						<li>{label("install_1")}</li>
						<li>{label("install_2")}</li>
						<li>{label("install_3")}</li>
					</ol>
					<a class="btn ghost" href={RELEASES} target="_blank" rel="noreferrer">
						<Icon name="external" size={16} />
						{label("open_download_page")}
					</a>
				</div>
			</div>
		),
		scan: failed ? (
			<>
				<p class="hint warn" role="alert">
					{label("pair_failed")}
				</p>
				<ReportProblem what="no pairing code for the Android app" facts={[`Error: ${failed}`]} />
			</>
		) : pairing ? (
			<div class="pair-layout">
				{!qrFailed && (
					<PairCode kind="pair">
						<img class="companion-qr" width={228} height={228} src={`${ENDPOINT}/qr?r=${challenge}`} alt={label("qr_alt")} onError={() => setQrFailed(true)} />
					</PairCode>
				)}
				<div class="companion-qr-alt">
					{qrFailed && (
						<p class="hint warn" role="alert">
							{label("qr_failed")}
						</p>
					)}
					<p>{label("pair_instructions")}</p>
					<Waiting title={label("pair_waiting")} hint={t("android.expires_in", { time })} />
					<button type="button" class="btn ghost" onClick={() => void copy()}>
						<Icon name="copy" size={16} />
						{label("copy_link")}
					</button>
					{copied && (
						<span class="hint" role="status">
							{label("link_copied")}
						</span>
					)}
					{showUrl && <input ref={manual} aria-label={label("pair_link")} value={pairing.url} readOnly />}
				</div>
			</div>
		) : (
			<p class="hint" role="status">
				{label("preparing")}
			</p>
		),
		rights:
			linked && (
				<>
					<p role="status">{t(right === "control" ? "android.pair_done_control" : "android.pair_done_view", { name: nameOf(linked) })}</p>
					<div class="pair-rights" role="group" aria-label={label("pair_step_rights")}>
						{(["control", "view"] as const).map((can) => (
							<button
								type="button"
								key={can}
								class={`cast-choice${right === can ? " on" : ""}`}
								aria-pressed={right === can}
								disabled={busy}
								onClick={() => void grant(can)}>
								<Icon name={can === "control" ? "mouse" : "eye"} size={20} />
								<span class="cast-choice-text">
									<strong>{t(CAN_LABEL[can])}</strong>
									<span class="wrap">{t(`access.${can}_means`)}</span>
								</span>
							</button>
						))}
					</div>
					{failed && (
						<>
							<p class="hint warn" role="alert">
								{label("save_failed")}
							</p>
							<ReportProblem what="the rights of a new Android device were not saved" />
						</>
					)}
				</>
			),
	};
	const footer = (
		<>
			{step !== "start" && step !== "rights" && !(inline && step === "ask") && (
				<button type="button" class="btn ghost pair-back" onClick={() => setStep(step === "install" || step === "scan" ? "ask" : "start")}>
					{label("pair_back")}
				</button>
			)}
			{step !== "rights" && !inline && (
				<button type="button" class="btn" onClick={onClose}>
					{t("editor.close")}
				</button>
			)}
			{step === "install" && (
				<button type="button" class="btn primary" onClick={() => setStep("scan")}>
					{label("pair_installed")}
				</button>
			)}
			{step === "rights" && (
				<button type="button" class="btn primary" onClick={onClose}>
					{label(inline ? "pair_device" : "pair_finish")}
				</button>
			)}
		</>
	);
	const content = (
		<>
			{PAIR_STEPS.includes(step) && <Steps at={step === "rights" ? 3 : PAIR_STEPS.indexOf(step)} />}
			{body[step]}
		</>
	);
	if (inline)
		return (
			<section class="companion-modal pair-inline" aria-label={label("pair_device")}>
				{content}
				{step !== "ask" && <div class="row">{footer}</div>}
			</section>
		);
	return (
		<Modal title={label("pair_device")} class="companion-modal companion-pair" onClose={onClose} footer={footer}>
			{content}
		</Modal>
	);
}

function lastSeen(device: Device) {
	return typeof device.lastSeen === "number" && Number.isFinite(device.lastSeen) && device.lastSeen > 0
		? new Date(device.lastSeen * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" })
		: label("unknown");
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
				<Track label={label(key)} value={pref[key] ?? min} min={min} max={max} step={step} onChange={(v) => set(key, Math.round(Math.min(max, Math.max(min, v)) / step) * step)} />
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
						options={choices("idle", ["black", "clock"])}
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

function DeviceDialog({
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

type OldTabletsState = { on: boolean; browser: string | null; tablets: number; address: string };

export function OldTablets() {
	const [state, setState] = useState<OldTabletsState | null>(null);
	const [error, setError] = useState("");
	const [saving, setSaving] = useState(false);
	const load = () => api<OldTabletsState>("GET", "/api/admin/old-tablets").then(setState, () => {});
	useEffect(() => {
		void load();
		const timer = window.setInterval(() => !document.hidden && void load(), 4000);
		return () => clearInterval(timer);
	}, []);
	const toggle = async (on: boolean) => {
		setSaving(true);
		setError("");
		try {
			await saveSettings({ old_tablets: on });
		} catch {
			setError(label("save_failed"));
		}
		await load();
		setSaving(false);
	};
	return (
		<Group id="old-tablets" icon="history" title={label("old_title")} hint={label("old_hint")}>
			<Setting label={label("old_switch")}>
				<Switch checked={!!state?.on} disabled={!state || saving} label={label("old_switch")} onChange={(on) => void toggle(on)} />
			</Setting>
			<p class="hint warn">{label("old_warning")}</p>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			{state?.on && !state.browser && (
				<p class="hint warn" role="alert">
					{label("old_no_browser")}
				</p>
			)}
			{state?.on && state.browser && (
				<div class="field">
					<span class="label">{label("old_address")}</span>
					<input readOnly value={state.address} aria-label={label("old_address")} onFocus={(e) => e.currentTarget.select()} />
					<span class="hint" role="status">
						{t("android.old_connected", { n: state.tablets })}
					</span>
					<span class="hint">{label("old_allow")}</span>
				</div>
			)}
		</Group>
	);
}

export function CompanionApps({ onLinked, bluetooth }: { onLinked?: (name: string) => void; bluetooth?: boolean }) {
	const [devices, setDevices] = useState<Device[] | null>(null);
	const [failed, setFailed] = useState(false);
	const [pair, setPair] = useState<{ before?: Set<string>; first?: PairStep } | null>(null);
	const [selected, setSelected] = useState<string | null>(null);
	const [epoch, setEpoch] = useState(0);
	const version = useRef(0);
	const busy = !!pair || !!selected;

	useEffect(() => {
		const controller = new AbortController();
		let running = false;
		const load = async () => {
			if (running || document.hidden) return;
			const at = version.current;
			running = true;
			try {
				const result = await api<{ devices: Device[] }>("GET", ENDPOINT, undefined, controller.signal);
				if (!controller.signal.aborted && version.current === at) {
					if (!Array.isArray(result.devices)) throw new Error("invalid device list");
					setDevices(result.devices);
					setFailed(false);
				}
			} catch {
				if (!controller.signal.aborted && version.current === at) setFailed(true);
			} finally {
				running = false;
			}
		};
		void load();
		const timer = window.setInterval(load, busy ? 1500 : 4000);
		const wake = () => void load();
		document.addEventListener("visibilitychange", wake);
		return () => {
			controller.abort();
			clearInterval(timer);
			document.removeEventListener("visibilitychange", wake);
		};
	}, [epoch, busy]);

	const asked = openScreen.value;
	useEffect(() => {
		if (onLinked) return;
		if (asked === "pair" && devices) {
			openScreen.value = null;
			setPair({ before: new Set(devices.map((row) => row.id)) });
		} else if (asked?.startsWith("a:") && devices?.some((d) => d.id === asked.slice(2))) {
			openScreen.value = null;
			setSelected(asked.slice(2));
		}
	}, [asked, devices]);

	useEffect(() => {
		if (onLinked && devices && !pair) setPair({ before: new Set(devices.map((row) => row.id)) });
	}, [devices, pair]);

	const update = (next: Device) => {
		version.current++;
		setDevices((old) => old?.map((row) => (row.id === next.id ? next : row)) ?? [next]);
	};
	const rights = async (device: Device, can: "view" | "control") => {
		try {
			update(await api<Device>("PATCH", endpointFor(device), { screen: { can } }));
			return true;
		} catch {
			return false;
		}
	};
	const begin = (first?: PairStep) => setPair({ before: devices ? new Set(devices.map((row) => row.id)) : undefined, first });
	const device = devices?.find((d) => d.id === selected);
	const linked = pair?.before && devices?.find((d) => !pair.before?.has(d.id));
	useEffect(() => {
		if (linked) onLinked?.(nameOf(linked));
	}, [linked?.id]);
	const wizard = pair && (
		<PairWizard
			inline={!!onLinked}
			bluetooth={bluetooth}
			first={pair.first}
			linked={linked || undefined}
			onRights={rights}
			onClose={() => {
				setPair(null);
				setEpoch((n) => n + 1);
			}}
		/>
	);
	if (onLinked)
		return (
			<>
				{failed && (
					<p class="hint warn" role="alert">
						{label("list_failed")}
					</p>
				)}
				{wizard}
			</>
		);
	return (
		<>
			<Group id="android-companion" icon="smartphone" title={label("android")} hint={label("android_hint")}>
				{failed && (
					<p class="hint warn" role="alert">
						{label("list_failed")}
					</p>
				)}
				{!failed && devices === null && (
					<p class="hint" role="status">
						{label("loading")}
					</p>
				)}
				<div class="access-list" role="list">
					{devices?.map((d) => (
						<div role="listitem" key={d.id} class="access-row cast-row">
							<button type="button" class="cast-open" aria-haspopup="dialog" disabled={failed} onClick={() => setSelected(d.id)}>
								<span class={`access-dot${d.online && !failed ? " ok" : ""}`} />
								<span class="cast-name">
									<strong>{d.online && d.address ? deviceLabel(d.address, nameOf(d)) : nameOf(d)}</strong>
									<span>
										{screenSummary(d.screen ?? {}, "companion", `a:${d.id}`)}
										{d.online && d.state?.battery != null ? ` · ${percent(d.state.battery)}` : ""}
									</span>
								</span>
							</button>
							<span class={`cast-link${d.online && !failed ? " ok" : ""}`} role="status">
								{label(failed ? "unknown" : d.online ? "online" : "device_offline")}
							</span>
							<button
								type="button"
								class="mini"
								disabled={failed}
								aria-label={t("android.manage_device", { name: nameOf(d) })}
								title={t("android.manage_device", { name: nameOf(d) })}
								onClick={() => setSelected(d.id)}>
								<Icon name="settings" size={16} />
							</button>
						</div>
					))}
					{!failed && devices?.length === 0 && <p class="hint access-empty">{label("empty")}</p>}
				</div>
				<div class="row">
					<button type="button" class="btn primary" onClick={() => begin()}>
						<Icon name="plus" size={16} />
						{label("pair_device")}
					</button>
					{hosting.value !== "server" && (
						<button type="button" class="btn" onClick={() => begin("usb")}>
							<Icon name="plug" size={16} />
							{t("setup.way_usb")}
						</button>
					)}
				</div>
			</Group>
			{hosting.value !== "server" && (
				<>
					<OldTablets />
					<Group id="android-debug">
						<WirelessDebug />
					</Group>
				</>
			)}
			{wizard}
			{device && !failed && (
				<DeviceDialog
					key={device.id}
					device={device}
					onClose={() => setSelected(null)}
					onAction={(action) => {
						version.current++;
						setDevices((old) => old?.map((row) => (row.id === device.id ? { ...row, action } : row)) ?? []);
					}}
					onSaved={update}
					onForgot={(id) => {
						version.current++;
						setDevices((old) => old?.filter((row) => row.id !== id) ?? []);
					}}
				/>
			)}
		</>
	);
}
