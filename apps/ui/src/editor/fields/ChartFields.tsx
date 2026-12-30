import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { resolve } from "../../core/logic";
import { state, type Field } from "../../core/store";
import { chosen, stats } from "../../widgets/measures";
import { colorOf, PALETTES, paletteOf, type NamedColor, type Step } from "../../widgets/paints";
import { itemKeys, keysOf, rowsOf } from "../../widgets/rows";
import { ColorPop, Select, type Option } from "../ui";
import { ListField, type Values } from "./Fields";
import { useRemote } from "./RemoteField";

type Set = (value: any) => void;
const NEXT = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#9887ef"];
const list = <T,>(value: unknown) => (Array.isArray(value) ? value.filter((x) => x && typeof x === "object") : []) as T[];
const optionsOf = (names: string[]): Option[] => [...new Set(names.filter(Boolean))].map((value) => ({ value, label: value }));

export function PaletteField({ field, value, set }: { field: Field; value: unknown; set: Set }) {
	const own = Array.isArray(value) ? (value as string[]) : null;
	const strip = (colors: string[]) => colors.map((c, i) => <i key={i} style={{ background: c }} />);
	return (
		<>
			<div class="color-sets" role="group" aria-label={field.label}>
				{["", ...Object.keys(PALETTES)].map((id) => {
					const on = !own && (value ?? "") === id;
					const name = t(id ? `editor.palette_${id}` : "editor.palette_theme");
					return (
						<button type="button" key={id} class={`color-set${on ? " on" : ""}`} aria-pressed={on} aria-label={name} title={name} onClick={() => set(id)}>
							{id ? strip(PALETTES[id]) : <span>{name}</span>}
						</button>
					);
				})}
				<button
					type="button"
					class={`color-set${own ? " on" : ""}`}
					aria-pressed={!!own}
					onClick={() => !own && set((paletteOf(value).length ? paletteOf(value) : NEXT).slice(0, 4))}>
					<span>{t("editor.palette_own")}</span>
				</button>
			</div>
			{own && (
				<div class="swatches" role="group" aria-label={t("editor.palette_own")}>
					{own.map((color, i) => (
						<ColorPop key={i} value={color} active label={t("editor.color_n", { n: i + 1 })} onChange={(c) => c && set(own.map((x, k) => (k === i ? c : x)))} />
					))}
					{own.length > 1 && (
						<button type="button" class="mini" aria-label={t("editor.remove_last_color")} title={t("editor.remove_last_color")} onClick={() => set(own.slice(0, -1))}>
							<Icon name="minus" size={14} />
						</button>
					)}
					{own.length < 12 && (
						<button
							type="button"
							class="mini"
							aria-label={t("editor.add_a_color")}
							title={t("editor.add_a_color")}
							onClick={() => set([...own, NEXT[own.length % NEXT.length]])}>
							<Icon name="plus" size={14} />
						</button>
					)}
				</div>
			)}
		</>
	);
}

function namesIn(values: Values): string[] {
	if (Array.isArray(values.paths) && values.paths.length) {
		const seen = values.paths.map((p: string) => resolve(state.value, p)).filter((v: unknown) => v !== null && v !== undefined && typeof v !== "object");
		return seen.map(String);
	}
	if (values.type === "rings") return chosen(state.value, values.metrics ?? []).map((m) => m.name);
	if (Array.isArray(values.metrics)) return stats(state.value).map((m) => m.name);
	const series = keysOf(values.valueKey),
		names = keysOf(values.names);
	if (values.type === "linechart" || values.type === "graph" || (values.type === "barchart" && series.length > 1)) {
		const keys =
			values.type === "graph"
				? [values.path, ...(values.also ?? [])].map((p: string) =>
						String(p ?? "")
							.split(".")
							.pop()!
							.replace(/_/g, " ")
					)
				: series;
		return keys.map((k, i) => names[i] ?? k);
	}
	const data = resolve(state.value, values.path ?? "");
	if (values.type === "table") {
		const items = Array.isArray(data) ? data : Object.values(data ?? {});
		return items
			.slice(0, 50)
			.flatMap((item: any) => (item && typeof item === "object" ? Object.values(item) : [item]).filter((v) => typeof v === "string" && v.length < 30) as string[]);
	}
	return rowsOf(data, values.labelKey, values.valueKey).map((r) => r.label);
}

type ColorsProps = { field: Field; value: unknown; values: Values; set: Set; options: Option[]; loading?: boolean };

function ColorRows({ field, value, values, set, options, loading }: ColorsProps) {
	const rows = list<NamedColor>(value);
	const edit = (i: number, patch: Partial<NamedColor>) => set(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
	const free = options.filter((o) => !rows.some((r) => r.name === o.value));
	const add = () => {
		const name = free[0]?.value ?? "";
		const at = options.findIndex((o) => o.value === name);
		set([...rows, { name, color: colorOf({ palette: values.palette }, name, Math.max(at, 0)) ?? NEXT[rows.length % NEXT.length] }]);
	};
	return (
		<div class="entries" role="group" aria-label={field.label}>
			{rows.map((r, i) => (
				<div key={i} class="color-row">
					<ColorPop value={r.color} active={!!r.color} label={t("editor.color_of", { name: r.name || String(i + 1) })} onChange={(c) => c && edit(i, { color: c })} />
					<Select
						value={r.name}
						options={() => [...options.filter((o) => o.value === r.name), ...free]}
						custom
						search
						loading={loading}
						label={t("editor.name")}
						placeholder={t("editor.choose")}
						onChange={(name) => edit(i, { name })}
					/>
					<button
						type="button"
						class="mini danger"
						aria-label={t("editor.remove_name", { name: r.name || String(i + 1) })}
						title={t("editor.remove_name", { name: r.name || String(i + 1) })}
						onClick={() => set(rows.filter((_, k) => k !== i))}>
						<Icon name="trash" size={14} />
					</button>
				</div>
			))}
			<button type="button" class="btn dashed small" onClick={add}>
				<Icon name="plus" size={14} />
				{t("editor.add_a_color")}
			</button>
		</div>
	);
}

function RemoteColors(props: Omit<ColorsProps, "options">) {
	const remote = useRemote(props.field, props.values);
	return <ColorRows {...props} options={remote.options} loading={remote.loading} />;
}

export function NamedColorsField(props: Omit<ColorsProps, "options">) {
	return props.field.url ? <RemoteColors {...props} /> : <ColorRows {...props} options={optionsOf(namesIn(props.values))} />;
}

const LEVELS = [
	{ value: 0, color: "#0aac23" },
	{ value: 60, color: "#d28e05" },
	{ value: 85, color: "#eb6263" },
];

export function StepsField({ field, value, set }: { field: Field; value: unknown; set: Set }) {
	const rows = list<Step>(value);
	const edit = (i: number, patch: Partial<Step>) => set(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
	return (
		<div class="entries" role="group" aria-label={field.label}>
			{rows.map((r, i) => (
				<div key={i} class="color-row">
					<ColorPop value={r.color} active={!!r.color} label={t("editor.color_from", { value: r.value ?? "" })} onChange={(c) => c && edit(i, { color: c })} />
					<label class="color-from">
						<span>{t("editor.from_value")}</span>
						<input
							type="number"
							step="any"
							value={r.value ?? ""}
							aria-label={t("editor.from_value")}
							onInput={(e) => edit(i, { value: e.currentTarget.value === "" ? null : Number(e.currentTarget.value) })}
						/>
					</label>
					<button
						type="button"
						class="mini danger"
						aria-label={t("editor.remove_step")}
						title={t("editor.remove_step")}
						onClick={() => set(rows.filter((_, k) => k !== i))}>
						<Icon name="trash" size={14} />
					</button>
				</div>
			))}
			<button
				type="button"
				class="btn dashed small"
				onClick={() => set(rows.length ? [...rows, { value: (rows[rows.length - 1].value ?? 0) + 10, color: NEXT[rows.length % NEXT.length] }] : LEVELS)}>
				<Icon name="plus" size={14} />
				{t("editor.add_a_step")}
			</button>
		</div>
	);
}

const keyOptions = (values: Values, field: Field) => {
	const data = resolve(state.value, values[field.source ?? "path"] ?? "");
	const first: any = (Array.isArray(data) ? data : Object.values(data ?? {}))[0];
	return itemKeys(data).map((key): Option => {
		const said = resolve(first, key);
		return { value: key, label: key, hint: said === undefined || said === null ? undefined : String(said).slice(0, 30) };
	});
};

/** A field of the entries of a list, picked among those the list has right now. With `multi`, several of them, kept as "a, b". */
export function ItemKeyField({ id, field, value, values, set }: { id: string; field: Field; value: string; values: Values; set: Set }) {
	const options = () => keyOptions(values, field);
	if (field.multi) return <ListField value={keysOf(value)} options={options()} set={(v) => set(v.join(", "))} />;
	return <Select id={id} value={value} options={() => [{ value: "", label: t("editor.automatic") }, ...options()]} custom search onChange={set} />;
}

type Column = { key: string; title?: string };

export function ColumnsField({ field, value, values, set }: { field: Field; value: unknown; values: Values; set: Set }) {
	const rows = list<Column>(value);
	const free = () => keyOptions(values, field).filter((o) => !rows.some((r) => r.key === o.value));
	const edit = (i: number, patch: Partial<Column>) => set(rows.map((r, k) => (k === i ? { ...r, ...patch } : r)));
	return (
		<div class="entries" role="group" aria-label={field.label}>
			{rows.map((r, i) => (
				<div key={i} class="entries-row column-row">
					<Select
						value={r.key}
						options={() => [{ value: r.key, label: r.key }, ...free()]}
						custom
						search
						label={t("editor.column_value")}
						onChange={(key) => edit(i, { key })}
					/>
					<input type="text" value={r.title ?? ""} placeholder={r.key} aria-label={t("editor.column_title")} onInput={(e) => edit(i, { title: e.currentTarget.value })} />
					<button
						type="button"
						class="mini danger"
						aria-label={t("editor.remove_name", { name: r.title || r.key })}
						title={t("editor.remove_name", { name: r.title || r.key })}
						onClick={() => set(rows.filter((_, k) => k !== i))}>
						<Icon name="trash" size={14} />
					</button>
				</div>
			))}
			<Select value="" adder custom search placeholder={t("editor.add_a_column")} options={free} onChange={(key) => key && set([...rows, { key }])} />
		</div>
	);
}
