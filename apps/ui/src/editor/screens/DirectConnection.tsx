import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { appearance } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { getNetwork, getSettings, saveSettings, type Network, type Settings } from "../../core/server";
import { api } from "../../core/store";
import { AccessAsking, useAccess, usePhoneAddress } from "./Access";
import { CompanionApps } from "./CompanionApps";
import { PathStep, Setting, Switch } from "../controls/ui";

type Hotspot = {
	on: boolean;
	why: string;
	keep: boolean;
	port: number;
	os: string;
	ssid?: string;
	password?: string;
	via?: string;
	clients?: number | null;
	ip?: string;
	drops?: string;
	manual?: boolean;
	wired?: boolean;
};
type Direct = { hotspot: Hotspot; bluetooth: { on: boolean; wanted: boolean; why: string; linked: string[] }; error?: string };
type Kind = "hotspot" | "phone" | "bluetooth";
type Change = (body: { hotspot?: boolean; keep?: boolean; bluetooth?: boolean }) => Promise<void>;
type PanelProps = { direct: Direct; busy: boolean; error: string; change: Change; onLinked: (name: string) => void; iphone?: boolean };

const ENDPOINT = "/api/admin/direct";
const ICONS: Record<Kind, string> = { hotspot: "wifi", phone: "smartphone", bluetooth: "bluetooth" };
// Trying again changes nothing for these.
const NEVER = ["policy", "hardware", "operator", "edition", "no_manager"];
const sameNetwork = (a?: string, b?: string) => !!a && !!b && a.split(".").slice(0, 3).join(".") === b.split(".").slice(0, 3).join(".");

function Copied({ label, value }: { label: string; value: string }) {
	const [copied, setCopied] = useState(false);
	const copy = async () => {
		await navigator.clipboard.writeText(value);
		setCopied(true);
		setTimeout(() => setCopied(false), 1600);
	};
	return (
		<div class="direct-value">
			<span class="hint">{label}</span>
			<div class="row access-url">
				<input readOnly value={value} aria-label={label} onFocus={(e) => e.currentTarget.select()} />
				<button type="button" class="btn" aria-label={`${t("access.copy")}: ${label}`} onClick={() => void copy()}>
					<Icon name={copied ? "check" : "copy"} size={16} />
					{t(copied ? "access.copied" : "access.copy")}
				</button>
			</div>
		</div>
	);
}

function Code({ src, alt, children }: { src: string; alt: string; children: ComponentChildren }) {
	return (
		<div class="direct-code">
			<img src={src} width={168} height={168} alt={alt} />
			<div class="direct-code-text">{children}</div>
		</div>
	);
}

/** What is about to happen, in plain words, before anything is turned on. */
function Before({ title, facts = [], children }: { title: string; facts?: (string | false | undefined)[]; children?: ComponentChildren }) {
	return (
		<section class="direct-before">
			<h3>{title}</h3>
			{facts.length > 0 && (
				<ul>
					{facts.filter(Boolean).map((fact) => (
						<li key={fact as string}>{fact}</li>
					))}
				</ul>
			)}
			{children}
		</section>
	);
}

function Technical({ children }: { children: ComponentChildren }) {
	return (
		<details class="advanced direct-tech">
			<summary>
				<Icon name="chevron-down" size={14} />
				{t("direct.tech")}
			</summary>
			<div class="direct-tech-body">{children}</div>
		</details>
	);
}

function On({ title, detail, off, busy, onOff }: { title: string; detail?: string; off: string; busy: boolean; onOff?: () => void }) {
	return (
		<div class="direct-on" role="status">
			<Icon name="check" size={20} />
			<span class="direct-on-text">
				<strong>{title}</strong>
				{detail && <span>{detail}</span>}
			</span>
			{onOff && (
				<button type="button" class="btn" disabled={busy} onClick={onOff}>
					{off}
				</button>
			)}
		</div>
	);
}

/** The last two steps of both hotspots: open the page at an address of that network, then allow the device. */
function useArrival(ip: string | undefined, onLinked: (name: string) => void) {
	const [live, refresh] = useAccess();
	const [settings, setSettings] = useState<Settings | null>(null);
	useEffect(() => void getSettings().then((view) => setSettings(view.settings)), []);
	const clients = live.clients ?? settings?.clients ?? [];
	const here = (list: string[]) => list.filter((x) => sameNetwork(x, ip));
	const allowed = here(live.connected).find((x) => (settings && settings.others !== "none") || clients.some((c) => c.ip === x));
	const asking = here(live.refused).some((x) => !clients.some((c) => c.ip === x));
	useEffect(() => {
		if (allowed) onLinked(live.names?.[allowed] ?? allowed);
	}, [allowed]);
	const allow = (
		<PathStep title={t("setup.flow_allow")} state={allowed && !asking ? "done" : asking ? "now" : undefined}>
			{allowed && !asking ? (
				<p role="status">{t("setup.seen_allowed", { name: live.names?.[allowed] ?? allowed })}</p>
			) : (
				settings && <AccessAsking settings={settings} live={live} onSave={saveSettings} refresh={refresh} waiting />
			)}
		</PathStep>
	);
	return { reached: !!allowed || asking, allow };
}

function MacSteps() {
	return (
		<ol class="howto">
			<li>{t("direct.mac_1")}</li>
			<li>{t("direct.mac_2")}</li>
			<li>{t("direct.mac_3")}</li>
		</ol>
	);
}

function HotspotOn({ direct: { hotspot: h }, busy, change, onLinked, iphone }: PanelProps) {
	const { reached, allow } = useArrival(h.ip, onLinked);
	const [slow, setSlow] = useState(false);
	const joined = reached || !!h.clients;
	useEffect(() => {
		if (reached) return setSlow(false);
		const timer = window.setTimeout(() => setSlow(true), joined ? 20_000 : 60_000);
		return () => window.clearTimeout(timer);
	}, [joined, reached]);
	return (
		<>
			<On
				title={t("direct.hotspot_on")}
				detail={h.clients == null ? undefined : t("direct.hotspot_devices", { n: h.clients })}
				off={t("direct.hotspot_stop")}
				busy={busy}
				onOff={h.manual ? undefined : () => void change({ hotspot: false })}
			/>
			<ol class="path">
				<PathStep title={t("direct.join")} hint={t(h.manual ? "direct.join_mac" : "direct.join_hint")} state={joined ? "done" : "now"}>
					{h.ssid && h.password && (
						<Code src={`${ENDPOINT}/wifi-qr?r=${encodeURIComponent(h.ssid)}`} alt={t("direct.join_qr")}>
							<Copied label={t("direct.network")} value={h.ssid} />
							<Copied label={t("direct.password")} value={h.password} />
						</Code>
					)}
					<span class="hint">{t("direct.join_stay")}</span>
				</PathStep>
				<PathStep title={t("direct.open")} hint={t("direct.open_hint")} state={reached ? "done" : joined ? "now" : undefined}>
					{h.ip && (
						<Code src={`/api/admin/qr?ip=${encodeURIComponent(h.ip)}`} alt={t("setup.qr_code_of_the_page_address")}>
							<Copied label={t("access.address_to_open")} value={`http://${h.ip}:${h.port}/`} />
							{!iphone && <span class="hint">{t("direct.open_app", { way: t("setup.way_app") })}</span>}
							{!iphone && <span class="hint">{t("direct.open_old", { address: `http://${h.ip}:${h.port}/old-tablet` })}</span>}
						</Code>
					)}
				</PathStep>
				{allow}
			</ol>
			{slow && (
				<div class="net-help">
					<strong>{t("direct.slow")}</strong>
					<ul>
						<li>{t("direct.slow_data")}</li>
						<li>{h.os === "win32" ? t("setup.seen_slow_firewall") : t("setup.help_firewall")}</li>
					</ul>
				</div>
			)}
			{!h.manual && (
				<Setting label={t("direct.keep")} hint={t("direct.keep_hint")}>
					<Switch checked={h.keep} label={t("direct.keep")} disabled={busy} onChange={(keep) => void change({ keep })} />
				</Setting>
			)}
		</>
	);
}

function HotspotPanel(props: PanelProps) {
	const { direct, busy, error, change } = props;
	const h = direct.hotspot;
	const why = error || h.why;
	const turnOn = (text: string) => (
		<button type="button" class="btn primary" disabled={busy} onClick={() => void change({ hotspot: true })}>
			<Icon name={h.manual ? "external" : "wifi"} size={16} />
			{busy ? t("direct.starting") : text}
		</button>
	);
	return (
		<>
			{h.on ? (
				<HotspotOn {...props} />
			) : h.manual ? (
				<Before title={t("direct.mac_title")} facts={[h.wired ? t("direct.mac_wired") : t("direct.mac_wifi", { way: t("direct.phone") }), t("direct.fact_rules")]}>
					<MacSteps />
					{turnOn(t("direct.mac_open"))}
				</Before>
			) : NEVER.includes(why) ? (
				<Before title={t(`direct.why_${why}`)}>
					<p>{t("direct.instead")}</p>
				</Before>
			) : (
				<Before
					title={t("direct.hotspot_title")}
					facts={[
						h.ssid ? t("direct.fact_name", { name: h.ssid }) : t("direct.fact_new"),
						t("direct.fact_internet"),
						h.drops && t("direct.fact_drops", { name: h.drops }),
						t("direct.fact_rules"),
						t("direct.fact_stop"),
					]}>
					{why && (
						<p class="hint warn" role="alert">
							{t(`direct.why_${why}`)}
						</p>
					)}
					{turnOn(t(why ? "direct.again" : "direct.hotspot_start"))}
				</Before>
			)}
			<Technical>
				<p>{t("direct.tech_why")}</p>
				{h.ip && (
					<p>
						{t("access.address_to_open")}: <code>{`${h.ip}:${h.port}`}</code>
					</p>
				)}
				{h.via && <p>{t("direct.tech_via", { name: h.via })}</p>}
				<p>{t(h.os === "win32" ? "direct.tech_windows" : h.manual ? "direct.tech_mac" : "direct.tech_linux", { port: h.port })}</p>
			</Technical>
		</>
	);
}

function PhonePanel({ direct, onLinked, iphone }: PanelProps) {
	const [net, setNet] = useState<Network | null>(null);
	useEffect(() => {
		// The address changes when the PC joins the phone's Wi-Fi.
		const read = () => void getNetwork().then(setNet, () => {});
		read();
		const timer = window.setInterval(read, 4000);
		return () => window.clearInterval(timer);
	}, []);
	const phone = usePhoneAddress(net);
	const { reached, allow } = useArrival(phone.ip, onLinked);
	return (
		<>
			<ol class="path">
				<PathStep title={t("direct.phone_1")} state={reached ? "done" : "now"}>
					<ul class="path-list">
						<li>{t("direct.phone_ios")}</li>
						{!iphone && <li>{t("direct.phone_android")}</li>}
					</ul>
				</PathStep>
				<PathStep title={t("direct.phone_2")} hint={t("direct.phone_2_hint")} state={reached ? "done" : undefined} />
				<PathStep title={t("direct.open")} hint={t("direct.phone_3_hint")} state={reached ? "done" : undefined}>
					{phone.picker}
					{phone.ip && (
						<Code src={phone.qr} alt={t("setup.qr_code_of_the_page_address")}>
							<Copied label={t("access.address_to_open")} value={`http://${phone.ip}:${direct.hotspot.port}/`} />
						</Code>
					)}
				</PathStep>
				{allow}
			</ol>
			<p class="hint">{t("direct.phone_data")}</p>
			<Technical>
				<p>{t("direct.tech_why")}</p>
				<p>{t("direct.tech_phone")}</p>
			</Technical>
		</>
	);
}

function BluetoothPanel({ direct, busy, error, change, onLinked }: PanelProps) {
	const b = direct.bluetooth;
	const why = error || (b.wanted ? b.why : "");
	return (
		<>
			{b.on ? (
				<>
					<On title={t("direct.bt_on")} detail={t("direct.bt_linked", { n: b.linked.length })} off={t("direct.bt_stop")} busy={busy} onOff={() => void change({ bluetooth: false })} />
					<p class="hint">{t("direct.bt_known")}</p>
					<CompanionApps bluetooth onLinked={onLinked} />
					{!b.linked.length && (
						<div class="net-help">
							<strong>{t("direct.bt_help")}</strong>
							<p>{t("direct.bt_help_why")}</p>
							<ol>
								<li>{t("direct.bt_help_1")}</li>
								<li>{t("direct.bt_help_2")}</li>
								<li>{t("direct.bt_help_3")}</li>
							</ol>
						</div>
					)}
				</>
			) : (
				<Before
					title={t("direct.bt_title")}
					facts={[t("direct.bt_fact_android"), t("direct.bt_fact_slow"), t("direct.bt_fact_near"), t("direct.bt_fact_settings"), direct.hotspot.os === "darwin" && t("direct.bt_fact_mac")]}>
					{why && (
						<p class="hint warn" role="alert">
							{t(`direct.why_bt_${why}`)}
						</p>
					)}
					<div class="row">
						<button type="button" class="btn primary" disabled={busy} onClick={() => void change({ bluetooth: true })}>
							<Icon name="bluetooth" size={16} />
							{t(busy ? "direct.starting" : why ? "direct.again" : "direct.bt_start")}
						</button>
						{b.wanted && (
							<button type="button" class="btn" disabled={busy} onClick={() => void change({ bluetooth: false })}>
								{t("direct.bt_stop")}
							</button>
						)}
					</div>
				</Before>
			)}
			<Technical>
				<p>{t("direct.tech_bt")}</p>
				<p>{t("direct.tech_bt_speed")}</p>
			</Technical>
		</>
	);
}

const PANELS = { hotspot: HotspotPanel, phone: PhonePanel, bluetooth: BluetoothPanel };

/** For a network whose devices cannot see each other: the two are linked without it. [iphone] leaves out what iOS cannot do. */
export function DirectConnection({ onLinked, iphone }: { onLinked: (name: string) => void; iphone?: boolean }) {
	const [direct, setDirect] = useState<Direct | null>(null);
	const [picked, setPicked] = useState<Kind | null>(null);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const [lost, setLost] = useState(false);
	useEffect(() => {
		if (busy) return;
		let alive = true;
		const read = () =>
			void api<Direct>("GET", ENDPOINT).then(
				(now) => alive && (setDirect(now), setLost(false)),
				() => alive && setLost(true)
			);
		read();
		const timer = window.setInterval(read, 3000);
		return () => {
			alive = false;
			window.clearInterval(timer);
		};
	}, [busy]);
	if (!direct)
		return (
			<p class="hint" role="status">
				{t(lost ? "direct.lost" : "android.loading")}
			</p>
		);
	const h = direct.hotspot;
	const best: Kind = !h.on && (NEVER.includes(h.why) || (h.manual && !h.wired)) ? "phone" : "hotspot";
	const kind = picked ?? (!iphone && direct.bluetooth.on && !h.on ? "bluetooth" : best);
	const change: Change = async (body) => {
		setBusy(true);
		setPicked(kind);
		setError("");
		try {
			setDirect(await api<Direct>("POST", ENDPOINT, body));
		} catch (e) {
			try {
				// Refused, the answer still says why, and the state it is in.
				const now = JSON.parse((e as Error).message) as Direct;
				setDirect(now);
				setError(now.error ?? "failed");
			} catch {
				setError("failed");
			}
		} finally {
			setBusy(false);
		}
	};
	const Panel = PANELS[kind];
	return (
		<div class="direct">
			<p class="direct-intro">{t("direct.intro")}</p>
			<div class="direct-kinds" role="group" aria-label={t("direct.title")}>
				{(["hotspot", "phone", ...(iphone ? [] : (["bluetooth"] as const))] as const).map((k) => (
					<button
						type="button"
						key={k}
						class={`cast-choice${k === kind ? " on" : ""}`}
						aria-pressed={k === kind}
						disabled={busy}
						onClick={() => {
							setPicked(k);
							setError("");
						}}>
						<Icon name={ICONS[k]} size={22} />
						<span class="cast-choice-text">
							<strong>
								{t(`direct.${k}`)}
								{k === best && <span class="direct-best">{t("direct.best")}</span>}
							</strong>
							<span class="wrap">{t(`direct.${k}_hint`)}</span>
						</span>
					</button>
				))}
			</div>
			<div class="direct-panel" key={kind}>
				<Panel direct={direct} busy={busy} error={error} change={change} onLinked={onLinked} iphone={iphone} />
			</div>
		</div>
	);
}
