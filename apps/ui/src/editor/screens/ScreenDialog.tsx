import { signal } from "@preact/signals";
import type { ComponentChildren } from "preact";
import { useEffect, useId, useState } from "preact/hooks";
import { shownLook } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import type { Can } from "../../core/server";
import { api, deck, editingServer, hosting, linkInfo, say, type DeckSummary, type Rail, type Saver } from "../../core/store";
import { navOf } from "../../core/profiles";
import { BARS, SIDES, type Bar, type Side } from "../../core/theme";
import { SAVERS } from "../../hub/idle";
import { loadSetup, pilotOf, setupOverview } from "../machines";
import { Group, Modal, RadioBar, Select, Setting, Switch } from "../ui";

export type ScreenPrefs = Rail & { name?: string; show?: string; can?: Can; commands?: boolean; patient?: boolean; saver?: Saver | ""; display_failover?: string };
/** A companion merges what it receives: an empty value takes its own setting away. */
export const companionScreen = (s: ScreenPrefs) => ({ ...s, bar: s.bar ?? "" });
export type ScreenKind = "cast" | "browser" | "companion";

export const CAN_LABEL: Record<Can, string> = { view: "access.shows_only", control: "access.shows_and_controls" };
const SIZES = [48, 60, 76, 96];

/** The screen whose settings window the Screens table asked for ("c:<ip>", "b:<ip>", "a:<id>"), or "pair" for a new Android phone. */
export const openScreen = signal<string | null>(null);

export function RailPicker({ value, onChange }: { value: Rail; onChange: (rail: Rail) => void }) {
	return (
		<span class="row rail-picker">
			<Select
				label={t("access.rail_side")}
				value={value.side ?? deck.value?.theme.side ?? "left"}
				options={SIDES.map((v) => ({ value: v, label: t(`access.side_${v}`) }))}
				onChange={(v) => onChange({ ...value, side: v as Side })}
			/>
			<Select
				label={t("access.rail_size")}
				value={String(value.size ?? navOf({ theme: deck.value?.theme, look: shownLook.value }).size)}
				options={SIZES.map((v, i) => ({ value: String(v), label: t(`access.size_${i}`) }))}
				onChange={(v) => onChange({ ...value, size: Number(v) })}
			/>
			<Select
				label={t("access.nav")}
				value={value.bar ?? ""}
				options={["", ...BARS].map((v) => ({ value: v, label: t(`access.nav_${v || "auto"}`) }))}
				onChange={(v) => onChange({ ...value, bar: (v || undefined) as Bar | undefined })}
			/>
		</span>
	);
}

type Show = "pc" | "profile" | "pages";
type Source = "server" | "pc";
const SHOWS: [Show, string][] = [
	["pc", "setup.auto_profile"],
	["profile", "setup.a_profile"],
	["pages", "setup.some_pages"],
];
const showOf = (show = ""): Show => (show.startsWith("profile:") ? "profile" : show.startsWith("pages:") ? "pages" : "pc");
const idsOf = (show: string) => show.slice(show.indexOf(":") + 1).split(",");

function sourceOf(device?: string): Source | null {
	const link = linkInfo.value;
	if (!link?.shown) return null;
	return (device && link.screens?.[device]) || link.pages;
}

function choicesFor(source: Source | null): DeckSummary {
	const live = deck.value;
	const here = editingServer ? "server" : "pc";
	const summary = source && source !== here ? linkInfo.value?.decks?.[source] : null;
	if (summary) return summary;
	return { pages: (live?.pages ?? []).filter((p) => !p.target), profiles: live?.profiles ?? [] };
}

export function showSummary(show = "", device?: string) {
	const d = choicesFor(sourceOf(device));
	if (showOf(show) === "profile") {
		const profile = d.profiles.find((p) => p.id === idsOf(show)[0]);
		if (profile) return t("setup.shows_profile", { name: profile.name });
	}
	if (showOf(show) === "pages") {
		const pages = d.pages.filter((p) => idsOf(show).includes(p.id));
		if (pages.length === 1) return t("setup.shows_page", { name: pages[0].name });
		if (pages.length) return t("setup.shows_n_pages", { n: pages.length });
	}
	return t("setup.auto_profile");
}

export const screenSummary = (screen: ScreenPrefs, kind: ScreenKind, device?: string) => {
	const source = sourceOf(device);
	return [
		t(CAN_LABEL[kind === "cast" ? "control" : (screen.can ?? "view")]),
		source && t(source === "server" ? "hosting.shows_server" : "hosting.shows_this_pc"),
		showSummary(screen.show, device),
	]
		.filter(Boolean)
		.join(" · ");
};

function autoHint(source: Source | null) {
	if (hosting.value === "server") return t("setup.auto_profile_hint_server");
	return t(source === "server" ? "setup.auto_profile_hint_server_pages" : "setup.follows_the_pc_hint");
}

type Props = {
	kind: ScreenKind;
	device?: string;
	title: string;
	value: ScreenPrefs;
	defaultBackup?: string;
	suggest?: string;
	status?: ComponentChildren;
	children?: ComponentChildren;
	dirty?: boolean;
	busy?: boolean;
	note?: ComponentChildren;
	removeLabel?: string;
	onSave: (patch: ScreenPrefs) => void;
	onRemove?: () => void;
	onClose: () => void;
};

export function ScreenDialog({ kind, device, title, value, defaultBackup, suggest, status, children, dirty, busy, note, removeLabel, onSave, onRemove, onClose }: Props) {
	const source = sourceOf(device);
	const { profiles, pages } = choicesFor(source);
	const [name, setName] = useState(value.name ?? "");
	const [backup, setBackup] = useState(value.display_failover ?? "");
	const backupId = useId();
	const [show, setShow] = useState<Show>(showOf(value.show));
	const [chosenProfile, setProfile] = useState(show === "profile" ? idsOf(value.show!)[0] : "");
	const profile = profiles.some((p) => p.id === chosenProfile) ? chosenProfile : (profiles[0]?.id ?? "");
	const [picked, setPicked] = useState<string[]>(show === "pages" ? idsOf(value.show!) : []);
	const [can, setCan] = useState<Can>(value.can ?? "view");
	const [commands, setCommands] = useState(value.commands !== false);
	const [patient, setPatient] = useState(!!value.patient);
	const [rail, setRail] = useState<Rail>({ side: value.side, size: value.size, bar: value.bar, hide_profiles: value.hide_profiles });
	const [saver, setSaver] = useState(value.saver ?? "");
	const [removing, setRemoving] = useState(false);
	const [customised] = useState(() => !!(value.side || value.size || value.bar || value.saver || value.patient || value.display_failover || value.commands === false));
	// A screen of the server controls a computer of its own choosing, once a PC is linked. A PC's screens control that PC.
	const ov = hosting.value === "server" ? setupOverview.value : null;
	const pcs = device && ov?.server.devices.some((d) => d.id === device) ? ov.pcs : [];
	const pilotWas = pcs.length ? pilotOf(ov!, device!) : "";
	const [pilotChoice, setPilot] = useState<string | null>(null);
	const pilot = pilotChoice ?? pilotWas;
	useEffect(() => {
		if (hosting.peek() === "server" && !setupOverview.peek()) loadSetup();
	}, []);
	const chosen = pages.filter((p) => picked.includes(p.id));
	const shown =
		show === "profile" && profiles.some((p) => p.id === profile) ? `profile:${profile}` : show === "pages" && chosen.length ? `pages:${chosen.map((p) => p.id).join(",")}` : "";
	const ready = show === "pc" || shown !== "";
	const pagesIn = (p: DeckSummary["profiles"][number]) => (p.pages.length ? pages.filter((x) => p.pages.includes(x.id)) : pages);
	const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
	const tidy = (s: ScreenPrefs): ScreenPrefs => ({
		show: s.show ?? "",
		commands: s.commands !== false,
		side: s.side,
		size: s.size,
		bar: s.bar,
		hide_profiles: !!s.hide_profiles,
		saver: s.saver ?? "",
		name: s.name?.trim() ?? "",
		display_failover: s.display_failover?.trim() ?? "",
		...(kind !== "cast" && { can: s.can ?? "view" }),
		...(kind === "cast" && { patient: !!s.patient }),
	});
	const next = tidy({ name, show: shown, can, commands, patient, saver, display_failover: backup, ...rail });
	const changed = JSON.stringify(next) !== JSON.stringify(tidy(value)) || pilot !== pilotWas;
	const save = async () => {
		if (pilot !== pilotWas) {
			try {
				await api("PUT", "/api/admin/hosting/partner", { device, pc: pilot });
			} catch (e) {
				return say((e as Error).message);
			}
			loadSetup();
		}
		onSave(next);
	};

	return (
		<Modal
			title={title}
			class="screen-modal"
			onClose={onClose}
			footer={
				<>
					{removing ? (
						<>
							<span class="hint warn screen-remove-ask" role="alert">
								{t("settings.screen_remove_confirm")}
							</span>
							<button type="button" class="btn" disabled={busy} onClick={() => setRemoving(false)}>
								{t("setup.cancel")}
							</button>
							<button type="button" class="btn danger" disabled={busy} onClick={onRemove}>
								{removeLabel}
							</button>
						</>
					) : (
						<>
							{onRemove && (
								<button type="button" class="btn ghost danger cast-remove" disabled={busy} onClick={() => setRemoving(true)}>
									<Icon name="x" size={16} />
									{removeLabel}
								</button>
							)}
							{note}
							<button type="button" class="btn" onClick={onClose}>
								{t("setup.cancel")}
							</button>
							<button type="button" class="btn primary" disabled={busy || !ready || !(changed || dirty)} onClick={() => void save()}>
								{t("editor.save")}
							</button>
						</>
					)}
				</>
			}>
			{status}
			<Group icon="edit" title={t("settings.screen_name")}>
				<div class="row screen-name">
					<input
						value={name}
						maxLength={80}
						aria-label={t("settings.screen_name")}
						placeholder={suggest || t("settings.screen_name_placeholder")}
						onInput={(e) => setName(e.currentTarget.value)}
					/>
					{suggest && !name.trim() && (
						<button type="button" class="btn ghost" onClick={() => setName(suggest)}>
							{t("access.use_name", { name: suggest })}
						</button>
					)}
				</div>
			</Group>
			<Group icon="layers" title={t("setup.what_this_screen_shows")}>
				<RadioBar label={t("setup.what_this_screen_shows")} value={show} options={SHOWS.map(([value, label]) => ({ value, label: t(label) }))} onChange={setShow} />
				{show === "pc" && <p class="hint">{autoHint(source)}</p>}
				{show === "pc" && profiles.length > 0 && (
					<Setting label={t("access.profile_button")} hint={t("access.profile_button_hint")}>
						<Switch checked={!rail.hide_profiles} label={t("access.profile_button")} onChange={(on) => setRail({ ...rail, hide_profiles: !on })} />
					</Setting>
				)}
				{show === "profile" &&
					(profiles.length ? (
						<>
							<div class="cast-choices" role="radiogroup" aria-label={t("setup.a_profile")}>
								{profiles.map((p) => (
									<button
										type="button"
										key={p.id}
										role="radio"
										aria-checked={profile === p.id}
										class={`cast-choice${profile === p.id ? " on" : ""}`}
										onClick={() => setProfile(p.id)}>
										<Icon name={p.icon} size={18} />
										<span class="cast-choice-text">
											<strong>{p.name}</strong>
											<span>
												{t("setup.pages_list", {
													pages: pagesIn(p)
														.map((x) => x.name)
														.join(", "),
												})}
											</span>
										</span>
										{profile === p.id && <Icon name="check" size={16} />}
									</button>
								))}
							</div>
							<p class="hint">{t("setup.profile_pages_hint")}</p>
						</>
					) : (
						<p class="hint">{t("setup.no_profile_yet")}</p>
					))}
				{show === "pages" && (
					<>
						<span class="chips" role="group" aria-label={t("setup.some_pages")}>
							{pages.map((p) => (
								<button
									type="button"
									key={p.id}
									class={`chip${picked.includes(p.id) ? " on" : ""}`}
									aria-pressed={picked.includes(p.id)}
									onClick={() => toggle(p.id)}>
									{p.name}
								</button>
							))}
						</span>
						<p class={`hint${chosen.length ? "" : " warn"}`}>
							{chosen.length ? t("setup.this_screen_shows_n_pages", { n: chosen.length }) : t("setup.pick_at_least_one_page")}
						</p>
					</>
				)}
			</Group>
			<Group icon="mouse" title={t("settings.screen_can")}>
				{kind === "cast" ? (
					<p class="hint">{t("settings.cast_always_controls")}</p>
				) : (
					<div class="cast-choices" role="radiogroup" aria-label={t("settings.screen_can")}>
						{(["view", "control"] as const).map((id) => (
							<button
								type="button"
								key={id}
								role="radio"
								aria-checked={can === id}
								aria-label={t(CAN_LABEL[id])}
								aria-describedby={`${backupId}-${id}`}
								class={`cast-choice${can === id ? " on" : ""}`}
								onClick={() => setCan(id)}>
								<Icon name={id === "control" ? "mouse" : "eye"} size={20} />
								<span class="cast-choice-text">
									<strong>{t(CAN_LABEL[id])}</strong>
									<span class="wrap" id={`${backupId}-${id}`}>
										{t(`access.${id}_means${id === "control" && hosting.value === "server" ? "_server" : ""}`)}
									</span>
								</span>
								{can === id && <Icon name="check" size={16} />}
							</button>
						))}
					</div>
				)}
				{pcs.length > 0 && (
					<Setting label={t("access.pilot_title")} hint={t("access.pilot_hint")}>
						<Select
							label={t("access.pilot_title")}
							value={pilot}
							onChange={setPilot}
							options={[{ value: "server", label: t("hub.short_server"), icon: "cloud" }, ...pcs.map((pc) => ({ value: pc.id, label: pc.name, icon: "computer" }))]}
						/>
					</Setting>
				)}
			</Group>
			{children}
			<Group>
				<details class="advanced set-more" open={customised}>
					<summary>
						<Icon name="chevron-down" size={14} />
						{t("settings.screen_more")}
					</summary>
					<Setting label={t("access.rail")} hint={t("access.rail_hint")}>
						<RailPicker value={rail} onChange={setRail} />
					</Setting>
					<Setting label={t("access.saver")} hint={t("access.saver_hint")}>
						<Select
							label={t("access.saver")}
							value={saver}
							options={[{ value: "", label: t("access.saver_same") }, ...SAVERS.map((v) => ({ value: v, label: t(`settings.saver_${v}`) }))]}
							onChange={(v) => setSaver(v as Saver | "")}
						/>
					</Setting>
					{kind === "cast" && (
						<Setting label={t("setup.dont_interrupt")} hint={t("setup.dont_interrupt_hint")}>
							<Switch checked={patient} label={t("setup.dont_interrupt")} onChange={setPatient} />
						</Setting>
					)}
					<Setting label={t("access.show_agent_commands")} hint={t("access.show_agent_commands_hint")}>
						<Switch checked={commands} label={t("access.show_agent_commands")} onChange={setCommands} />
					</Setting>
					<Setting for={backupId} label={t("settings.screen_display_failover")} hint={t("settings.screen_display_failover_hint")}>
						<input
							id={backupId}
							value={backup}
							maxLength={160}
							placeholder={defaultBackup || "http://192.168.1.20:8770"}
							onInput={(e) => setBackup(e.currentTarget.value)}
						/>
					</Setting>
				</details>
			</Group>
		</Modal>
	);
}
