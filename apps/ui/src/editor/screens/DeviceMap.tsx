import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { glide } from "../../core/motion";
import { getSettings, saveSettings } from "../../core/server";
import { api, say } from "../../core/store";
import { loadSetup, pilotOf, setupOverview, setupView } from "../machines";
import { CAN_LABEL, openScreen } from "./ScreenDialog";
import { Menu, Select } from "../ui";
import { usePolling } from "../usePolling";

export type Device = {
	id: string;
	kind: "cast" | "android" | "browser" | "streamdeck";
	name: string;
	ip?: string;
	can: "view" | "control";
	online: boolean | null;
	/** Stopped by the owner. Missing for a Cast device of an older DashHub, which can't start or stop one alone. */
	paused?: boolean;
	pages?: "server" | "pc";
	sources?: string[];
	showing?: string;
};
export type Grants = Record<string, boolean>;
export type OverviewPC = { id: string; name: string; os?: string; online: boolean; pages?: string; devices: Device[]; grants: Grants; shares_pages?: boolean };
export type Overview = {
	server: { name: string; devices: Device[] };
	pcs: OverviewPC[];
	denied: Record<string, string[]>;
	partners?: Record<string, string>;
	first_pc?: string | null;
	me?: string;
	grants?: Grants;
};

// Written out so the catalog checks can see every key.
const KIND_LABEL: Record<string, string> = {
	cast: "hosting.kind_cast",
	android: "hosting.kind_android",
	browser: "hosting.kind_browser",
	streamdeck: "hosting.kind_streamdeck",
};
export const KIND_ICON: Record<string, string> = { cast: "broadcast", android: "smartphone", browser: "globe", streamdeck: "keyboard" };
export const GRANT_LABEL: Record<string, string> = {
	show: "hosting.grant_show",
	edit: "hosting.grant_edit",
	control: "hosting.grant_control",
	see_devices: "hosting.grant_see_devices",
	manage_devices: "hosting.grant_manage_devices",
	manage_pcs: "hosting.grant_manage_pcs",
};
export const GRANT_HINT: Record<string, string> = {
	show: "hosting.grant_show_hint",
	edit: "hosting.grant_edit_hint",
	control: "hosting.grant_control_hint",
	see_devices: "hosting.grant_see_devices_hint",
	manage_devices: "hosting.grant_manage_devices_hint",
	manage_pcs: "hosting.grant_manage_pcs_hint",
};

export type ScreensTab = "devices" | "companions";

function Ruled({ text, by }: { text: string; by?: string }) {
	return (
		<span class="screens-ruled">
			{text}
			{by && <small class="hint">{t("access.set_by", { by })}</small>}
		</span>
	);
}

function Name({ device, onRename }: { device: Device; onRename: (name: string) => void }) {
	const shown = device.name === device.ip ? "" : device.name;
	return (
		<input
			key={device.name}
			class="screens-name"
			defaultValue={shown}
			maxLength={80}
			placeholder={device.ip ?? device.name}
			title={device.name}
			aria-label={t("hosting.device_name", { name: device.name })}
			onBlur={(e) => {
				const name = e.currentTarget.value.trim();
				if (name !== shown) onRename(name);
			}}
			onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
		/>
	);
}

type SourcesProps = { device: Device; pcs: OverviewPC[]; edit?: (sources: string[]) => void };

function Sources({ device, pcs, edit }: SourcesProps) {
	const listed = (device.sources ?? ["server"]).filter((id) => id !== "server");
	const now = device.showing ?? "server";
	const named = (id: string) => pcs.find((pc) => pc.id === id);
	const silent = listed.map(named).find((pc) => pc?.online && pc.shares_pages === false);
	const left = pcs.filter((pc) => !listed.includes(pc.id));
	const mini = (label: string, icon: string, next: string[]) => (
		<button type="button" class="chip-x" aria-label={label} title={label} onClick={() => edit?.(next)}>
			<Icon name={icon} size={14} />
		</button>
	);
	const chip = (id: string, text: string, i: number) => {
		const online = id === "server" || named(id)?.online;
		return (
			<span
				key={id}
				class={`chip static${now === id ? " now" : online ? "" : " idle"}`}
				title={now === id ? t("hosting.source_now") : online ? undefined : t("hosting.device_off")}>
				{i + 1}. {text}
				{now === id && <span class="sr">{t("hosting.source_now")}</span>}
				{edit &&
					id !== "server" &&
					i > 0 &&
					mini(
						t("hosting.source_up", { pc: text }),
						"chevron-up",
						listed.map((x, j) => (j === i - 1 ? id : j === i ? listed[i - 1] : x))
					)}
				{edit &&
					id !== "server" &&
					mini(
						t("hosting.source_remove", { pc: text }),
						"x",
						listed.filter((x) => x !== id)
					)}
			</span>
		);
	};
	return (
		<>
			{listed.length === 0 ? (
				<Ruled text={t("hub.short_server")} />
			) : (
				<span class="chips" role="group" aria-label={t("hosting.pages_of", { name: device.name })}>
					{listed.map((id, i) => chip(id, named(id)?.name ?? "PC", i))}
					{chip("server", t("hub.short_server"), listed.length)}
				</span>
			)}
			{edit && left.length > 0 && (
				<Select
					adder
					value=""
					label={t("hosting.source_add_to", { name: device.name })}
					placeholder={t("hosting.source_add")}
					options={left.map((pc) => ({ value: pc.id, label: pc.name, icon: "computer", hint: pc.online ? undefined : t("hosting.device_off") }))}
					onChange={(pc) => edit([...listed, pc])}
				/>
			)}
			{listed.length > 0 && <small class="hint">{t("hosting.sources_hint")}</small>}
			{silent && <small class="hint warn">{t("hosting.source_unshared", { pc: silent.name })}</small>}
		</>
	);
}

export function reach(section: string, input?: string) {
	document.getElementById(section)?.scrollIntoView({ block: "start", behavior: glide() });
	if (input) document.getElementById(input)?.focus({ preventScroll: true });
}

export function Screens({ go, adder }: { go: (tab: ScreensTab) => void; adder?: boolean }) {
	usePolling(loadSetup, 4000);
	const view = setupView.value;
	const ov = setupOverview.value;
	if (!view || !ov) return <p class="hint">{t("editor.loading")}</p>;
	const server = view.mode === "server";
	const link = view.mode === "local" ? view.link : null;
	const linked = server || !!link?.linked;
	const grants = link?.grants ?? {};
	const me = ov.me ?? null;
	const pcs = ov.pcs.filter((pc) => pc.id);
	const pcName = (id: string) => ov.pcs.find((pc) => pc.id === id)?.name ?? "PC";
	const rows = [
		...ov.pcs.filter((pc) => pc.id === me).flatMap((pc) => pc.devices.map((d) => ({ d, owner: pc.id as string | null }))),
		...ov.server.devices.map((d) => ({ d, owner: null as string | null })),
		...ov.pcs.filter((pc) => pc.id !== me).flatMap((pc) => pc.devices.map((d) => ({ d, owner: pc.id as string | null }))),
	];

	const run = async (call: () => Promise<unknown>) => {
		try {
			await call();
		} catch (e) {
			say((e as Error).message);
		}
		loadSetup();
	};
	const setCan = (d: Device, owner: string | null, can: "view" | "control") =>
		run(async () => {
			if (owner === null) {
				await (server ? api("PUT", "/api/admin/hosting/devices/can", { device: d.id, can }) : api("POST", "/api/admin/link/manage", { op: "can", device: d.id, can }));
			} else if (d.kind === "android") {
				await api("PATCH", `/api/admin/companion/${encodeURIComponent(d.id.slice(2))}`, { screen: { can } });
			} else {
				const { settings } = await getSettings();
				await saveSettings({ clients: settings.clients.map((c) => (`b:${c.ip}` === d.id ? { ...c, can } : c)) });
			}
		});
	const setSources = (d: Device, sources: string[]) =>
		run(() => (server ? api("PUT", "/api/admin/hosting/sources", { device: d.id, sources }) : api("POST", "/api/admin/link/manage", { op: "sources", device: d.id, sources })));
	const setRule = (key: string, pc: string, allow: boolean) =>
		run(() => (server ? api("PUT", "/api/admin/hosting/rules", { device: key, pc, allow }) : api("POST", "/api/admin/link/manage", { op: "rule", device: key, pc, allow })));
	// The answer waits for the device, a table that shows the choice doesn't.
	const cast = (on: boolean, d?: Device, owner?: string | null) => {
		const action = on ? "recast" : "uncast";
		const sent =
			!d || server || owner === me
				? api("POST", "/api/admin/cast", { ...(d ? { ip: d.ip } : {}), action })
				: api("POST", "/api/admin/link/manage", { op: "cast", device: d.id, on });
		void sent.catch((e: Error) => say(e.message)).then(loadSetup);
		setTimeout(loadSetup, 300);
	};
	const casts = rows.filter(({ d, owner }) => d.kind === "cast" && (server ? owner === null : owner === me)).map(({ d }) => d);
	const open = (d: Device) => {
		openScreen.value = d.id;
		go(d.kind === "android" ? "companions" : "devices");
	};
	const gear = (d: Device) =>
		t(server ? "hosting.open_in_tab" : "settings.manage_name", { name: d.name, tab: t(d.kind === "android" ? "android.apps_title" : "settings.devices") });
	const add = (section: string, input?: string) => {
		go("devices");
		setTimeout(() => reach(section, input), 80);
	};

	return (
		<div class="screens">
			{rows.length > 0 && (
				<div class="screens-scroll">
					<table class={`screens-table${linked ? "" : " compact"}`}>
						<thead>
							<tr>
								<th scope="col">{t("access.col_screen")}</th>
								{linked && <th scope="col">{t("access.col_paired")}</th>}
								{linked && <th scope="col">{t("access.col_pages")}</th>}
								{linked && <th scope="col">{t("access.machine_of_screen")}</th>}
								<th scope="col">{t("access.col_can")}</th>
								{linked && pcs.length > 0 && <th scope="col">{t("access.col_commands")}</th>}
								<th scope="col">
									<span class="sr">{t("settings.devices")}</span>
								</th>
							</tr>
						</thead>
						<tbody>
							{rows.map(({ d, owner }) => {
								const key = owner ? `${owner}/${d.id}` : d.id;
								const local = server ? owner === null : owner === me;
								const ownerName = owner === null ? ov.server.name : pcName(owner);
								const can = d.kind === "cast" || d.kind === "streamdeck" ? "control" : d.can;
								const openable = local && d.kind !== "streamdeck";
								const denied = ov.denied[key] ?? [];
								const rightful = d.kind === "browser" || d.kind === "android";
								const mayCan = rightful && (local || (owner === null && !!grants.manage_devices));
								const mayRule = server ? owner === null : owner === me || (owner === null && !!grants.manage_devices);
								const pilot = pilotOf(ov, d.id);
								const mayCast = d.kind === "cast" && d.paused !== undefined && (local || (owner === null && !!grants.manage_devices));
								const casting = d.paused ? t("access.cast_start_on", { name: d.name }) : t("access.cast_stop_on", { name: d.name });
								const state = d.paused
									? t("setup.cast_phase_idle")
									: d.online === true
										? t("hosting.device_on")
										: d.online === false
											? t("hosting.device_off")
											: null;
								return (
									<tr
										key={key}
										class={openable ? "screens-open" : undefined}
										onClick={(e) => openable && !(e.target as HTMLElement).closest("button, input, .select, .chips") && open(d)}>
										<th scope="row">
											<span class="screens-device">
												<Icon name={KIND_ICON[d.kind] ?? "globe"} size={18} />
												<span class="screens-device-text">
													{openable ? (
														<Name device={d} onRename={(name) => void run(() => api("PUT", "/api/admin/devices/name", { device: d.id, name }))} />
													) : (
														<b>{d.name}</b>
													)}
													<small class="hint">
														{t(KIND_LABEL[d.kind] ?? "hosting.kind_browser")}
														{d.ip && d.ip !== d.name && ` · ${d.ip}`}
														{state && ` · ${state}`}
													</small>
												</span>
											</span>
										</th>
										{linked && (
											<td data-label={t("access.col_paired")}>
												<Ruled text={ownerName} />
												<small class="hint">{owner === null ? t("hosting.stays_on") : t("hosting.off_with", { pc: ownerName })}</small>
											</td>
										)}
										{linked && (
											<td data-label={t("access.col_pages")}>
												{owner === null && d.sources ? (
													<Sources device={d} pcs={pcs} edit={server || grants.manage_devices ? (sources) => void setSources(d, sources) : undefined} />
												) : owner === null ? (
													<Ruled text={t("hub.short_server")} />
												) : local && link && grants.show ? (
													<Select
														label={t("hosting.pages_of", { name: d.name })}
														value={d.pages ?? link.pages}
														options={[
															{ value: "server", label: t("hub.short_server"), icon: "cloud" },
															{ value: "pc", label: t("hosting.edit_this_pc"), icon: "computer" },
														]}
														onChange={(p) => void run(() => api("PUT", "/api/admin/link/pages", { device: d.id, pages: p === link.pages ? null : p }))}
													/>
												) : (
													<Ruled
														text={d.pages === "server" ? t("hub.short_server") : local ? t("hosting.edit_this_pc") : ownerName}
														by={local ? undefined : ownerName}
													/>
												)}
											</td>
										)}
										{linked && (
											<td data-label={t("access.machine_of_screen")}>
												{owner !== null ? (
													<Ruled text={ownerName} />
												) : server || grants.manage_devices ? (
													<Select
														label={t("hosting.pilot_of", { name: d.name })}
														value={pilot}
														options={[
															{ value: "server", label: t("hub.short_server"), icon: "cloud" },
															...pcs.map((pc) => ({ value: pc.id, label: pc.name, icon: "computer" })),
														]}
														onChange={(pc) =>
															void run(() =>
																server
																	? api("PUT", "/api/admin/hosting/partner", { device: d.id, pc })
																	: api("POST", "/api/admin/link/manage", { op: "partner", device: d.id, pc })
															)
														}
													/>
												) : (
													<Ruled text={pilot === "server" ? t("hub.short_server") : pcName(pilot)} by={ov.server.name} />
												)}
												{owner === null && pilot !== "server" && can === "view" && (
													<small class="hint warn">{t("hosting.machine_view_only", { pc: pcName(pilot) })}</small>
												)}
											</td>
										)}
										<td data-label={t("access.col_can")}>
											{mayCan ? (
												<Select
													label={t("hosting.device_can", { name: d.name })}
													value={can}
													options={(["view", "control"] as const).map((c) => ({ value: c, label: t(CAN_LABEL[c]) }))}
													onChange={(c) => c !== can && void setCan(d, owner, c as "view" | "control")}
												/>
											) : (
												<Ruled text={t(CAN_LABEL[can])} by={rightful ? ownerName : undefined} />
											)}
										</td>
										{linked && pcs.length > 0 && (
											<td data-label={t("access.col_commands")}>
												{can === "control" && (
													<span class="chips" role="group" aria-label={t("hosting.device_controls_label", { name: d.name })}>
														{pcs.map((pc) => {
															const allowed = !denied.includes(pc.id);
															return mayRule ? (
																<button
																	key={pc.id}
																	type="button"
																	aria-pressed={allowed}
																	class={`chip${allowed ? " on" : ""}`}
																	title={allowed ? t("hosting.device_may", { pc: pc.name }) : t("hosting.device_may_not", { pc: pc.name })}
																	onClick={() => void setRule(key, pc.id, !allowed)}>
																	{allowed && <Icon name="check" size={14} />}
																	{pc.name}
																</button>
															) : (
																<span key={pc.id} class={`chip static${allowed ? "" : " off"}`}>
																	<Icon name={allowed ? "check" : "x"} size={14} />
																	{pc.name}
																</span>
															);
														})}
													</span>
												)}
												{can === "control" && !mayRule && <small class="hint">{t("access.set_by", { by: ownerName })}</small>}
											</td>
										)}
										<td class="screens-gear">
											{mayCast && (
												<button
													type="button"
													class={linked ? "mini" : "btn"}
													aria-label={casting}
													title={casting}
													onClick={() => cast(!!d.paused, d, owner)}>
													<Icon name={d.paused ? "play" : "stop"} size={16} />
													{!linked && (d.paused ? t("access.cast_start") : t("access.cast_stop"))}
												</button>
											)}
											{openable && (
												<button type="button" class={linked ? "mini" : "btn"} aria-label={gear(d)} title={gear(d)} onClick={() => open(d)}>
													<Icon name="settings" size={16} />
													{!linked && t("editor.settings")}
												</button>
											)}
										</td>
									</tr>
								);
							})}
						</tbody>
					</table>
				</div>
			)}
			{casts.length > 1 && (
				<div class="row">
					<button type="button" class="btn" disabled={casts.every((d) => !d.paused)} onClick={() => cast(true)}>
						<Icon name="play" size={16} />
						{t("access.cast_start_all")}
					</button>
					<button type="button" class="btn" disabled={casts.every((d) => d.paused)} onClick={() => cast(false)}>
						<Icon name="stop" size={16} />
						{t("access.cast_stop_all")}
					</button>
				</div>
			)}
			{!rows.length && <p class="hint">{t("access.no_screen")}</p>}
			{adder && (
				<div class="row">
					<Menu
						label={t("access.add_screen")}
						icon="plus"
						text={t("access.add_screen")}
						class="primary"
						items={[
							{ icon: "broadcast", label: t("access.add_cast"), run: () => add("set-screens", "cast-search") },
							{ icon: "globe", label: t("access.add_browser"), run: () => add("set-connect") },
							{
								icon: "smartphone",
								label: t("access.add_android"),
								run: () => {
									openScreen.value = "pair";
									go("companions");
								},
							},
						]}
					/>
				</div>
			)}
		</div>
	);
}
