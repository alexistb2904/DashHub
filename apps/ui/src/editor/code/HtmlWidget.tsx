import { useEffect, useMemo, useState } from "preact/hooks";
import { lang, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { actionMeta, api, say, type Action, type Field } from "../../core/store";
import { readManifest, settingValues, sharedPaths, type HtmlSetting } from "../../widgets/htmlManifest";
import { editorPlugins } from "../catalog";
import { Fields } from "../fields/Fields";
import { useVariables } from "../fields/variables";
import { ActionList, summarize } from "../logic/Logic";
import { readable } from "./WidgetCode";
import { Select } from "../ui";

type Values = Record<string, any>;
type Props = { field: Field; values: Values; onChange: (patch: Values) => void };

// The settings a code declares are its own words: their labels are shown as written, never looked up as translation keys.
// Their keys get a prefix here so that none of them reads as a field the editor treats in its own way.
const fieldOf = (s: HtmlSetting): Field => {
	const base = { key: `@${s.key}`, label: s.label };
	if (s.type === "number")
		return s.min !== undefined && s.max !== undefined ? ({ ...base, kind: "range", min: s.min, max: s.max, step: s.step ?? 1 } as Field) : { ...base, kind: "number" };
	if (s.type === "select") return { ...base, kind: "select", choices: s.options };
	return { ...base, kind: { bool: "bool", color: "inkcolor", path: "path", text: "text" }[s.type] };
};

const SOUND = { key: "soundWhere", kind: "remote", url: "/api/admin/speakers?page=1", default: "" };

export function HtmlSettings({ field, values, onChange }: Props) {
	const { settings } = useMemo(() => readManifest(values.html ?? ""), [values.html, lang.value]);
	const sound = (values.html ?? "").includes("dashhub.play(") && <Fields fields={[{ ...SOUND, label: t("hub.sound_plays_on") }]} values={values} onChange={onChange} />;
	if (!settings.length) return sound || null;
	const now = settingValues(settings, values.settings);
	const saved = values.settings && typeof values.settings === "object" ? values.settings : {};
	return (
		<div class="field html-settings">
			<span class="label">{field.label}</span>
			<Fields
				fields={settings.map(fieldOf)}
				values={Object.fromEntries(settings.map((s) => [`@${s.key}`, now[s.key]]))}
				onChange={(patch) => onChange({ settings: { ...saved, ...Object.fromEntries(Object.entries(patch).map(([k, v]) => [k.slice(1), v ?? undefined])) } })}
			/>
			{sound}
		</div>
	);
}

export function HtmlPaths({ field, values, onChange }: Props) {
	const variables = useVariables();
	const { listed, found, denied } = sharedPaths(values);
	const held: string[] = Array.isArray(values.denied) ? values.denied.filter((p: unknown) => typeof p === "string") : [];
	const save = (paths: string[], deny: string[]) => onChange({ paths, denied: deny.length ? [...new Set(deny)] : undefined });
	const drop = (p: string) =>
		save(
			listed.filter((x) => x !== p),
			found.includes(p) ? [...held, p] : held
		);
	const share = (p: string) =>
		save(
			found.includes(p) || listed.includes(p) ? listed : [...listed, p],
			held.filter((x) => x !== p)
		);
	const shown = [...listed, ...found];
	return (
		<div class="field">
			<span class="label">{field.label}</span>
			{shown.length > 0 && (
				<span class="chips html-paths">
					{shown.map((p) =>
						denied.includes(p) ? (
							<button
								type="button"
								key={p}
								class="chip html-path-off"
								aria-label={t("hub.html_share_again", { name: p })}
								title={t("hub.html_share_again", { name: p })}
								onClick={() => share(p)}>
								<s>{p}</s>
								<span class="chip-sub">{t("hub.html_not_shared")}</span> <Icon name="plus" size={12} />
							</button>
						) : (
							<button
								type="button"
								key={p}
								class="chip on"
								aria-label={t("hub.html_stop_sharing", { name: p })}
								title={t("hub.html_stop_sharing", { name: p })}
								onClick={() => drop(p)}>
								{p}
								{found.includes(p) && <span class="chip-sub">{t("hub.html_from_code")}</span>} <Icon name="x" size={12} />
							</button>
						)
					)}
				</span>
			)}
			<Select
				value=""
				adder
				custom
				search
				placeholder={t("editor.add")}
				onChange={(v) => v && share(v)}
				fold
				options={() => variables().filter((o) => !shown.includes(o.value))}
			/>
			{field.help && <span class="hint">{field.help}</span>}
		</div>
	);
}

// dashhub.press(n) runs the n-th action, so order and settings count. A note or a switch the owner changed does not.
const same = (list: Action[]) => JSON.stringify(list.map(({ note, off, review, todo, ...a }) => a));

function Asked({ a, n }: { a: Action; n: number }) {
	const name = readable(a.do);
	const from = editorPlugins.value.find((p) => p.actions.some((x) => x.id === a.do))?.name;
	const details = [from, summarize(a)].filter(Boolean).join(" · ");
	return (
		<li>
			<span class="html-asked-n" aria-hidden="true">
				{n}
			</span>
			<Icon name={actionMeta.value.get(a.do)?.icon ?? "alert"} size={16} />
			<span class="html-asked-what">
				<b>{name === a.do ? t("editor.action_unavailable_id", { id: a.do }) : name}</b>
				{details && <span>{details}</span>}
				{a.note && <q>{a.note}</q>}
				{a.review && (
					<span class="html-asked-off">
						<Icon name="shield" size={14} />
						{t("hub.html_arrives_off")}
					</span>
				)}
			</span>
		</li>
	);
}

export function HtmlActions({ field, values, onChange }: Props) {
	const code: string = values.html ?? "";
	const asked = useMemo(() => readManifest(code).actions, [code]);
	const actions: Action[] = Array.isArray(values.actions) ? values.actions : [];
	const key = JSON.stringify(asked);
	// Nothing is added without the owner's click. The server marks the actions that come in switched off, so the notice can show them.
	const [checked, setChecked] = useState<{ key: string; actions: Action[] } | null>(null);
	const use = (list: Action[]) => {
		onChange({ actions: list });
		if (list.some((a) => a.review)) say(t("editor.widget_code_review_hint"));
	};
	useEffect(() => {
		if (!asked.length) return;
		const stop = new AbortController();
		const timer = setTimeout(async () => {
			try {
				const out = await api<{ actions: Action[] }>("POST", "/api/admin/widget-code/actions", { actions: asked }, stop.signal);
				if (stop.signal.aborted) return;
				setChecked({ key, actions: out.actions });
			} catch (e) {
				if (!stop.signal.aborted) say((e as Error).message);
			}
		}, 400);
		return () => {
			clearTimeout(timer);
			stop.abort();
		};
	}, [key, values.id]);
	const ready = checked?.key === key ? checked.actions : null;
	const differs = asked.length > 0 && same(asked) !== same(actions);
	return (
		<div class="field">
			<span class="label">{field.label}</span>
			{differs && (
				<div class="hint sd-note html-asked">
					<div class="html-asked-head">
						<Icon name="info" size={16} />
						<span>{t(asked.length === 1 ? "hub.html_code_asks_one" : "hub.html_code_asks", { n: asked.length })}</span>
						<button type="button" class="btn small" disabled={!ready} aria-busy={!ready} onClick={() => ready && use(ready)}>
							{t(actions.length ? "hub.html_use_these_actions" : "hub.html_add_these_actions")}
						</button>
					</div>
					<ol class="html-asked-list">
						{(ready ?? asked).map((a, i) => (
							<Asked key={i} a={a} n={i + 1} />
						))}
					</ol>
				</div>
			)}
			{!actions.length && /dashhub\.press\s*\(/.test(code) && (
				<span class="hint warn" role="status">
					{t("hub.html_press_without_actions")}
				</span>
			)}
			{actions.some((a) => a.review) && <span class="hint warn">{t("hub.html_actions_review")}</span>}
			<ActionList actions={actions} onChange={(next) => onChange({ actions: next })} />
		</div>
	);
}
