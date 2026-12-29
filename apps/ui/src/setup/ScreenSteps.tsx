import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { castTo, checkPort, deviceAddress, deviceLabel, discoverDevices, getNetwork, getSettings, type AccessState, type Can, type CastDevice, type Network } from "../core/server";
import { hosting } from "../core/store";
import { AccessList, Allow, connections, useAccess, usePhoneAddress, WebAddress } from "../editor/screens/Access";
import { PageCode, useCast } from "../editor/screens/Cast";
import { WayBody, Ways, type Way } from "../editor/screens/CompanionApps";
import { NetHelp } from "../editor/screens/NetHelp";
import { ReportProblem } from "../editor/help/ReportProblem";
import { DeckGrid, type Grid } from "../editor/StreamDeck";
import { PathStep, Switch } from "../editor/ui";
import { Choice, PLACES, save, type Ctx, type Mode, type Place, type Ready } from "./parts";

const sv = () => (hosting.value === "server" ? "_server" : "");
type Savers = Record<string, () => Promise<void>>;

function FixedNote({ text }: { text: string }) {
	return (
		<p class="su-note">
			<Icon name="wifi" size={16} />
			<span>{text}</span>
		</p>
	);
}

function NetworkSettings({ ctx, savers }: { ctx: Ctx; savers: Savers }) {
	const s = ctx.view.settings;
	const [net, setNet] = useState<Network | null>(null);
	const [picked, setPicked] = useState<string[] | null>(null);
	const [port, setPort] = useState(String(s.port));
	const [free, setFree] = useState<boolean | null>(null);
	const [open, setOpen] = useState(false);
	useEffect(() => void getNetwork().then(setNet), []);
	useEffect(() => {
		const id = setTimeout(() => void checkPort(Number(port) || 0).then((r) => setFree(r.free)), 250);
		return () => clearTimeout(id);
	}, [port]);
	savers.network = async () => {
		const n = Number(port);
		if (!Number.isInteger(n) || n < 1024 || n > 65535 || free === false) {
			throw new Error(t("setup.this_port_cant_be_used_pick"));
		}
		if (picked || n !== s.port) await save({ ...(picked && { interfaces: picked, pc_ip: "auto" }), port: n }, ctx);
	};
	const { list, chosen: saved } = connections(net, s);
	const chosen = picked ?? saved;
	const toggle = (name: string) => setPicked(chosen.includes(name) ? chosen.filter((n) => n !== name) : [...chosen, name]);
	const detected = net?.interfaces.find((i) => i.ip === net.detected);
	const unreachable =
		!!net &&
		(!net.detected ||
			/^(127|0|169\.254)\./.test(net.detected) ||
			(net.interfaces.length > 0 && !detected) ||
			(saved.length > 0 && list.every((c) => !saved.includes(c.name) || !c.ips.length)));
	const needed = free === false || unreachable;
	useEffect(() => {
		if (needed) setOpen(true);
	}, [needed]);
	return (
		<details class="advanced su-more" open={open}>
			<summary>
				<Icon name="chevron-down" size={14} />
				{t("setup.network_settings")}
			</summary>
			<p class="su-hint">{t(`setup.the_screen_loads_its_pages_from${sv()}`)}</p>
			<h2>{t(`setup.this_pcs_address${sv()}`)}</h2>
			<div class="su-keys">
				<Choice on={!chosen.length} icon="monitor" title={t("setup.automatic")} hint={detected?.name ?? net?.detected ?? "…"} onClick={() => setPicked([])} />
				{list.map((c) => (
					<Choice
						key={c.name}
						on={chosen.includes(c.name)}
						icon="plug"
						title={[...new Set(c.ips)].join(", ") || t("settings.disconnected")}
						hint={c.name}
						onClick={() => toggle(c.name)}
					/>
				))}
			</div>
			{list.length > 1 && <p class="su-hint">{t(`setup.several_networks_hint${sv()}`)}</p>}
			<FixedNote
				text={ctx.mode === "cast" ? `${t(`setup.if_you_can_give_this_pc${sv()}`)} ${t("setup.do_the_same_for_the_cast")}` : t(`setup.if_you_can_give_this_pc${sv()}`)}
			/>
			<h2>{t("setup.port")}</h2>
			<div class="su-row">
				<input class="su-port" inputMode="numeric" aria-label={t("setup.port")} value={port} onInput={(e) => setPort(e.currentTarget.value.replace(/\D/g, ""))} />
				<button type="button" class="btn" onClick={() => void checkPort("random").then((r) => setPort(String(r.port)))}>
					{t("setup.random")}
				</button>
			</div>
			<p class={`su-hint${free === false ? " warn" : ""}`}>{free === false ? t("setup.another_app_already_uses_this_port") : t("setup.only_change_the_port_if_it")}</p>
		</details>
	);
}

function saveScreens(ips: string[], ctx: Ctx, names: Record<string, string>) {
	const before = ctx.view.settings.casts;
	const casts = ips.map((ip) => before.find((c) => c.ip === ip) ?? { ip, name: names[ip] ?? "", show: "" });
	const same = casts.length === before.length && casts.every((c, i) => c.ip === before[i].ip);
	return same ? Promise.resolve() : save({ casts }, ctx);
}

function useDevices(onFound?: (found: CastDevice[]) => void) {
	const [devices, setDevices] = useState<CastDevice[] | null>(null);
	const [scanning, setScanning] = useState(false);
	const scan = async () => {
		setScanning(true);
		try {
			const found = (await discoverDevices()).devices;
			setDevices(found);
			onFound?.(found);
		} finally {
			setScanning(false);
		}
	};
	useEffect(() => void scan(), []);
	return { devices, scanning, scan };
}

function Scanning() {
	return (
		<div class="su-key su-scan" role="status">
			<span class="su-radar" aria-hidden="true">
				<i />
				<i />
				<i />
				<Icon name="monitor" size={24} />
			</span>
			<span class="su-key-title">{t("setup.searching")}</span>
			<span class="su-key-hint">{t("setup.this_takes_a_few_seconds")}</span>
		</div>
	);
}

function NothingFound() {
	return (
		<div role="status">
			<p class="su-hint warn">{t("setup.no_cast_device_found_check_that")}</p>
			<NetHelp trouble="none" />
		</div>
	);
}

function NoneFound({ ctx, scan }: { ctx: Ctx; scan: () => unknown }) {
	return (
		<div class="su-row">
			<button type="button" class="btn primary" onClick={() => void scan()}>
				<Icon name="refresh" size={16} />
				{t("setup.search_again")}
			</button>
			<button type="button" class="btn" onClick={() => ctx.setMode("web")}>
				<Icon name="globe" size={16} />
				{t("setup.use_a_browser_instead")}
			</button>
		</div>
	);
}

function SearchAgain({ scanning, scan }: { scanning: boolean; scan: () => unknown }) {
	return (
		<div class="su-row">
			<button type="button" class="btn ghost" disabled={scanning} onClick={() => void scan()}>
				<Icon name="refresh" size={16} />
				{scanning ? t("setup.searching") : t("setup.search_again")}
			</button>
		</div>
	);
}

function CastPick({ ctx, ip, setIp, names }: { ctx: Ctx; ip: string; setIp: (ip: string) => void; names: Record<string, string> }) {
	const [manual, setManual] = useState(false);
	const [test, setTest] = useState<"idle" | "busy" | "ok" | "fail">("idle");
	const { devices, scanning, scan } = useDevices((found) => {
		for (const d of found) names[d.ip] = d.name;
		const touch = found.filter((d) => d.touch);
		if (!ip && touch.length === 1) setIp(touch[0].ip);
	});
	const show = async () => {
		setTest("busy");
		try {
			await saveScreens([ip], ctx, names);
			const r = await castTo(ip);
			setTest(r.ok ? "ok" : "fail");
			if (r.ok) ctx.setHubLit(true);
		} catch {
			setTest("fail");
		}
	};
	const known = devices?.some((d) => d.ip === ip);
	const typed = manual || (!!ip && devices !== null && !known);
	return (
		<>
			<PathStep title={t("setup.flow_pick")} hint={t("setup.dashhub_looks_for_cast_devices")} state={ip ? "done" : "now"}>
				<div class="su-keys" aria-busy={scanning}>
					{scanning && <Scanning />}
					{(devices ?? []).map((d) => (
						<Choice
							key={d.ip}
							on={ip === d.ip}
							icon={d.screen ? "monitor" : "volume"}
							title={d.name}
							disabled={!d.screen}
							hint={!d.screen ? t("setup.no_screen") : d.touch ? d.ip : t("setup.display_only_ip", { ip: d.ip })}
							onClick={() => {
								setIp(d.ip);
								setManual(false);
								setTest("idle");
							}}
						/>
					))}
					<Choice on={typed} icon="plus" title={t("setup.enter_an_address")} hint={t("setup.if_yours_isnt_listed")} onClick={() => setManual(true)} />
				</div>
				{devices?.length === 0 && !scanning && !typed && <NothingFound />}
				{typed && (
					<div class="su-row">
						<input
							class="su-port"
							placeholder="192.168.1.20"
							aria-label={t("setup.cast_device_address")}
							value={ip}
							onInput={(e) => {
								setIp(e.currentTarget.value.trim().toLowerCase());
								setTest("idle");
							}}
						/>
					</div>
				)}
				{devices?.length === 0 && !scanning && !typed ? <NoneFound ctx={ctx} scan={scan} /> : <SearchAgain scanning={scanning} scan={scan} />}
			</PathStep>
			<PathStep title={t("setup.flow_show")} state={test === "ok" ? "done" : ip ? "now" : undefined}>
				<div class="su-row">
					<button type="button" class={`btn${ctx.hubLit ? "" : " primary"}`} disabled={!ip || test === "busy"} onClick={() => void show()}>
						<Icon name="play" size={16} />
						{test === "busy" ? t("setup.showing") : t("setup.show_it_on_the_device")}
					</button>
				</div>
				{test === "ok" && (
					<p class="su-ok">
						<Icon name="check" size={16} />
						{t("setup.the_page_is_showing_on_your")}
					</p>
				)}
				{test === "fail" && <CastFailed ip={ip} />}
			</PathStep>
		</>
	);
}

function CastPickMany({ ctx, ips, setIps, names }: { ctx: Ctx; ips: string[]; setIps: (ips: string[]) => void; names: Record<string, string> }) {
	const [manual, setManual] = useState(false);
	const [draft, setDraft] = useState("");
	const [test, setTest] = useState<Record<string, "busy" | "ok" | "fail">>({});
	const { devices, scanning, scan } = useDevices((found) => found.forEach((d) => (names[d.ip] = d.name)));
	const toggle = (ip: string) => {
		setIps(ips.includes(ip) ? ips.filter((x) => x !== ip) : [...ips, ip]);
		setTest(({ [ip]: _, ...rest }) => rest);
	};
	const add = () => {
		const ip = draft.trim().toLowerCase();
		if (!deviceAddress(ip)) return;
		if (!ips.includes(ip)) setIps([...ips, ip]);
		setDraft("");
	};
	const show = async () => {
		setTest(Object.fromEntries(ips.map((ip) => [ip, "busy"])));
		try {
			await saveScreens(ips, ctx, names);
		} catch {
			return setTest(Object.fromEntries(ips.map((ip) => [ip, "fail"])));
		}
		await Promise.all(
			ips.map(async (ip) => {
				const r = await castTo(ip).catch(() => ({ ok: false }));
				setTest((now) => ({ ...now, [ip]: r.ok ? "ok" : "fail" }));
				if (r.ok) ctx.setHubLit(true);
			})
		);
	};
	const state = (ip: string) =>
		test[ip] === "ok" ? t("setup.cast_phase_showing") : test[ip] === "fail" ? t("setup.no_answer") : test[ip] === "busy" ? t("setup.showing") : undefined;
	const typed = ips.filter((ip) => !devices?.some((d) => d.ip === ip));
	const failed = ips.find((ip) => test[ip] === "fail");
	const busy = Object.values(test).includes("busy");
	return (
		<>
			<PathStep title={t("setup.flow_pick")} hint={t("setup.tick_every_screen")} state={ips.length ? "done" : "now"}>
				<div class="su-keys" aria-busy={scanning}>
					{scanning && <Scanning />}
					{(devices ?? []).map((d) => (
						<Choice
							key={d.ip}
							on={ips.includes(d.ip)}
							icon={d.screen ? "monitor" : "volume"}
							title={d.name}
							disabled={!d.screen}
							hint={!d.screen ? t("setup.no_screen") : (state(d.ip) ?? d.ip)}
							onClick={() => toggle(d.ip)}
						/>
					))}
					{typed.map((ip) => (
						<Choice key={ip} on icon="monitor" title={ip} hint={state(ip) ?? t("setup.typed_address")} onClick={() => toggle(ip)} />
					))}
					<Choice on={manual} icon="plus" title={t("setup.enter_an_address")} hint={t("setup.if_yours_isnt_listed")} onClick={() => setManual(true)} />
				</div>
				{devices?.length === 0 && !scanning && !manual && !typed.length && <NothingFound />}
				{manual && (
					<div class="su-row">
						<input
							class="su-port"
							placeholder="192.168.1.20"
							aria-label={t("setup.cast_device_address")}
							value={draft}
							onInput={(e) => setDraft(e.currentTarget.value)}
							onKeyDown={(e) => e.key === "Enter" && add()}
						/>
						<button type="button" class="btn" onClick={add}>
							<Icon name="plus" size={16} />
							{t("setup.add_screen")}
						</button>
					</div>
				)}
				{devices?.length === 0 && !scanning && !ips.length && !manual ? <NoneFound ctx={ctx} scan={scan} /> : <SearchAgain scanning={scanning} scan={scan} />}
			</PathStep>
			<PathStep title={t("setup.flow_show")} state={ips.some((ip) => test[ip] === "ok") ? "done" : ips.length ? "now" : undefined}>
				<div class="su-row">
					<button type="button" class={`btn${ctx.hubLit ? "" : " primary"}`} disabled={!ips.length || busy} onClick={() => void show()}>
						<Icon name="play" size={16} />
						{busy ? t("setup.showing") : t("setup.show_it_on_n_screens", { n: ips.length })}
					</button>
				</div>
				{failed && <CastFailed ip={failed} />}
				<p class="su-note">
					<Icon name="layers" size={16} />
					<span>{t("setup.each_screen_follows_the_pc_for_now")}</span>
				</p>
			</PathStep>
		</>
	);
}

function CastFailed({ ip }: { ip: string }) {
	const { cast } = useCast(5000);
	const screen = cast?.casts.find((c) => c.ip === ip);
	const why =
		screen?.reachable === false
			? t("setup.the_device_doesnt_answer_at_ip", { ip })
			: screen?.reachable
				? t("setup.the_device_answers_but_refused_the_cast")
				: t("setup.the_device_didnt_answer_check_that");
	return (
		<>
			<p class="su-hint warn" role="alert">
				{why}
			</p>
			<NetHelp trouble={screen?.reachable ? "refused" : "silent"} />
			{cast && <PageCode url={cast.url} />}
			<ReportProblem
				what="the page did not open on a Cast device"
				facts={[
					`Reachable: ${screen?.reachable ?? "unknown"}`,
					screen?.phase && `Phase: ${screen.phase}`,
					screen?.reason && `Reason: ${screen.reason}`,
					screen?.error && `Error: ${screen.error}`,
				]}
			/>
		</>
	);
}

function SeenDevice({
	ctx,
	live,
	ip,
	networks,
	refresh,
	onUsb,
	onDirect,
}: {
	ctx: Ctx;
	live: AccessState;
	ip?: string;
	networks: number;
	refresh: () => void;
	onUsb?: () => void;
	onDirect?: () => void;
}) {
	const s = ctx.view.settings;
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const clients = live.clients ?? s.clients;
	const [granted, setGranted] = useState<string>();
	const shown =
		live.connected.find((x) => clients.some((c) => c.ip === x)) ??
		(s.others !== "none" ? live.connected[0] : undefined) ??
		(granted && clients.some((c) => c.ip === granted) ? granted : undefined);
	const allow = async (can: Can) => {
		if (!ip) return;
		setBusy(true);
		setError("");
		try {
			const { settings } = await getSettings();
			await save({ clients: [...settings.clients.filter((c) => c.ip !== ip), { ip, can }] }, ctx);
			setGranted(ip);
			refresh();
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	if (ip) {
		const name = deviceLabel(ip, live.names?.[ip]);
		return (
			<section class="su-seen asks" aria-live="polite">
				<div class="su-seen-head">
					<Icon name="smartphone" size={24} />
					<span class="su-seen-text">
						<strong>{t("setup.seen_asks", { name })}</strong>
						<span>{t("setup.seen_asks_hint")}</span>
					</span>
				</div>
				{ip === live.shared && (
					<p class="su-hint warn" role="note">
						{t("access.shared_address", { ip })}
					</p>
				)}
				<div class="su-row">
					<Allow label={name} busy={busy} onAllow={(can) => void allow(can)} />
					{error && (
						<span class="su-error" role="alert">
							{error}
						</span>
					)}
				</div>
			</section>
		);
	}
	if (shown) {
		return (
			<section class="su-seen ok" aria-live="polite">
				<div class="su-seen-head">
					<Icon name="check" size={24} />
					<span class="su-seen-text">
						<strong>{t("setup.seen_allowed", { name: deviceLabel(shown, live.names?.[shown]) })}</strong>
					</span>
				</div>
			</section>
		);
	}
	return <Waiting networks={networks} onUsb={onUsb} onDirect={onDirect} />;
}

function Waiting({ networks, onUsb, onDirect }: { networks: number; onUsb?: () => void; onDirect?: () => void }) {
	const [long, setLong] = useState(false);
	useEffect(() => {
		const timer = window.setTimeout(() => setLong(true), 20000);
		return () => window.clearTimeout(timer);
	}, []);
	return (
		<section class="su-seen" aria-live="polite">
			<div class="su-seen-head">
				<span class="su-radar" aria-hidden="true">
					<i />
					<i />
					<i />
					<Icon name="smartphone" size={20} />
				</span>
				<span class="su-seen-text">
					<strong>{t("setup.seen_waiting")}</strong>
					<span>{t("setup.seen_waiting_hint")}</span>
				</span>
			</div>
			{long && (
				<>
					<NetHelp trouble="browser" onUsb={onUsb} onDirect={onDirect} />
					<ReportProblem what="no device opened the page in a browser" facts={[`Networks on this PC: ${networks}`]} />
				</>
			)}
		</section>
	);
}

function BrowserPick({ ctx, onUsb, onDirect }: { ctx: Ctx; onUsb?: () => void; onDirect?: () => void }) {
	const s = ctx.view.settings;
	const [live, refreshAccess] = useAccess();
	const [net, setNet] = useState<Network | null>(null);
	useEffect(() => void getNetwork().then(setNet), []);
	const phone = usePhoneAddress(net);
	const clients = live.clients ?? s.clients;
	const allowed = live.connected.find((ip) => clients.some((c) => c.ip === ip)) ?? (s.others !== "none" ? live.connected[0] : undefined);
	useEffect(() => ctx.setSeen(allowed ?? null), [allowed]);
	const asking = live.refused.find((ip) => !s.casts.some((c) => c.ip === ip) && !clients.some((c) => c.ip === ip));
	const reached = !!asking || !!allowed;
	return (
		<>
			<div class="su-connect">
				<ol class="path">
					<PathStep title={t("setup.flow_wifi")} hint={t("setup.flow_wifi_hint")} state={reached ? "done" : undefined} />
					<PathStep title={t(ctx.mode === "web" ? "setup.flow_type" : "setup.flow_scan")} state={reached ? "done" : "now"}>
						<div class="su-qr">
							<img src={phone.qr} width={184} height={184} alt={t("setup.qr_code_of_the_page_address")} />
							<div class="su-qr-text">
								<h2>{t("access.address_to_open")}</h2>
								{phone.picker}
								<WebAddress view={ctx.view} detected={phone.ip ?? net?.detected} bare />
							</div>
						</div>
					</PathStep>
					<PathStep title={t("setup.flow_allow")} state={asking ? "now" : allowed ? "done" : undefined}>
						<SeenDevice ctx={ctx} live={live} ip={asking} networks={net?.interfaces.length ?? 0} refresh={refreshAccess} onUsb={onUsb} onDirect={onDirect} />
					</PathStep>
				</ol>
				<aside class="su-tips">
					{ctx.mode === "iphone" && (
						<p class="su-note">
							<Icon name="plus" size={16} />
							<span>{t("setup.iphone_home_screen")}</span>
						</p>
					)}
					{(ctx.mode === "iphone" || ctx.mode === "phone") && (
						<p class="su-note">
							<Icon name="sun" size={16} />
							<span>{t(ctx.mode === "iphone" ? "setup.stay_awake_ios" : "setup.stay_awake_android")}</span>
						</p>
					)}
					{ctx.mode === "web" && (
						<p class="su-note">
							<Icon name="monitor" size={16} />
							<span>{t("setup.echo_show_hint")}</span>
						</p>
					)}
				</aside>
			</div>
			<details class="advanced su-more">
				<summary>
					<Icon name="chevron-down" size={14} />
					{t("access.who_can_use_it")}
				</summary>
				<p class="su-hint su-hint-top">{t("access.only_devices_you_allow")}</p>
				<AccessList settings={s} live={{ ...live, refused: live.refused.filter((ip) => ip !== asking) }} onSave={(patch) => save(patch, ctx)} refresh={refreshAccess} />
				<FixedNote text={t("access.dashhub_recognizes_devices_by_their_ip")} />
			</details>
		</>
	);
}

function WayPick({ ctx }: { ctx: Ctx }) {
	const android = ctx.mode === "phone";
	const [way, setWay] = useState<Way>(android ? "app" : "browser");
	const to = (next: Way) => (hosting.value === "server" ? undefined : () => setWay(next));
	return (
		<>
			<Ways value={way} onChange={setWay} only={android ? ["app", "browser", "direct", "usb", "old"] : ["browser", "direct"]} />
			{way === "browser" ? (
				<BrowserPick ctx={ctx} onUsb={android ? to("usb") : undefined} onDirect={to("direct")} />
			) : (
				<WayBody way={way} onLinked={ctx.setSeen} iphone={ctx.mode === "iphone"} />
			)}
		</>
	);
}

function CastScreens({ ctx, savers }: { ctx: Ctx; savers: Savers }) {
	const s = ctx.view.settings;
	const [ip, setIp] = useState(s.hub_ip);
	const [many, setMany] = useState(s.casts.length > 1);
	const [ips, setIps] = useState(s.casts.map((c) => c.ip));
	const names = useRef<Record<string, string>>({});
	savers.screens = async () => {
		if (many) await saveScreens(ips, ctx, names.current);
		else if (ip) await saveScreens([ip], ctx, names.current);
	};
	return (
		<ol class="path">
			<PathStep title={t("setup.how_many_screens")} state="done">
				<div class="su-keys">
					<Choice on={!many} icon="monitor" title={t("setup.one_screen")} hint={t("setup.one_screen_hint")} onClick={() => setMany(false)} />
					<Choice on={many} icon="layers" title={t("setup.several_screens")} hint={t("setup.several_screens_hint")} onClick={() => setMany(true)} />
				</div>
			</PathStep>
			{many ? <CastPickMany ctx={ctx} ips={ips} setIps={setIps} names={names.current} /> : <CastPick ctx={ctx} ip={ip} setIp={setIp} names={names.current} />}
		</ol>
	);
}

const DEVICES: [Mode, string, string, string][] = [
	["phone", "smartphone", "setup.device_android", "setup.device_phone_hint"],
	["iphone", "tablet", "setup.device_iphone", "setup.device_iphone_hint"],
	["cast", "tv", "setup.device_cast", "setup.nest_hub_chromecast_tv"],
	["web", "devices", "setup.device_other", "setup.device_other_hint"],
	["deck", "grid", "streamdeck.title", "streamdeck.setup_hint"],
];

function DeviceKeys({ ctx }: { ctx: Ctx }) {
	return (
		<div class="su-keys su-devices">
			{DEVICES.map(([mode, icon, title, hint]) => (
				<Choice
					key={mode}
					on={ctx.mode === mode}
					icon={icon}
					title={t(title)}
					hint={t(mode === "phone" ? `setup.device_phone_hint${sv()}` : hint)}
					onClick={() => ctx.setMode(mode)}
				/>
			))}
		</div>
	);
}

/** This computer and a phone beside it, with the widgets where they will be. */
function PlaceArt({ place }: { place: Place }) {
	const [desk, phone] = [place !== "screens", place !== "desktop"];
	return (
		<svg class="su-art" viewBox="0 0 132 80" aria-hidden="true">
			<g transform={phone ? undefined : "translate(12)"}>
				<rect class="line" x="9" y="5" width="90" height="56" rx="5" />
				<path class="line" d="M42 74h24M54 61v13" />
				{desk ? <path class="lit" d="M62 12h14v10H62zM79 12h13v10H79zM62 25h30v12H62z" /> : <path class="dim" d="M20 17h46v30H20z" />}
			</g>
			{phone && (
				<>
					<rect class="line front" x="92" y="28" width="28" height="48" rx="5" />
					<path class="lit" d="M97 34h18v12H97zM97 49h8v9h-8zM107 49h8v9h-8zM97 61h18v9H97z" />
				</>
			)}
		</svg>
	);
}

export function DeviceStep({ ctx }: { ctx: Ctx }) {
	if (ctx.place)
		return (
			<>
				<h1>{t("setup.place_title")}</h1>
				<p class="su-lead">{t("setup.place_lead")}</p>
				<div class="su-places" role="group" aria-label={t("setup.place_title")}>
					{PLACES.map((p) => (
						<Choice
							key={p}
							on={ctx.place === p}
							art={<PlaceArt place={p} />}
							title={t(`setup.place_${p}`)}
							hint={t(`setup.place_${p}_hint`)}
							onClick={() => ctx.setPlace(p)}
						/>
					))}
				</div>
				{ctx.place === "desktop" ? (
					<p class="su-note su-place-note">
						<Icon name="smartphone" size={16} />
						<span>{t("setup.place_desktop_note")}</span>
					</p>
				) : (
					<>
						<h2>{t("setup.place_which")}</h2>
						<DeviceKeys ctx={ctx} />
					</>
				)}
			</>
		);
	return (
		<>
			<h1>{t("setup.device_title")}</h1>
			<p class="su-lead">{t("setup.device_lead")}</p>
			<DeviceKeys ctx={ctx} />
		</>
	);
}

const CONNECT: Record<Mode, [title: string, lead?: string]> = {
	phone: ["setup.connect_android", "setup.way_ask"],
	iphone: ["setup.connect_iphone"],
	web: ["setup.connect_web"],
	cast: ["setup.connect_cast"],
	deck: ["setup.connect_deck"],
};

export function Autostart({ ctx }: { ctx: Ctx }) {
	if (!ctx.view.managed) return null;
	return (
		<label class="su-switch">
			<Switch checked={ctx.view.settings.autostart} label={t("setup.start_dashhub_when_you_sign_in")} onChange={(autostart) => void save({ autostart }, ctx)} />
			<span>{t("setup.start_dashhub_when_you_sign_in_2")}</span>
		</label>
	);
}

export function Connect({ ctx, onReady, onGrid }: { ctx: Ctx; onReady: Ready; onGrid: (grid: Grid, first: string) => void }) {
	const savers = useRef<Savers>({}).current;
	onReady(async () => {
		for (const run of Object.values(savers)) await run();
	});
	const [title, lead] = ctx.mode ? CONNECT[ctx.mode] : ["setup.connect_title", "setup.connect_title_lead"];
	if (ctx.mode !== "cast") delete savers.screens;
	if (ctx.mode === "deck") delete savers.network;
	return (
		<>
			<h1>{t(title)}</h1>
			{lead && <p class="su-lead">{t(lead)}</p>}
			{!ctx.mode && <DeviceKeys ctx={ctx} />}
			{ctx.mode === "deck" && (
				<div class="sd-setup su-deck">
					<p class="hint">{t("streamdeck.intro")}</p>
					<DeckGrid onGrid={onGrid} />
					<p class="hint">{t("streamdeck.setup_next")}</p>
				</div>
			)}
			{(ctx.mode === "phone" || ctx.mode === "iphone" || ctx.mode === "web") && <WayPick key={ctx.mode} ctx={ctx} />}
			{ctx.mode === "cast" && <CastScreens ctx={ctx} savers={savers} />}
			{ctx.mode && ctx.mode !== "deck" && <NetworkSettings ctx={ctx} savers={savers} />}
			<Autostart ctx={ctx} />
		</>
	);
}
