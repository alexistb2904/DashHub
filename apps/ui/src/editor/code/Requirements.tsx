import { signal } from "@preact/signals";
import { useId, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { aimOf, hostPlatform, plugins, readings, say, scoped, type Field, type Widget } from "../../core/store";
import { EXTENSION, listedNeeds, neededBy, readManifest, systemNames, systemsOf, SYSTEMS, usedBy, wrongSystem, type System } from "../../widgets/htmlManifest";
import { slugFrom } from "../extensions/Market";
import { dialog, storeSlug } from "../model";
import { Select, Switch } from "../ui";
import { missingFields, WidgetSetup } from "../extensions/WidgetSetup";

const known = (id: string) => plugins.value.find((p) => p.id === id);

const stock = signal<{ slug: string; title: string }[] | null>(null);
function loadStock() {
	if (stock.peek()) return;
	stock.value = [];
	fetch("/api/admin/market")
		.then((r) => (r.ok ? r.json() : Promise.reject()))
		.then((b) => (stock.value = b.offline ? null : b.extensions))
		.catch(() => (stock.value = null));
}
const nameOf = (id: string) => known(id)?.name ?? stock.value?.find((e) => e.slug === id)?.title ?? id;

function lacks(id: string) {
	const p = known(id);
	if (!p) return "install";
	if (!p.enabled) return p.load_error ? "broken" : "off";
	return missingFields(p, "").length ? "setup" : null;
}

const FIX = { install: "editor.market_install", broken: "editor.extensions", off: "editor.turn_on", setup: "logic.var_configured" };

export function Requirements({ ids, leave }: { ids: string[]; leave?: () => void }) {
	const [setup, setSetup] = useState("");
	const rows = [...new Set(ids)].flatMap((id) => {
		const why = lacks(id);
		return why ? [{ id, why } as const] : [];
	});
	const plugin = known(setup);
	const fix = (id: string, why: keyof typeof FIX) => {
		if (why === "off" || why === "setup") return setSetup(id);
		leave?.();
		if (why === "install") storeSlug.value = id;
		dialog.value = "plugins";
	};
	return (
		<>
			{rows.length > 0 && (
				<ul class="import-review ext-needs">
					{rows.map(({ id, why }) => (
						<li key={id}>
							<Icon name={known(id)?.icon ?? "puzzle"} size={14} />
							<span>{nameOf(id)}</span>
							<button type="button" class={`btn small${leave ? "" : " primary"}`} onClick={() => fix(id, why)}>
								{t(FIX[why])}
							</button>
						</li>
					))}
				</ul>
			)}
			{plugin && <WidgetSetup key={setup} plugin={plugin} type="" close={() => setSetup("")} done={() => {}} />}
		</>
	);
}

export const unmet = (ids: string[]) => ids.some((id) => lacks(id));

type FieldProps = { field: Field; values: Record<string, any>; onChange: (patch: Record<string, any>) => void };

export function systemWarning(w: Widget, machine?: string) {
	const target = w.machine || machine;
	const wrong = wrongSystem(w, scoped(readings(), target).system?.platform ?? (aimOf(target) ? undefined : hostPlatform.value));
	return wrong && t("hub.html_os_notice", { list: systemNames(systemsOf(w)), os: SYSTEMS[wrong] });
}

export function NeedsNotice({ w, machine, onChange }: { w: Widget; machine?: string; onChange: (patch: Record<string, unknown>) => void }) {
	if (w.type !== "html") return null;
	const ids = neededBy(w);
	const system = systemWarning(w, machine);
	const lacking = unmet(ids);
	if (!system && !lacking) return null;
	const off = ids.some((id) => !known(id)?.enabled);
	return (
		<div class="sd-note insp-needs">
			{system && (
				<p>
					<Icon name="computer" size={16} />
					<span>{system}</span>
				</p>
			)}
			{lacking && (
				<p>
					<Icon name="puzzle" size={16} />
					<span>{t(off ? "hub.html_needs_notice" : "hub.html_needs_setup")}</span>
				</p>
			)}
			<Requirements ids={ids} />
			{(system || off) && (
				<div class="field inline">
					<span class="label">{t("hub.html_needs_anyway")}</span>
					<Switch checked={!!w.anyway} label={t("hub.html_needs_anyway")} onChange={(on) => onChange({ anyway: on || undefined })} />
				</div>
			)}
		</div>
	);
}

export function HtmlSystems({ field, values, onChange }: FieldProps) {
	const on = systemsOf(values);
	const all = Object.keys(SYSTEMS) as System[];
	const toggle = (id: System) => {
		const next = all.filter((s) => (s === id ? !on.includes(s) : on.includes(s)));
		if (next.length) onChange({ os: next.length === all.length && !readManifest(values.html ?? "").os.length ? undefined : next });
	};
	return (
		<div class="field" role="group" aria-label={field.label}>
			<span class="label">{field.label}</span>
			<span class="chips">
				{all.map((id) => (
					<button type="button" key={id} class={`chip${on.includes(id) ? " on" : ""}`} aria-pressed={on.includes(id)} onClick={() => toggle(id)}>
						{SYSTEMS[id]}
					</button>
				))}
			</span>
			{field.help && <span class="hint">{field.help}</span>}
		</div>
	);
}

export function HtmlNeeds({ field, values, onChange }: FieldProps) {
	const listed = listedNeeds(values.needs);
	const coded = readManifest(values.html ?? "").requires;
	const all = neededBy(values);
	const save = (next: string[]) => onChange({ needs: next.length ? next : undefined });
	const add = (text: string) => {
		const id = slugFrom(text);
		if (!EXTENSION.test(id)) return say(t("editor.market_error_bad_name"));
		if (!all.includes(id)) save([...listed, id]);
	};
	// A shared page may read a variable only to show it off. Its author has already said what it needs.
	const spotted = values.shared ? [] : usedBy(values).filter((id) => !all.includes(id) && known(id) && !known(id)!.builtin);
	const options = [
		...plugins.value.map((p) => ({ value: p.id, label: p.name, icon: p.icon })),
		...(stock.value ?? []).filter((e) => !known(e.slug)).map((e) => ({ value: e.slug, label: e.title, icon: "puzzle", hint: t("editor.market_install") })),
	].filter((o) => !all.includes(o.value));
	return (
		<div class="field html-needs" onPointerDownCapture={loadStock} onFocusCapture={loadStock}>
			<span class="label">{field.label}</span>
			{all.length > 0 && (
				<span class="chips html-paths">
					{all.map((id) =>
						coded.includes(id) ? (
							<span key={id} class="chip on">
								{nameOf(id)} <span class="chip-sub">{t("hub.html_from_code")}</span>
							</span>
						) : (
							<button
								type="button"
								key={id}
								class="chip on"
								aria-label={t("editor.remove_name", { name: nameOf(id) })}
								onClick={() => save(listed.filter((x) => x !== id))}>
								{nameOf(id)} <Icon name="x" size={12} />
							</button>
						)
					)}
				</span>
			)}
			{spotted.length > 0 && (
				<>
					<span class="hint">{t("hub.html_needs_spotted")}</span>
					<span class="chips html-paths html-needs-spotted">
						{spotted.map((id) => (
							<button type="button" key={id} class="chip" onClick={() => add(id)}>
								{nameOf(id)} <Icon name="plus" size={12} />
							</button>
						))}
					</span>
				</>
			)}
			<Select value="" adder custom search placeholder={t("editor.add")} onChange={(v) => v && add(v)} options={options} />
			{field.help && <span class="hint">{field.help}</span>}
		</div>
	);
}

/** What the form of the site asks for. It leaves with the code, so pasting that code fills the form in. */
export function HtmlListing({ field, values, onChange }: FieldProps) {
	const id = useId();
	const { summary, tags } = readManifest(values.html ?? "");
	return (
		<>
			<div class="field">
				<label class="label" for={`${id}-summary`}>
					{field.label}
				</label>
				<textarea
					id={`${id}-summary`}
					rows={2}
					maxLength={200}
					value={values.summary ?? ""}
					placeholder={summary || t("hub.html_summary_example")}
					onInput={(e) => onChange({ summary: e.currentTarget.value || undefined })}
				/>
			</div>
			<div class="field">
				<label class="label" for={`${id}-tags`}>
					{t("hub.html_tags")}
				</label>
				<input
					id={`${id}-tags`}
					type="text"
					maxLength={200}
					value={values.tags ?? ""}
					placeholder={tags.join(", ") || t("hub.html_tags_example")}
					onInput={(e) => onChange({ tags: e.currentTarget.value || undefined })}
				/>
				{field.help && <span class="hint">{field.help}</span>}
			</div>
		</>
	);
}
