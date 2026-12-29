import { joined } from "../../core/layout/desktop";
import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import type { Settings } from "../../core/server";
import { api, deck, deckRev, editingServer, hosting, pageIndex, say, type Deck as DeckConfig } from "../../core/store";
import { saving, selected } from "../model";
import { PinCode } from "./Pin";
import { Group, Select, Setting, Switch } from "../ui";
import { StarProject } from "../help/WhatsNew";
import { useSettings } from "../screens/Connection";

function Previous() {
	const [kept, setKept] = useState<{ pages?: number; saved?: number } | null>(null);
	const [busy, setBusy] = useState(false);
	const load = () => void api<{ pages?: number; saved?: number }>("GET", "/api/admin/deck/backup").then(setKept, () => setKept(null));
	useEffect(load, []);
	if (!kept?.pages) return null;
	const when = new Date(kept.saved! * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" });
	const bring = async () => {
		setBusy(true);
		try {
			const out = await api<{ deck: DeckConfig; rev: string }>("POST", "/api/admin/deck/backup");
			deckRev.value = out.rev;
			deck.value = joined(out.deck);
			pageIndex.value = 0;
			selected.value = null;
			saving.value = "saved";
			say(t("settings.previous_back"));
			load();
		} catch (e) {
			say((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<Setting
			id="previous"
			label={t("settings.previous_pages")}
			hint={t(kept.pages > 1 ? "settings.previous_pages_hint" : "settings.previous_page_hint", { n: kept.pages, when })}>
			<button type="button" class="btn" disabled={busy || saving.value === "saving"} onClick={() => void bring()}>
				<Icon name="history" size={16} />
				{t("settings.previous_bring")}
			</button>
		</Setting>
	);
}

function Reset() {
	const [confirm, setConfirm] = useState(false);
	const [restoring, setRestoring] = useState(false);
	async function restore() {
		setRestoring(true);
		try {
			const restored = await api<{ deck: DeckConfig; rev: string }>("POST", "/api/admin/deck/restore");
			deckRev.value = restored.rev;
			pageIndex.value = 0;
			selected.value = null;
			deck.value = joined(restored.deck);
			saving.value = "saved";
			setConfirm(false);
			say(t("editor.default_layout_restored"));
		} catch (e) {
			say((e as Error).message);
		} finally {
			setRestoring(false);
		}
	}
	return (
		<Group icon="history" title={t("settings.start_over")}>
			{hosting.value !== "server" && (
				<Setting id="setup-again" label={t("setup.run_setup_again")} hint={editingServer ? t("editor.this_pc_only_hint") : t("setup.run_setup_again_hint")}>
					{!editingServer && (
						<a class="btn" href="/setup?step=apps">
							<Icon name="star" size={16} />
							{t("setup.run_setup_again")}
						</a>
					)}
				</Setting>
			)}
			<Setting id="restore" label={t("editor.restore_default_layout")} hint={editingServer ? t("editor.this_pc_only_hint") : t("editor.restore_default_layout_hint")}>
				{editingServer ? null : confirm ? (
					<div class="row">
						<button type="button" class="btn" disabled={restoring} onClick={() => setConfirm(false)}>
							{t("access.cancel")}
						</button>
						<button type="button" class="btn danger" disabled={restoring || saving.value === "saving"} onClick={() => void restore()}>
							{restoring ? t("editor.restoring_layout") : t("editor.confirm_restore_layout")}
						</button>
					</div>
				) : (
					<button type="button" class="btn" onClick={() => setConfirm(true)}>
						<Icon name="refresh" size={16} />
						{t("settings.restore")}
					</button>
				)}
			</Setting>
			{!editingServer && <Previous />}
		</Group>
	);
}

export function General({ onTutorials }: { onTutorials: () => void }) {
	const { view, save } = useSettings();
	if (!view) return null;
	const s = view.settings;
	return (
		<>
			<Group>
				<Setting label={t("tour.title")} hint={t("settings.about_tutorials")}>
					<button type="button" class="btn" aria-label={`${t("editor.open_hub")}: ${t("tour.title")}`} onClick={onTutorials}>
						<Icon name="play" size={16} />
						{t("editor.open_hub")}
					</button>
				</Setting>
			</Group>
			<Group icon="globe" title={t("settings.language_keyboard")}>
				<Setting id="language" label={t("setup.language")}>
					<Select
						label={t("setup.language")}
						value={s.language}
						options={[
							{ value: "auto", label: t("setup.same_as_the_system_lang", { lang: view.languages[view.system_language] ?? view.system_language }) },
							...Object.entries(view.languages).map(([value, label]) => ({ value, label })),
						]}
						onChange={(language) => void save({ language })}
					/>
				</Setting>
				<Setting id="time-format" label={t("setup.time_format")}>
					<Select
						label={t("setup.time_format")}
						value={s.time_format}
						options={[
							{ value: "auto", label: t("setup.time_format_auto") },
							{ value: "24", label: t("hub.24_hour") },
							{ value: "12", label: t("hub.12_hour") },
						]}
						onChange={(time_format) => void save({ time_format: time_format as Settings["time_format"] })}
					/>
				</Setting>
				<Setting id="keyboard" label={t("setup.screen_keyboard")} hint={t("setup.screen_keyboard_hint")}>
					<Select
						label={t("setup.screen_keyboard")}
						value={s.keyboard}
						options={[
							{ value: "auto", label: t("setup.keyboard_auto") },
							{ value: "azerty", label: "AZERTY", hint: t("setup.keyboard_french") },
							{ value: "qwerty", label: "QWERTY", hint: t("setup.keyboard_english") },
							{ value: "qwertz", label: "QWERTZ", hint: t("setup.keyboard_german") },
						]}
						onChange={(keyboard) => void save({ keyboard: keyboard as Settings["keyboard"] })}
					/>
				</Setting>
			</Group>
			{view.managed && (
				<Group icon="power" title={t("settings.startup")}>
					<Setting id="autostart" label={t("setup.start_dashhub_when_you_sign_in")} hint={t("settings.autostart_hint")}>
						<Switch checked={s.autostart} label={t("setup.start_dashhub_when_you_sign_in")} onChange={(autostart) => void save({ autostart })} />
					</Setting>
				</Group>
			)}
			<PinCode />
			<Reset />
			<StarProject />
		</>
	);
}
