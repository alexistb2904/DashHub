import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deviceLabel, saveSettings } from "../../core/server";
import { api, hosting } from "../../core/store";
import { UsbGuide, WirelessDebug } from "./AndroidCompanion";
import { DeviceDialog, ENDPOINT, endpointFor, label, nameOf, percent, type Device } from "./CompanionDialog";
import { DirectConnection } from "./DirectConnection";
import { ReportProblem } from "../help/ReportProblem";
import { CAN_LABEL, openScreen, screenSummary } from "./ScreenDialog";
import { Group, Modal, Setting, Switch, Waiting } from "../ui";

const RELEASES = "https://github.com/alexistb2904/DashHub/releases/latest";

// `until` is on this device's clock, which may be far from the server's.
type Pairing = { url: string; until: number };
const AGAIN_MS = 5_000;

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
