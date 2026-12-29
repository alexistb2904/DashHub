import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, deck } from "../../core/store";
import { ReportProblem } from "../help/ReportProblem";
import { PathStep, Select, Setting, Waiting } from "../controls/ui";

const ENDPOINT = "/api/admin/android";
type Device = { serial: string; state: "device" | "unauthorized" | "offline" | "no_permissions" | "recovery"; model: string; wireless: boolean; installed?: boolean | null };
type AndroidResult = { devices?: Device[]; error?: string };
type Install = { serial: string; phase: "download" | "install" | "done" | "error"; progress: number; error?: string };
type Status = { adb: boolean; os?: string; active: string | null; install?: Install | null; failures?: Record<string, string> };
const ERRORS = ["missing", "address", "device", "code", "command", "unavailable", "app", "no_apk", "download", "install", "broken", "timeout"];
// A wrong code, a wrong address or a tool that is not installed is for the owner to fix, not a problem to report.
const OWN_FIX = ["missing", "address", "code"];
// The ADB commands behind each action, as the server names them in "failures".
const COMMANDS: Record<string, string[]> = {
	scan: ["devices", "shell pm"],
	open: ["devices", "reverse", "shell am"],
	install: ["install"],
	pair: ["pair"],
	connect: ["connect", "devices"],
	stop: ["reverse"],
};
const STATES: Record<string, string> = {
	unauthorized: "android.authorize",
	offline: "android.offline",
	no_permissions: "android.no_permissions",
	recovery: "android.recovery",
};
const TOOL: Record<string, [hint: string, command: string]> = {
	win32: ["android.usb_tool_windows", "winget install -e --id Google.PlatformTools"],
	darwin: ["android.usb_tool_mac", "brew install --cask android-platform-tools"],
};

const nameOf = (d: Device) => d.model || d.serial;

function errorOf(reason: unknown) {
	try {
		const { error } = JSON.parse((reason as Error).message) as AndroidResult;
		if (error && ERRORS.includes(error)) return error;
	} catch {
		/* Older servers may return plain text. */
	}
	return "command";
}

function useAdb(live = false) {
	const [tool, setTool] = useState<Status | null>(null);
	const [devices, setDevices] = useState<Device[] | null>(null);
	const [active, setActive] = useState<string | null>(null);
	const [busy, setBusy] = useState(false);
	const [status, setStatus] = useState("");
	const [failed, setFailed] = useState<{ doing: string; code: string } | null>(null);
	const [scanFailed, setScanFailed] = useState("");
	const [install, setInstall] = useState<Install | null>(null);

	const read = async () => {
		const now = await api<Status>("GET", ENDPOINT);
		setTool(now);
		setActive(now.active);
		setInstall(now.install ?? null);
		return now;
	};
	const scan = async () => setDevices((await api<AndroidResult>("POST", ENDPOINT, { action: "scan" })).devices ?? []);

	useEffect(() => {
		let running = false;
		const poll = async () => {
			if (running || document.hidden) return;
			running = true;
			try {
				if ((await read()).adb && live) await scan();
				setScanFailed("");
			} catch (reason) {
				setScanFailed(errorOf(reason));
				await read().catch(() => {});
			} finally {
				running = false;
			}
		};
		void poll();
		if (!live) return;
		const timer = setInterval(() => void poll(), 2500);
		return () => clearInterval(timer);
	}, [live]);

	const installing = install?.phase === "download" || install?.phase === "install";
	useEffect(() => {
		if (!installing) return;
		const timer = setInterval(() => {
			void read()
				.then(
					(next) => (next.install?.phase === "done" ? scan() : undefined),
					() => {}
				)
				.catch(() => {});
		}, 700);
		return () => clearInterval(timer);
	}, [installing]);

	async function action(kind: string, extra: object = {}) {
		if (busy) return false;
		setBusy(true);
		setFailed(null);
		setStatus("");
		try {
			if (!(await read()).adb && kind !== "stop") return false;
			const out = await api<AndroidResult>("POST", ENDPOINT, { action: kind, ...extra });
			if (out.devices) setDevices(out.devices);
			if (kind === "install") setInstall({ serial: String((extra as { serial: string }).serial), phase: "download", progress: 0 });
			if (kind === "open" && "serial" in extra) {
				setActive(String(extra.serial));
				setStatus(t("android.accept_phone"));
			}
			if (kind === "stop") {
				setActive(null);
				setStatus(t("android.stopped"));
			}
			if (kind === "pair") setStatus(t("android.paired"));
			if (kind === "connect") {
				await scan();
				setStatus(t("android.connected"));
			}
			return true;
		} catch (reason) {
			const key = errorOf(reason);
			setFailed({ doing: kind, code: key });
			setStatus(t(key === "command" && kind === "open" ? "android.error_open" : `android.error_${key}`));
			await read().catch(() => {});
			return false;
		} finally {
			setBusy(false);
		}
	}

	return { tool, devices, active, busy, status, failed, scanFailed, install, installing, action };
}
type Adb = ReturnType<typeof useAdb>;

function AdbReport({ adb, doing, code }: { adb: Adb; doing: string; code: string }) {
	if (OWN_FIX.includes(code)) return null;
	const failures = adb.tool?.failures ?? {};
	return (
		<ReportProblem
			key={`${doing}-${code}`}
			what={`ADB ${doing}, ${code}`}
			facts={[
				...(COMMANDS[doing] ?? []).map((name) => failures[name] && `adb ${name}: ${failures[name]}`),
				...(adb.devices ?? []).map(
					(d) =>
						`Device: ${d.model || "unknown"}, ${d.state}, ${d.wireless ? "Wi-Fi" : "USB"}, Companion ${d.installed == null ? "unknown" : d.installed ? "installed" : "missing"}`
				),
			]}
		/>
	);
}

function ActionStatus({ adb }: { adb: Adb }) {
	if (!adb.status) return null;
	return (
		<>
			<p class={adb.failed ? "hint warn" : "hint"} role={adb.failed ? "alert" : "status"}>
				{adb.status}
			</p>
			{adb.failed && <AdbReport adb={adb} {...adb.failed} />}
		</>
	);
}

function PlatformTools() {
	return (
		<a href="https://developer.android.com/tools/releases/platform-tools" target="_blank" rel="noopener noreferrer">
			Android Platform Tools
		</a>
	);
}

function DeviceList({ adb, devices }: { adb: Adb; devices: Device[] }) {
	const [profile, setProfile] = useState("");
	const profiles = deck.value?.profiles ?? [];
	const { install, installing, busy, action } = adb;
	return (
		<>
			{devices.length > 0 && profiles.length > 0 && (
				<Select
					label={t("android.profile")}
					value={profile}
					options={[{ value: "", label: t("android.default_profile") }, ...profiles.map((p) => ({ value: p.id, label: p.name }))]}
					onChange={setProfile}
				/>
			)}
			{devices.map((d) => {
				const mine = install?.serial === d.serial ? install : null;
				const missing = d.state === "device" && d.installed === false && mine?.phase !== "done";
				return (
					<div key={d.serial} class="adb-device">
						<div class="row">
							<Icon name="smartphone" size={20} />
							<strong>{nameOf(d)}</strong>
							{d.state !== "device" ? (
								<span class="hint">{t(STATES[d.state])}</span>
							) : missing ? (
								<button type="button" class="btn primary" disabled={busy || installing} onClick={() => void action("install", { serial: d.serial })}>
									<Icon name="download" size={16} />
									{t("android.install")}
								</button>
							) : (
								<button
									type="button"
									class={`btn${adb.active === d.serial ? "" : " primary"}`}
									disabled={busy || installing}
									onClick={() => void action("open", { serial: d.serial, profile })}>
									<Icon name="play" size={16} />
									{t("android.open")}
								</button>
							)}
						</div>
						{missing && !mine && <p class="hint">{t("android.not_installed")}</p>}
						{mine && <InstallProgress state={mine} adb={adb} />}
					</div>
				);
			})}
			{adb.active && (
				<div class="row">
					<button type="button" class="btn ghost" disabled={busy} onClick={() => void action("stop")}>
						{t("android.stop")}
					</button>
				</div>
			)}
		</>
	);
}

function GetTool({ os }: { os?: string }) {
	const [copied, setCopied] = useState(false);
	const [hint, command] = TOOL[os ?? ""] ?? ["android.usb_tool_linux", ""];
	const copy = async () => {
		await navigator.clipboard.writeText(command);
		setCopied(true);
		setTimeout(() => setCopied(false), 1600);
	};
	return (
		<>
			<span>{t(hint)}</span>
			{command && (
				<div class="row access-url">
					<input readOnly dir="ltr" value={command} aria-label={t(hint)} onFocus={(e) => e.currentTarget.select()} />
					<button type="button" class="btn" onClick={() => void copy()}>
						<Icon name={copied ? "check" : "copy"} size={16} />
						{t(copied ? "access.copied" : "access.copy")}
					</button>
				</div>
			)}
			<span class="hint">
				{t("android.usb_tool_wait")} <PlatformTools />
			</span>
		</>
	);
}

export function UsbGuide({ onOpen }: { onOpen?: (name: string) => void }) {
	const adb = useAdb(true);
	const [slow, setSlow] = useState(false);
	const wired = adb.devices?.filter((d) => !d.wireless) ?? [];
	const ready = wired.filter((d) => d.state === "device");
	const opened = ready.find((d) => d.serial === adb.active);
	const at = !adb.tool ? -1 : !adb.tool.adb ? 0 : !wired.length ? 1 : !ready.length ? 2 : !opened ? 3 : 4;
	const state = (step: number) => (step < at ? "done" : step === at ? "now" : undefined);
	useEffect(() => {
		if (opened) onOpen?.(nameOf(opened));
	}, [opened?.serial]);
	useEffect(() => {
		setSlow(false);
		if (at !== 1 && at !== 2) return;
		const timer = setTimeout(() => setSlow(true), 30000);
		return () => clearTimeout(timer);
	}, [at]);
	return (
		<ol class="path">
			<PathStep title={t("android.usb_tool")} hint={t(at > 0 ? "android.usb_tool_ready" : "android.usb_tool_hint")} state={state(0)}>
				{at === 0 && <GetTool os={adb.tool?.os} />}
			</PathStep>
			<PathStep title={t("android.usb_debug")} state={state(1)}>
				{at < 2 && (
					<ul class="path-list">
						<li>{t("android.usb_debug_1")}</li>
						<li>{t("android.usb_debug_2")}</li>
						<li>{t("android.usb_debug_3")}</li>
					</ul>
				)}
			</PathStep>
			<PathStep title={t("android.usb_plug")} hint={at < 3 ? t("android.usb_plug_hint") : undefined} state={state(2)}>
				{at === 1 && <Waiting title={t("android.usb_waiting")} hint={t("android.usb_waiting_hint")} />}
				{at === 2 && wired.map((d) => <Waiting key={d.serial} title={nameOf(d)} hint={t(STATES[d.state])} />)}
				{at > 0 && adb.scanFailed && (
					<>
						<p class="hint warn" role="alert">
							{t(`android.error_${adb.scanFailed}`)}
						</p>
						<AdbReport adb={adb} doing="scan" code={adb.scanFailed} />
					</>
				)}
				{slow && at === 1 && (
					<ul class="path-list">
						<li>{t("android.usb_slow_1")}</li>
						<li>{t("android.usb_slow_2")}</li>
						<li>{t("android.usb_slow_3")}</li>
					</ul>
				)}
				{slow && !adb.scanFailed && <AdbReport adb={adb} doing="scan" code={at === 1 ? "no device seen after 30 s" : "device seen but not ready after 30 s"} />}
			</PathStep>
			<PathStep title={t("android.usb_open")} hint={opened ? t("android.usb_opened", { name: nameOf(opened) }) : t("android.usb_open_hint")} state={state(3)}>
				{at > 2 && <DeviceList adb={adb} devices={ready} />}
				<ActionStatus adb={adb} />
			</PathStep>
		</ol>
	);
}

function WirelessTools() {
	const adb = useAdb();
	const [endpoint, setEndpoint] = useState("");
	const [code, setCode] = useState("");
	const found = adb.devices?.filter((d) => d.wireless);
	const { busy, action } = adb;
	const pair = async () => {
		if (await action("pair", { endpoint: endpoint.trim(), code })) setEndpoint("");
		setCode("");
	};
	return (
		<Setting id="android-wireless" stack label={t("android.wireless")} hint={t("android.wireless_hint")}>
			<label for="android-endpoint">{t("android.endpoint")}</label>
			<input id="android-endpoint" value={endpoint} placeholder="192.168.1.12:37123" autoComplete="off" onInput={(e) => setEndpoint(e.currentTarget.value)} />
			<label for="android-code">{t("android.code")}</label>
			<input id="android-code" value={code} type="password" inputMode="numeric" maxLength={6} autoComplete="off" onInput={(e) => setCode(e.currentTarget.value)} />
			<div class="row">
				<button type="button" class="btn" disabled={busy || !endpoint.trim() || !/^\d{6}$/.test(code)} onClick={() => void pair()}>
					{t("android.pair")}
				</button>
				<button type="button" class="btn" disabled={busy || !endpoint.trim() || !!code} onClick={() => void action("connect", { endpoint: endpoint.trim() })}>
					{t("android.connect")}
				</button>
				<button type="button" class="btn" disabled={busy} onClick={() => void action("scan")}>
					{t("android.scan")}
				</button>
			</div>
			{adb.tool?.adb === false && (
				<p class="hint">
					{t("android.error_missing")} <PlatformTools />
				</p>
			)}
			{found?.length === 0 && <p class="hint">{t("android.no_devices")}</p>}
			<DeviceList adb={adb} devices={found ?? []} />
			<ActionStatus adb={adb} />
		</Setting>
	);
}

function Fold({ title, children }: { title: string; children: () => ComponentChildren }) {
	const [open, setOpen] = useState(false);
	return (
		<details class="advanced set-more" onToggle={(e) => setOpen(e.currentTarget.open)}>
			<summary>
				<Icon name="chevron-down" size={14} />
				{title}
			</summary>
			{open && children()}
		</details>
	);
}

export function WirelessDebug() {
	return <Fold title={t("android.transport_adb-wifi")}>{() => <WirelessTools />}</Fold>;
}

function InstallProgress({ state, adb }: { state: Install; adb: Adb }) {
	const percent = Math.round(state.progress * 100);
	if (state.phase === "error") {
		const key = ERRORS.includes(state.error ?? "") ? `android.error_${state.error}` : "android.error_download";
		return (
			<>
				<p class="hint warn" role="alert">
					{t(key)}
				</p>
				<AdbReport adb={adb} doing="install" code={state.error ?? "download"} />
			</>
		);
	}
	return (
		<div class="adb-install" role="status">
			{state.phase !== "done" && <progress max={100} value={state.phase === "download" ? percent : undefined} />}
			<p class="hint">
				{state.phase === "download" ? t("android.install_download", { n: percent }) : state.phase === "install" ? t("android.install_running") : t("android.install_done")}
			</p>
		</div>
	);
}
