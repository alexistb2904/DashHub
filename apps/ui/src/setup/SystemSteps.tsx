import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { api } from "../core/store";

export type LinuxDeps = {
	linux: boolean;
	distro?: string;
	family?: string | null;
	command?: string;
	can_install?: boolean;
	missing: { id: string; tool: string; package: string | null }[];
	ok?: boolean;
	error?: string;
};

const LINUX_ITEMS: Record<string, [icon: string, title: string, hint: string]> = {
	audio: ["volume", "setup.linux_audio", "setup.linux_audio_hint"],
	clipboard: ["copy", "setup.linux_clipboard", "setup.linux_clipboard_hint"],
	focus: ["monitor", "setup.linux_focus", "setup.linux_focus_hint"],
	screen: ["mouse", "setup.linux_screen", "setup.linux_screen_hint"],
	links: ["external", "setup.linux_links", "setup.linux_links_hint"],
	dialog: ["folder", "setup.linux_dialog", "setup.linux_dialog_hint"],
	ping: ["wifi", "setup.linux_ping", "setup.linux_ping_hint"],
	uinput: ["keyboard", "setup.linux_uinput", "setup.linux_uinput_hint"],
};

export function LinuxStep({ deps, setDeps }: { deps: LinuxDeps; setDeps: (d: LinuxDeps) => void }) {
	const [busy, setBusy] = useState(false);
	const [copied, setCopied] = useState(false);
	const install = async () => {
		setBusy(true);
		try {
			setDeps(await api<LinuxDeps>("POST", "/api/admin/linux/install"));
		} catch (e) {
			setDeps({ ...deps, ok: false, error: (e as Error).message });
		} finally {
			setBusy(false);
		}
	};
	const copy = async () => {
		await navigator.clipboard.writeText(deps.command ?? "");
		setCopied(true);
		setTimeout(() => setCopied(false), 1600);
	};
	const tools = deps.missing.filter((m) => !m.package && m.id !== "uinput").map((m) => m.tool);
	return (
		<>
			<h1>{t("setup.linux_title")}</h1>
			{deps.missing.length ? (
				<>
					<p class="su-lead">{t("setup.linux_lead", { distro: deps.distro ?? "Linux" })}</p>
					<ul class="su-deps">
						{deps.missing.map((m) => {
							const [icon, title, hint] = LINUX_ITEMS[m.id] ?? ["settings", m.tool, ""];
							return (
								<li key={m.id}>
									<Icon name={icon} size={20} />
									<span>
										<strong>{t(title)}</strong>
										{hint && t(hint)}
									</span>
									<code dir="ltr">{m.package ?? m.tool}</code>
								</li>
							);
						})}
					</ul>
					{deps.can_install && (
						<div class="su-row">
							<button type="button" class="btn primary" disabled={busy} onClick={() => void install()}>
								<Icon name="download" size={16} />
								{busy ? t("setup.linux_installing") : t("setup.linux_install")}
							</button>
						</div>
					)}
					{busy && (
						<p class="su-hint" role="status">
							{t("setup.linux_password")}
						</p>
					)}
					{deps.ok === false && (
						<p class="su-hint warn" role="alert">
							{deps.error === "cancelled" ? t("setup.linux_cancelled") : t("setup.linux_failed")}
						</p>
					)}
					{deps.ok && (
						<p class="su-hint" role="status">
							{t("setup.linux_partial")}
						</p>
					)}
					{deps.ok === false && deps.error && deps.error !== "cancelled" && (
						<pre class="su-cmd su-cmd-log" dir="ltr">
							{deps.error}
						</pre>
					)}
					{deps.command && (
						<>
							<h2>{t("setup.linux_or_run")}</h2>
							<div class="su-cmd-box">
								<pre class="su-cmd" dir="ltr">
									{deps.command}
								</pre>
								<button type="button" class="btn ghost" onClick={() => void copy()}>
									<Icon name={copied ? "check" : "copy"} size={16} />
									{copied ? t("setup.linux_copied") : t("setup.linux_copy")}
								</button>
							</div>
						</>
					)}
					{tools.length > 0 && !deps.family && <p class="su-hint">{t("setup.linux_unknown", { tools: tools.join(", ") })}</p>}
					<p class="su-note">
						<Icon name="alert" size={16} />
						<span>{t("setup.linux_skip_note")}</span>
					</p>
				</>
			) : (
				<p class="su-ok">
					<Icon name="check" size={16} />
					{t("setup.linux_all_set")}
				</p>
			)}
		</>
	);
}

export type MacPermissions = { macos: boolean; arch?: string; accessibility?: boolean; screen?: boolean | null };
type AutomationResult = { automation: "granted" | "denied" | "unknown" | "not_running" };

export function MacStep({ status, setStatus }: { status: MacPermissions; setStatus: (value: MacPermissions) => void }) {
	const [busy, setBusy] = useState("");
	const [error, setError] = useState("");
	const [media, setMedia] = useState<Record<string, AutomationResult["automation"]>>({});
	const refresh = async () => {
		try {
			setStatus(await api<MacPermissions>("GET", "/api/admin/macos/permissions"));
		} catch {
			setError(t("setup.mac_check_failed"));
		}
	};
	useEffect(() => {
		const onFocus = () => {
			void refresh();
		};
		window.addEventListener("focus", onFocus);
		const timer = window.setInterval(onFocus, 3000);
		return () => {
			window.removeEventListener("focus", onFocus);
			window.clearInterval(timer);
		};
	}, []);
	const act = async (action: string, target?: string) => {
		setBusy(target ?? action);
		setError("");
		try {
			if (action === "automation") {
				const result = await api<AutomationResult>("POST", "/api/admin/macos/permissions", { action, target });
				if (target) setMedia((old) => ({ ...old, [target]: result.automation }));
			} else {
				setStatus(await api<MacPermissions>("POST", "/api/admin/macos/permissions", { action, target }));
			}
		} catch {
			setError(t("setup.mac_check_failed"));
		} finally {
			setBusy("");
		}
	};
	const chip = status.arch === "arm64" ? "Apple Silicon" : status.arch === "x86_64" ? "Intel" : (status.arch ?? "macOS");
	const automationLabels = { granted: "setup.mac_granted", denied: "setup.mac_denied", unknown: "setup.mac_unknown", not_running: "setup.mac_not_running" } as const;
	const button = (label: string, action: string, target?: string) => (
		<button type="button" class="btn" disabled={!!busy} onClick={() => void act(action, target)}>
			{t(label)}
		</button>
	);
	return (
		<>
			<h1>{t("setup.mac_title")}</h1>
			<p class="su-lead">{t("setup.mac_intro")}</p>
			<p class="su-hint">{t("setup.mac_chip", { chip })}</p>
			<section class="su-app-config">
				<header>
					<Icon name="keyboard" size={23} />
					<h2>{t("setup.mac_accessibility")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_accessibility_hint")}</p>
				<p class={status.accessibility ? "su-ok" : "su-hint warn"} role="status">
					{t(status.accessibility ? "setup.mac_granted" : "setup.mac_not_granted")}
				</p>
				<div class="su-row">
					{button("setup.mac_request", "accessibility")}
					{button("setup.mac_open_settings", "open", "accessibility")}
				</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="wifi" size={23} />
					<h2>{t("setup.mac_network")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_network_hint")}</p>
				<div class="su-row">{button("setup.mac_open_settings", "open", "network")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="music" size={23} />
					<h2>{t("setup.mac_automation")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_automation_hint")}</p>
				{(["music", "spotify"] as const).map((id) => (
					<div key={id} class="su-row">
						{button(id === "music" ? "setup.mac_allow_music" : "setup.mac_allow_spotify", "automation", id)}
						{media[id] && (
							<span class="su-hint" role="status">
								{t(automationLabels[media[id]])}
							</span>
						)}
					</div>
				))}
				<div class="su-row">{button("setup.mac_open_settings", "open", "automation")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="monitor" size={23} />
					<h2>{t("setup.mac_screen")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_screen_hint")}</p>
				{status.screen !== null && status.screen !== undefined && (
					<p class="su-hint" role="status">
						{t(status.screen ? "setup.mac_granted" : "setup.mac_not_granted")}
					</p>
				)}
				<div class="su-row">{button("setup.mac_open_settings", "open", "screen")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="folder" size={23} />
					<h2>{t("setup.mac_files")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_files_hint")}</p>
				<div class="su-row">{button("setup.mac_open_settings", "open", "files")}</div>
			</section>
			<section class="su-app-config">
				<header>
					<Icon name="settings" size={23} />
					<h2>{t("setup.mac_login")}</h2>
				</header>
				<p class="su-hint">{t("setup.mac_login_hint")}</p>
				<div class="su-row">{button("setup.mac_open_settings", "open", "login")}</div>
			</section>
			<p class="su-note">
				<Icon name="alert" size={16} />
				<span>{t("setup.mac_skip_note")}</span>
			</p>
			<div class="su-row">
				<button type="button" class="btn" disabled={!!busy} onClick={() => void refresh()}>
					{t("setup.mac_refresh")}
				</button>
			</div>
			{busy && (
				<p class="su-hint" role="status">
					{t("setup.mac_wait_for_system")}
				</p>
			)}
			{error && (
				<p class="su-error" role="alert">
					{error}
				</p>
			)}
		</>
	);
}
