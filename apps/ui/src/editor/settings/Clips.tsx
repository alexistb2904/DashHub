import { useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say, type Field, type PluginInfo } from "../../core/store";
import { linked, useAutosave } from "../extensions/ExtensionDetail";
import { LOCAL_BASE } from "../extensions/ExtensionMenu";
import { Fields, toOptions, visibleFields, withSets } from "../fields/Fields";
import { clipsHere } from "../model";
import { Group, Select, Setting, Switch } from "../ui";

const PARTS = [
	{ id: "record", icon: "film", keys: ["engine", "when", "shortcut", "seconds", "screens"] },
	{ id: "auto", icon: "sparkle", keys: ["auto", "reactions", "before", "after", "sensitivity", "vision_capture", "speech", "banks"] },
	{ id: "media", icon: "sliders", keys: ["microphone", "sources", "profile", "resolution", "fps", "bitrate", "quality", "format"] },
	{ id: "saved", icon: "folder", keys: ["folder", "banner", "desktop"] },
] as const;
const WIDE = ["variant", "screens", "levels", "keys", "banks"];

export const clipsField = (key: string) => `clips-${key}`;

export function ClipsSettings({ at }: { at?: string | null }) {
	const p = clipsHere();
	return p ? <Clips p={p} at={at} /> : null;
}

function Clips({ p, at }: { p: PluginInfo; at?: string | null }) {
	const [part, setPart] = useState<string>(() => PARTS.find((x) => x.keys.some((key) => clipsField(key) === at))?.id ?? "record");
	const { draft, change: save, saved, error } = useAutosave(p);
	const all = p.settings ?? [];
	const change = (patch: Record<string, any>) => save(withSets(all, patch));
	const shown = visibleFields(all, draft);
	const valueOf = (key: string) => draft[key] ?? all.find((f) => f.key === key)?.default;
	const rows = (...keys: string[]) =>
		keys.map((key) => {
			const f = shown.find((x) => x.key === key);
			return f && <Row key={key} f={f} value={valueOf(key)} values={draft} change={change} />;
		});
	const toggle = (enabled: boolean) => api("PUT", `${LOCAL_BASE}/${p.id}`, { enabled }).catch((e) => say(e.message));
	return (
		<>
			<Group>
				<Setting id="clips" label={t("editor.turn_on_name", { name: p.name })} hint={t("settings.experimental_hint")}>
					<Switch checked={p.enabled} label={t("editor.turn_on_name", { name: p.name })} onChange={toggle} />
				</Setting>
				{p.enabled && p.status && (
					<p class={`plugin-status st-${p.status_level ?? "ok"}`} role="status">
						<span class="st-dot" aria-hidden="true" />
						<span>{linked(p.status)}</span>
					</p>
				)}
			</Group>
			{p.enabled && (
				<>
					<div class="segmented clips-parts" role="tablist" aria-label={p.name}>
						{PARTS.map((x) => (
							<button
								type="button"
								key={x.id}
								role="tab"
								id={`clips-tab-${x.id}`}
								aria-selected={part === x.id}
								aria-controls="clips-part"
								class={part === x.id ? "on" : ""}
								onClick={() => setPart(x.id)}>
								<Icon name={x.icon} size={16} />
								{t(`settings.clips_${x.id}`)}
							</button>
						))}
					</div>
					<div id="clips-part" class="clips-part" role="tabpanel" aria-labelledby={`clips-tab-${part}`} key={part}>
						{part === "record" ? (
							<Group>{rows("engine", "when", "shortcut", "seconds", "screens")}</Group>
						) : part === "auto" ? (
							<>
								<Group>{rows("auto", "reactions", "before", "after", "sensitivity", "vision_capture")}</Group>
								{valueOf("auto") && valueOf("reactions").includes("words") && <Group>{rows("speech", "banks")}</Group>}
							</>
						) : part === "media" ? (
							<>
								<Group>{rows("microphone", "sources")}</Group>
								<Group>
									{rows("profile")}
									<details class="set-more advanced">
										<summary>
											{t("editor.advanced_options")}
											<Icon name="chevron-down" size={14} />
										</summary>
										{rows("resolution", "fps", "bitrate", "quality", "format")}
									</details>
								</Group>
							</>
						) : (
							<Group>{rows("folder", "banner", "desktop")}</Group>
						)}
					</div>
					{error ? (
						<p class="hint warn" role="alert">
							{error}
						</p>
					) : (
						<p class="hint ext-saved" role="status">
							{saved && (
								<>
									<Icon name="check" size={14} />
									{t("editor.saved")}
								</>
							)}
						</p>
					)}
				</>
			)}
		</>
	);
}

function Row({ f, value, values, change }: { f: Field; value: any; values: Record<string, any>; change: (patch: Record<string, any>) => void }) {
	const set = (v: unknown) => change({ [f.key]: v });
	return (
		<Setting id={clipsField(f.key)} label={f.label} hint={f.help && linked(f.help)} stack={WIDE.includes(f.kind)}>
			{f.kind === "bool" ? (
				<Switch checked={Boolean(value)} label={f.label} onChange={set} />
			) : f.kind === "select" ? (
				<Select label={f.label} value={String(value ?? "")} options={toOptions(f.choices)} custom={f.custom} onChange={set} />
			) : (
				<Fields fields={[{ ...f, help: undefined, section: undefined, advanced: false, when: undefined }]} values={values} onChange={change} />
			)}
		</Setting>
	);
}
