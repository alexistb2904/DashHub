import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deviceAddress, deviceLabel, discoverDevices, getNetwork, type CastDevice, type CastScreen, type Network, type Settings } from "../../core/server";
import { api, say } from "../../core/store";
import { usePhoneAddress } from "./Access";
import { NetHelp, type Trouble } from "./NetHelp";
import { openScreen, ScreenDialog } from "./ScreenDialog";

type Phase = "off" | "idle" | "connecting" | "showing" | "waiting" | "failed";
type Reason = "loading" | "missing" | "wrong" | "busy" | "unreachable" | "refused" | null;
export type Screen = CastScreen & {
	url: string;
	phase: Phase;
	error: string | null;
	failures: number;
	last_ok: number | null;
	reason: Reason;
	busy: string | null;
	page: boolean;
	confirmed: boolean;
	lost: boolean;
	can: "none" | "view" | "control";
	reachable?: boolean;
};
export type CastState = { url: string; casts: Screen[] };

const PHASES: Record<Phase, string> = {
	off: "setup.cast_phase_idle",
	idle: "setup.cast_phase_idle",
	connecting: "setup.cast_phase_connecting",
	showing: "setup.cast_phase_showing",
	waiting: "setup.cast_phase_waiting",
	failed: "setup.cast_phase_failed",
};

export const getCast = (check = false) => api<CastState>("GET", `/api/admin/cast${check ? "?check=1" : ""}`);

export function useCast(every = 3000) {
	const [cast, setCast] = useState<CastState | null>(null);
	const [reachable, setReachable] = useState<Record<string, boolean | undefined>>({});
	const check = async () => {
		const out = await getCast(true).catch(() => null);
		if (out) {
			setCast(out);
			setReachable(Object.fromEntries(out.casts.map((c) => [c.ip, c.reachable])));
		}
	};
	useEffect(() => {
		let alive = true;
		const poll = () =>
			void getCast()
				.then((c) => alive && setCast(c))
				.catch(() => {});
		poll();
		void check();
		const id = setInterval(poll, every);
		return () => {
			alive = false;
			clearInterval(id);
		};
	}, [every]);
	return { cast: cast && { ...cast, casts: cast.casts.map((c) => ({ ...c, reachable: reachable[c.ip] })) }, check };
}

export function PageCode({ url }: { url: string }) {
	const [net, setNet] = useState<Network | null>(null);
	useEffect(
		() =>
			void getNetwork()
				.then(setNet)
				.catch(() => {}),
		[]
	);
	const phone = usePhoneAddress(net);
	return (
		<div class="cast-qr">
			<img src={phone.qr} width={148} height={148} alt={t("setup.qr_code_of_the_page_address")} />
			<div class="cast-qr-text">
				<strong>{t("setup.open_it_in_a_browser")}</strong>
				{phone.picker}
				<code dir="ltr">{phone.ip ? url.replace(/\/\/[^/:]+/, `//${phone.ip}`) : url}</code>
				<span class="hint">{t("setup.scan_it_or_type_the_address")}</span>
			</div>
		</div>
	);
}

function diagnose(c: Screen): string | null {
	if (c.reachable === false || c.reason === "unreachable") return t("setup.the_device_doesnt_answer_at_ip", { ip: c.ip });
	if (c.phase === "failed") return t("setup.the_device_answers_but_refused_the_cast");
	if (c.phase === "waiting") return t("setup.cast_waits_for", { app: c.busy ?? "" });
	if (c.phase !== "showing" || c.confirmed) return null;
	if (c.lost) return t("settings.cast_lost");
	if (c.reason === "loading") return t("setup.cast_loading");
	if (c.page) return t("setup.cast_wrong_pages");
	return c.reason === "missing" ? t("setup.cast_reloaded") : t("setup.the_page_shows_but_hasnt_connected");
}

function troubleOf(c: Screen): Trouble | null {
	if (c.reachable === false || c.reason === "unreachable") return "silent";
	if (c.phase === "failed") return "refused";
	if (c.phase !== "showing" || c.confirmed || c.reason === "loading" || c.page) return null;
	return "blocked";
}

type Step = { on: boolean; pending?: boolean; label: string; fix?: string };

function CastStatus({ screen, url, check }: { screen: Screen; url: string; check: () => Promise<void> }) {
	const [busy, setBusy] = useState(false);
	const problem = diagnose(screen);
	const trouble = troubleOf(screen);
	const run = async (cast: boolean) => {
		setBusy(true);
		try {
			if (cast) {
				const out = await api<{ ok: boolean; error?: string }>("POST", "/api/admin/cast", { ip: screen.ip });
				if (!out.ok) say(out.error ? t("setup.cast_failed_because", { error: out.error }) : t("setup.the_device_didnt_answer_check_that"));
			}
			await check();
		} finally {
			setBusy(false);
		}
	};
	const steps: Step[] = [
		{ on: screen.reachable !== false && screen.phase !== "off", pending: screen.reachable === undefined, label: t("setup.device_answers_on_the_network", { ip: screen.ip }) },
		{ on: screen.phase === "showing", pending: screen.phase === "connecting" && screen.reachable !== false, label: t("setup.dashhub_page_showing"), fix: "setup.fix_show" },
		{ on: screen.page, pending: screen.reason === "loading" && !screen.lost, label: t("setup.page_connected_to_this_pc"), fix: "setup.fix_connect" },
		{ on: screen.confirmed, label: t("setup.right_pages_loaded"), fix: "setup.fix_reload" },
		{ on: screen.can === "control", label: screen.can === "control" ? t("setup.this_screen_can_act") : t("setup.this_screen_can_only_view") },
	];
	const broken = steps.findIndex((s, i) => !s.on && i < 4);
	return (
		<section class="cast-status" aria-label={t("setup.cast_diagnosis")}>
			<div class="cast-status-head">
				<span class="label">{t("setup.cast_diagnosis")}</span>
				{(broken < 0 || screen.phase !== "showing") && <span class={`cast-phase${broken < 0 ? " on" : ""}`}>{t(PHASES[screen.phase])}</span>}
				<button type="button" class="btn ghost small" disabled={busy} onClick={() => void run(false)}>
					<Icon name="refresh" size={14} />
					{t("setup.check_again")}
				</button>
			</div>
			<ol class="cast-steps">
				{steps.map((s, i) => {
					const here = i === broken && !s.pending;
					const state = s.on ? "on" : here ? "broken" : i === broken ? "pending" : "off";
					return (
						<li key={i} class={`cast-step ${state}`}>
							<span class="cast-mark" aria-hidden="true">
								{s.on ? <Icon name="check" size={14} /> : here ? <Icon name="alert" size={14} /> : null}
							</span>
							<span class="cast-step-text">
								<span>{s.label}</span>
								<span class="sr">{s.on ? t("setup.done") : t("setup.not_yet")}</span>
								{here && problem && (
									<span class="cast-why" role="status">
										{problem}
									</span>
								)}
							</span>
							{here && (
								<button type="button" class="btn small" disabled={busy} onClick={() => void run(!!s.fix)}>
									{busy ? t("setup.showing") : t(s.fix ?? "setup.check_again")}
								</button>
							)}
						</li>
					);
				})}
			</ol>
			{broken < 0 && problem && (
				<p class="hint warn" role="status">
					{problem}
				</p>
			)}
			{trouble && <NetHelp trouble={trouble} />}
			{problem && (
				<details class="cast-more">
					<summary>{t("setup.open_it_in_a_browser")}</summary>
					<PageCode url={url} />
				</details>
			)}
			{broken < 0 && (
				<button type="button" class="btn ghost small cast-again" disabled={busy} onClick={() => void run(true)}>
					<Icon name="broadcast" size={14} />
					{busy ? t("setup.showing") : t("setup.cast_again")}
				</button>
			)}
		</section>
	);
}

export function CastScreens({ settings, onSave, names }: { settings: Settings; onSave: (patch: Partial<Settings>) => Promise<boolean>; names?: Record<string, string> }) {
	const { cast, check } = useCast();
	const [devices, setDevices] = useState<CastDevice[] | null>(null);
	const [scanning, setScanning] = useState(false);
	const [draft, setDraft] = useState("");
	const [open, setOpen] = useState<string | null>(null);
	const saved = settings.casts;
	const asked = openScreen.value;
	useEffect(() => {
		const ip = asked?.startsWith("c:") && asked.slice(2);
		if (ip && saved.some((c) => c.ip === ip)) {
			setOpen(ip);
			openScreen.value = null;
		}
	}, [asked, saved]);
	const live = new Map((cast?.casts ?? []).map((c) => [c.ip, c]));
	const put = async (casts: CastScreen[]) => {
		const ok = await onSave({ casts });
		if (ok) void check();
		return ok;
	};
	const scan = async () => {
		setScanning(true);
		try {
			setDevices((await discoverDevices()).devices);
		} finally {
			setScanning(false);
		}
	};
	const add = async (address: string, name = "") => {
		const ip = address.toLowerCase();
		if (!deviceAddress(ip)) return say(t("setup.enter_an_address_like"));
		if (await put([...saved.filter((c) => c.ip !== ip), { ip, name, show: "" }])) setOpen(ip);
	};
	const found = (devices ?? []).filter((x) => x.screen && !saved.some((c) => c.ip === x.ip));
	const editing = saved.find((c) => c.ip === open);

	return (
		<div class="access">
			<div class="row">
				<button type="button" id="cast-search" class="btn" disabled={scanning} onClick={() => void scan()}>
					<Icon name="search" size={16} />
					{scanning ? t("setup.searching") : t("settings.cast_search")}
				</button>
			</div>
			{found.length > 0 && (
				<div class="field">
					<span class="label">{t("setup.found_on_the_network")}</span>
					<span class="chips">
						{found.map((x) => (
							<button type="button" key={x.ip} class="chip" onClick={() => void add(x.ip, x.name)}>
								<Icon name="plus" size={14} />
								{deviceLabel(x.ip, x.name)}
							</button>
						))}
					</span>
				</div>
			)}
			{devices?.length === 0 && !scanning && (
				<div role="status">
					<span class="hint">{t("setup.no_cast_device_found_check_that")}</span>
					<NetHelp trouble="none" />
				</div>
			)}
			<div class="field">
				<label class="label" for="cast-ip">
					{t("setup.cast_device_address")}
				</label>
				<div class="row">
					<input
						id="cast-ip"
						placeholder="192.168.1.20"
						value={draft}
						onInput={(e) => setDraft(e.currentTarget.value)}
						onKeyDown={(e) => e.key === "Enter" && void add(draft.trim()).then(() => setDraft(""))}
					/>
					<button type="button" class="btn" onClick={() => void add(draft.trim()).then(() => setDraft(""))}>
						<Icon name="plus" size={16} />
						{t("setup.add_screen")}
					</button>
				</div>
			</div>
			{editing && (
				<ScreenDialog
					key={editing.ip}
					kind="cast"
					device={`c:${editing.ip}`}
					title={deviceLabel(editing.ip, editing.name || names?.[editing.ip])}
					value={editing}
					defaultBackup={settings.display_failover}
					suggest={devices?.find((x) => x.ip === editing.ip)?.name || names?.[editing.ip]}
					status={live.get(editing.ip) && cast?.url ? <CastStatus screen={live.get(editing.ip)!} url={cast.url} check={check} /> : null}
					removeLabel={t("setup.remove_this_screen")}
					onClose={() => setOpen(null)}
					onRemove={() => void put(saved.filter((x) => x.ip !== editing.ip)).then(() => setOpen(null))}
					onSave={(patch) => void put(saved.map((x) => (x.ip === editing.ip ? { ...x, ...patch, name: patch.name ?? x.name } : x))).then((ok) => ok && setOpen(null))}
				/>
			)}
		</div>
	);
}
