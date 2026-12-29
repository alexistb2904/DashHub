import { useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { api, loadPlugins, type PluginInfo } from "../../core/store";
import { DiscordGuide } from "./DiscordGuide";
import { Fields } from "../fields/Fields";
import { Modal } from "../ui";

export function missingFields(p: PluginInfo, type: string) {
	const needs = p.widgets.find((w) => w.type === type)?.needs;
	return (p.settings ?? []).filter((f) => p.missing?.includes(f.key) && (!needs || needs.includes(f.key)));
}

export function WidgetSetup({ plugin, type, close, done }: { plugin: PluginInfo; type: string; close: () => void; done: () => void }) {
	const [values, setValues] = useState<Record<string, any>>({});
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const fields = missingFields(plugin, type);
	const note = plugin.widgets.find((w) => w.type === type)?.note;
	const form = (plugin.settings ?? []).filter((f) => fields.includes(f) || (fields.length && f.setup && (plugin.enabled || f.kind !== "link")));
	// Its page to connect an account only opens once the extension is on.
	const later = !plugin.enabled && plugin.settings?.some((f) => f.kind === "link" && f.setup);
	const ready =
		later ||
		fields.every(({ key }) => {
			const value = values[key];
			return typeof value === "string" ? !!value.trim() : Array.isArray(value) ? !!value.length : value != null;
		});
	const save = async () => {
		setBusy(true);
		setError("");
		try {
			await api("PUT", `/api/admin/plugin/${plugin.id}`, {
				...(!plugin.enabled && { enabled: true }),
				...(fields.length > 0 && { config: values }),
			});
			await loadPlugins();
			done();
			close();
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<Modal
			title={t("editor.name_settings", { name: plugin.name })}
			onClose={close}
			locked={busy}
			footer={
				<>
					<button type="button" class="btn ghost" disabled={busy} onClick={close}>
						{t("editor.market_cancel")}
					</button>
					{plugin.enabled && fields.length > 0 && (
						<button type="button" class="btn" disabled={busy} onClick={() => doneAndClose()}>
							{t("editor.widget_configure_later")}
						</button>
					)}
					<button type="button" class="btn primary" disabled={!ready || busy} onClick={() => void save()}>
						{t(plugin.enabled ? "editor.save" : "editor.turn_on")}
					</button>
				</>
			}>
			{!plugin.enabled && <p>{t("editor.widget_turn_on_hint", { name: plugin.name })}</p>}
			{note && <p class="hint">{note}</p>}
			{plugin.id === "discord" && fields.length > 0 ? (
				<DiscordGuide />
			) : (
				fields.length > 0 && !form.some((f) => f.help && f.help === plugin.setup_help) && <p class="hint">{plugin.setup_help || t("editor.widget_setup_required")}</p>
			)}
			{!!form.length && (
				<Fields
					fields={form.map((f) => ({ ...f, advanced: false, required: !later && fields.includes(f), saved: plugin.secrets_set?.includes(f.key) }))}
					values={{ ...plugin.config, ...values }}
					onChange={(patch) => setValues((v) => ({ ...v, ...patch }))}
				/>
			)}
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
		</Modal>
	);
	function doneAndClose() {
		done();
		close();
	}
}
