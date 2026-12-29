import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { checkPort, getNetwork, getSettings, restartAndOpen, saveSettings, type AccessState, type Network, type SettingsView } from "../../core/server";
import { say } from "../../core/store";
import { AccessAsking, AccessList, connections, usePhoneAddress, WebAddress } from "./Access";
import { CastScreens } from "./Cast";
import { reach, Screens, type ScreensTab } from "./DeviceMap";
import { WayBody, Ways, type Way } from "./CompanionApps";
import { Group, Setting, Switch } from "../ui";

type Save = (patch: Parameters<typeof saveSettings>[0]) => Promise<boolean>;

export function useSettings() {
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
						<input
							id="conn-display-failover"
							type="text"
							inputMode="url"
							spellcheck={false}
							autoComplete="off"
							maxLength={160}
							placeholder="http://192.168.1.20:8770"
							value={backup}
							onInput={(e) => setBackup(e.currentTarget.value)}
						/>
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
	const [way, setWay] = useState<Way>("browser");
	useEffect(() => {
		void getNetwork().then(setNet);
	}, []);
	if (!view) return null;
	const s = view.settings;
	return (
		<>
			<Group id="connect" icon="plus" title={t("settings.connect_title")} hint={t("settings.connect_hint")}>
				<Ways value={way} onChange={setWay}>
					<button type="button" class="cast-choice" onClick={() => reach("set-screens", "cast-search")}>
						<Icon name="broadcast" size={24} />
						<span class="cast-choice-text">
							<strong>{t("settings.connect_cast")}</strong>
							<span class="wrap">{t("settings.connect_cast_hint")}</span>
						</span>
						<Icon name="chevron-down" size={16} />
					</button>
				</Ways>
				{way === "browser" ? (
					<>
						<Address view={view} net={net} />
						<AccessAsking settings={s} live={live} onSave={save} refresh={refresh} waiting={s.others === "none"} />
					</>
				) : (
					<WayBody way={way} onLinked={refresh} />
				)}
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
