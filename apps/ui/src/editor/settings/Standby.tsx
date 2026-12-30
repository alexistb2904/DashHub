import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { faceFor } from "../../core/registry";
import { api, deck, loadPlugins, plugins, say, state, type Idle, type Saver } from "../../core/store";
import { LOST, OVERLAYS, SAVERS, worksAlone } from "../../hub/idle";
import { offlineTypes, SLEEP_SHOWS, SleepFace, sleepShows } from "../../hub/SleepFace";
import { SaverFace } from "../../hub/Saver";
import { PHOTO_DIM } from "../../widgets/definitions";
import { nameOf } from "../catalog";
import { QuickSettings } from "../extensions/ExtensionDetail";
import { Fields } from "../fields/Fields";
import { PhotoField } from "../fields/PhotoField";
import { TimeSelect } from "../fields/time";
import { mutate } from "../model";
import { Group, Select, Setting, Switch, Track } from "../ui";

const SLEEP_LABELS: Record<string, string> = { date: "editor.sleep_show_date", weather: "editor.sleep_show_weather", hours: "editor.sleep_show_hours" };
const SAVER_ICONS: Record<Saver, string> = { dim: "moon", clock: "clock", pet: "pet", photos: "image", page: "grid", black: "eye-off" };
const setIdle = (change: (idle: Idle) => void) => mutate((x) => change(x.idle));

/** The pet lives in its extension, so choosing it turns that on. */
async function wakePet() {
	if (plugins.value.find((p) => p.id === "pet")?.enabled) return;
	try {
		await api("PUT", "/api/admin/plugin/pet", { enabled: true });
		await loadPlugins();
	} catch (e) {
		say((e as Error).message);
	}
}

export function StandbySettings() {
	const d = deck.value!;
	const shows = sleepShows();
	const weather = state.value.weather;
	const mode = d.idle.mode ?? "dim";
	const night = d.idle.night?.mode;
	const overlays = d.idle.overlays ?? [];
	const lost = d.idle.lost ?? "clock";
	const uses = (m: Saver) => mode === m || night === m;
	const pages = d.pages.filter((p) => !p.target).map((p) => ({ value: p.id, label: p.name, icon: p.icon }));
	const lostPage = d.pages.find((p) => p.id === d.idle.lost_page) ?? d.pages.find((p) => !p.target) ?? d.pages[0];
	const hidden = lost === "page" ? (lostPage?.widgets ?? []).filter((w) => !worksAlone(w, offlineTypes.value)) : [];
	const pet = plugins.value.find((p) => p.id === "pet");
	const Pet = faceFor("pet");
	return (
		<>
			<Group icon="moon" title={t("settings.saver_group")} hint={t("settings.saver_group_hint")}>
				<Setting id="saver" label={t("settings.saver")} hint={t("settings.saver_hint")}>
					<Select
						label={t("settings.saver")}
						value={mode}
						options={SAVERS.map((v) => ({ value: v, label: t(`settings.saver_${v}`), icon: SAVER_ICONS[v] }))}
						onChange={(v) => {
							setIdle((x) => {
								if (v === "dim") delete x.mode;
								else x.mode = v as Saver;
								if (v === "pet") x.overlays ??= ["time"];
							});
							if (v === "pet") void wakePet();
						}}
					/>
				</Setting>
				<Setting id="dim" for="idle-s" label={t(mode === "dim" ? "settings.dim_after" : "settings.saver_after")} hint={t("settings.dim_after_hint")}>
					<div class="row">
						<input
							id="idle-s"
							type="number"
							min={0}
							value={d.idle.seconds}
							onInput={(e) => mutate((x) => (x.idle.seconds = Math.max(0, Number(e.currentTarget.value) || 0)))}
						/>
						<span class="api-unit">{t("editor.api_unit_s")}</span>
					</div>
				</Setting>
				{(mode === "dim" || night === "dim") && (
					<Setting id="brightness" label={t("editor.brightness_when_dimmed_n", { n: Math.round(d.idle.level * 100) })}>
						<Track
							label={t("editor.brightness_when_dimmed")}
							value={d.idle.level}
							min={0}
							max={0.8}
							step={0.05}
							onChange={(v) => mutate((x) => (x.idle.level = Math.round(v * 20) / 20))}
						/>
					</Setting>
				)}
				{uses("clock") && (
					<>
						<Setting id="saver-bg" label={t("settings.saver_background")} hint={t("settings.saver_background_hint")}>
							<Fields
								fields={[
									{ key: "bg", label: t("editor.background_color"), kind: "bgcolor" },
									{ key: "bg2", label: t("settings.saver_gradient"), kind: "bgcolor", when: "bg" },
								]}
								values={{ bg: d.idle.bg ?? "", bg2: d.idle.bg2 ?? "" }}
								onChange={(patch) => setIdle((x) => Object.entries(patch).forEach(([k, v]) => (v ? ((x as any)[k] = v) : delete (x as any)[k])))}
							/>
						</Setting>
						<Setting id="saver-photo" for="saver-photo-pick" label={t("settings.saver_photo")} hint={t("settings.saver_photo_hint")}>
							<PhotoField
								id="saver-photo-pick"
								value={d.idle.image ?? ""}
								set={(name) =>
									setIdle((x) => {
										if (name) x.image = name;
										else delete x.image;
									})
								}
							/>
						</Setting>
						{d.idle.image && (
							<Setting id="saver-photo-dim" label={t("settings.photo_dim_n", { n: Math.round((d.idle.dim ?? PHOTO_DIM) * 100) })}>
								<Track
									label={t("editor.photo_dim")}
									value={d.idle.dim ?? PHOTO_DIM}
									min={0}
									max={0.8}
									step={0.05}
									onChange={(v) => setIdle((x) => (x.dim = Math.round(v * 20) / 20))}
								/>
							</Setting>
						)}
					</>
				)}
				{uses("photos") && (
					<>
						<Setting
							id="saver-photos"
							stack
							label={t("settings.saver_photos_pick")}
							hint={t(d.idle.photos?.length ? "settings.saver_photos_hint" : "settings.saver_photos_empty")}>
							<Fields
								fields={[{ key: "photos", label: t("settings.saver_photos_pick"), kind: "images" }]}
								values={{ photos: d.idle.photos ?? [] }}
								onChange={(patch) =>
									setIdle((x) => {
										if (patch.photos?.length) x.photos = patch.photos;
										else delete x.photos;
									})
								}
							/>
						</Setting>
						<Setting id="saver-every" for="saver-every-s" label={t("settings.saver_every")}>
							<div class="row">
								<input
									id="saver-every-s"
									type="number"
									min={3}
									value={d.idle.every ?? 10}
									onInput={(e) => setIdle((x) => (x.every = Math.max(3, Number(e.currentTarget.value) || 10)))}
								/>
								<span class="api-unit">{t("editor.api_unit_s")}</span>
							</div>
						</Setting>
						<Setting id="saver-shuffle" label={t("settings.saver_shuffle")}>
							<Switch
								checked={Boolean(d.idle.shuffle)}
								label={t("settings.saver_shuffle")}
								onChange={(on) =>
									setIdle((x) => {
										if (on) x.shuffle = true;
										else delete x.shuffle;
									})
								}
							/>
						</Setting>
					</>
				)}
				{uses("page") && (
					<Setting id="saver-page" label={t("settings.saver_page_pick")} hint={t("settings.saver_page_hint")}>
						<Select
							label={t("settings.saver_page_pick")}
							value={d.idle.page ?? ""}
							placeholder={t("editor.choose_a_page")}
							options={pages}
							onChange={(v) => setIdle((x) => (x.page = v))}
						/>
					</Setting>
				)}
				{(mode !== "dim" || (night && night !== "dim")) && (
					<Setting id="saver-overlays" label={t("settings.saver_overlays")} hint={t("settings.saver_overlays_hint")}>
						<span class="chips">
							{OVERLAYS.map((key) => {
								const on = overlays.includes(key);
								return (
									<button
										type="button"
										key={key}
										class={`chip${on ? " on" : ""}`}
										aria-pressed={on}
										onClick={() => setIdle((x) => (x.overlays = OVERLAYS.filter((k) => (k === key ? !on : overlays.includes(k)))))}>
										{t(`settings.overlay_${key}`)}
									</button>
								);
							})}
						</span>
					</Setting>
				)}
				{mode !== "dim" && mode !== "page" && (
					<Setting id="saver-preview" label={t("settings.saver_preview")}>
						<div class="sleep-preview" aria-hidden="true" inert>
							<SaverFace idle={d.idle} mode={mode} preview />
						</div>
					</Setting>
				)}
				<Setting id="saver-night" label={t("settings.saver_night")} hint={t("settings.saver_night_hint")}>
					<div class="row saver-night">
						<Select
							label={t("settings.saver_night")}
							value={night ?? ""}
							options={[
								{ value: "", label: t("settings.saver_night_same") },
								...SAVERS.map((v) => ({ value: v, label: t(`settings.saver_${v}`), icon: SAVER_ICONS[v] })),
							]}
							onChange={(v) => {
								setIdle((x) => {
									if (v) x.night = { from: "23:00", to: "07:00", ...x.night, mode: v as Saver };
									else delete x.night;
								});
								if (v === "pet") void wakePet();
							}}
						/>
						{d.idle.night && (
							<>
								<label for="saver-from">{t("editor.theme_light_from")}</label>
								<TimeSelect
									id="saver-from"
									label={t("editor.theme_light_from")}
									value={d.idle.night.from}
									onChange={(from) => setIdle((x) => (x.night!.from = from))}
								/>
								<label for="saver-to">{t("editor.theme_light_to")}</label>
								<TimeSelect id="saver-to" label={t("editor.theme_light_to")} value={d.idle.night.to} onChange={(to) => setIdle((x) => (x.night!.to = to))} />
							</>
						)}
					</div>
				</Setting>
				<Setting id="saver-wake" label={t("settings.saver_wake")}>
					<Select
						label={t("settings.saver_wake")}
						value={d.idle.wake ?? ""}
						options={[
							{ value: "", label: t("settings.saver_wake_back") },
							{ value: "home", label: t("settings.saver_wake_home") },
						]}
						onChange={(v) =>
							setIdle((x) => {
								if (v === "home") x.wake = "home";
								else delete x.wake;
							})
						}
					/>
				</Setting>
				<Setting id="wake" label={t("editor.first_tap_only_wakes")} hint={t("settings.wake_hint")}>
					<Switch checked={Boolean(d.idle.wake_only)} label={t("editor.first_tap_only_wakes")} onChange={(on) => mutate((x) => (x.idle.wake_only = on))} />
				</Setting>
			</Group>
			<Group icon="power" title={t("settings.lost_group")} hint={t("settings.lost_group_hint")}>
				<Setting id="lost" label={t("settings.lost")} hint={t("settings.lost_hint")}>
					<Select
						label={t("settings.lost")}
						value={lost}
						options={LOST.map((v) => ({ value: v, label: t(`settings.saver_${v}`), icon: SAVER_ICONS[v] }))}
						onChange={(v) => {
							setIdle((x) => {
								if (v === "clock") delete x.lost;
								else x.lost = v as Idle["lost"];
							});
							if (v === "pet") void wakePet();
						}}
					/>
				</Setting>
				{lost === "page" && (
					<>
						<Setting id="lost-page" label={t("settings.saver_page_pick")} hint={t("settings.lost_page_hint")}>
							<Select label={t("settings.saver_page_pick")} value={lostPage?.id ?? ""} options={pages} onChange={(v) => setIdle((x) => (x.lost_page = v))} />
						</Setting>
						<Setting
							id="lost-all"
							label={t("settings.lost_all")}
							hint={hidden.length ? t("settings.lost_all_hidden", { names: [...new Set(hidden.map(nameOf))].join(", ") }) : t("settings.lost_all_none")}>
							<Switch
								checked={Boolean(d.idle.lost_all)}
								label={t("settings.lost_all")}
								onChange={(on) =>
									setIdle((x) => {
										if (on) x.lost_all = true;
										else delete x.lost_all;
									})
								}
							/>
						</Setting>
					</>
				)}
				{lost === "pet" && Pet && (
					<Setting id="lost-preview" label={t("settings.saver_preview")}>
						<div class="sleep-preview" aria-hidden="true" inert>
							<Pet mode="idle" weather={weather} />
						</div>
					</Setting>
				)}
			</Group>
			{pet?.enabled && (uses("pet") || lost === "pet") && (
				<Group icon="pet" title={pet.name} hint={t("settings.pet_group_hint")}>
					<QuickSettings p={pet} />
				</Group>
			)}
			{(uses("clock") || lost !== "black") && (
				<Group icon="clock" title={t("settings.clock_group")} hint={t("settings.clock_group_hint")}>
					<Setting
						id="sleep"
						label={t("settings.saver_clock_shows")}
						hint={t(weather ? "settings.saver_clock_shows_hint" : "editor.sleep_screen_needs_weather")}>
						<span class="chips">
							{SLEEP_SHOWS.map((key) => {
								const on = shows.includes(key);
								return (
									<button
										type="button"
										key={key}
										class={`chip${on ? " on" : ""}`}
										aria-pressed={on}
										onClick={() => mutate((x) => (x.idle.sleep = SLEEP_SHOWS.filter((k) => (k === key ? !on : shows.includes(k)))))}>
										{t(SLEEP_LABELS[key])}
									</button>
								);
							})}
						</span>
						{mode !== "clock" && (
							<div class="sleep-preview" aria-hidden="true" inert>
								<SleepFace shows={shows} weather={weather && { ...weather, hours: weather.hours?.slice(1, 6) }} />
							</div>
						)}
					</Setting>
				</Group>
			)}
		</>
	);
}
