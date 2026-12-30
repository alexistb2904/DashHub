import { useState } from "preact/hooks";
import { ink } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import type { Look } from "../../core/logic";
import { type Field, type Widget } from "../../core/store";
import { Fields } from "../fields/Fields";
import { ACCENT, BACKGROUND, INK, TILE_STYLE } from "../../widgets/definitions";
import { CondList, condsText } from "./Conditions";

// In a look an empty value keeps the widget's own style, so the first choice says that instead of "like the theme".
const styleFields = (): Field[] => [
	BACKGROUND,
	...INK,
	ACCENT,
	...TILE_STYLE.map((f) => ({ ...f, choices: f.choices!.map(([v, l]): [string, string] => [v, v === "" ? t("editor.look_keep") : l]) })),
];

function LookRule({ look, n, count, set, move, remove }: { look: Look; n: number; count: number; set: (next: Look) => void; move: (by: number) => void; remove: () => void }) {
	const [open, setOpen] = useState(!look.conds.some((c) => c.path || c.conds?.length));
	const name = look.name || t("editor.look_n", { n: n + 1 });
	const when = condsText(look.conds, look.join) || t("logic.condition_to_pick_2");
	return (
		<div class="state look">
			<div class="state-head">
				<span class="rule-swatch" style={look.style.bg ? { background: (ink(look.style.bg) as { background?: string }).background } : undefined} aria-hidden="true" />
				<button type="button" class="rule-sum" aria-expanded={open} onClick={() => setOpen(!open)}>
					<span class="state-name">{name}</span>
					<span class="hint" title={when}>
						{when}
					</span>
				</button>
				<button type="button" class="mini" disabled={n === 0} aria-label={t("editor.look_move_up")} title={t("editor.look_move_up")} onClick={() => move(-1)}>
					<Icon name="chevron-up" size={14} />
				</button>
				<button type="button" class="mini" disabled={n === count - 1} aria-label={t("editor.look_move_down")} title={t("editor.look_move_down")} onClick={() => move(1)}>
					<Icon name="chevron-down" size={14} />
				</button>
				<button type="button" class="mini danger" aria-label={t("editor.look_remove")} title={t("editor.look_remove")} onClick={remove}>
					<Icon name="trash" size={14} />
				</button>
			</div>
			{open && (
				<>
					<input
						value={look.name ?? ""}
						placeholder={t("editor.look_n", { n: n + 1 })}
						aria-label={t("editor.look_name")}
						onInput={(e) => set({ ...look, name: e.currentTarget.value || undefined })}
					/>
					<span class="if-kw">{t("logic.when")}</span>
					<CondList conds={look.conds} join={look.join} onChange={(conds, join) => set({ ...look, conds, join })} />
					<span class="if-kw">{t("logic.then")}</span>
					<Fields fields={styleFields()} values={look.style} onChange={(patch) => set({ ...look, style: { ...look.style, ...patch } })} />
				</>
			)}
		</div>
	);
}

export function Looks({ w, onChange }: { w: Widget; onChange: (patch: Record<string, unknown>) => void }) {
	// Pasted code may carry anything here: each rule is read into the shape the editor works on.
	const looks: Look[] = (Array.isArray(w.looks) ? w.looks : [])
		.filter((l: unknown) => l && typeof l === "object")
		.map((l: Look) => ({ ...l, conds: Array.isArray(l.conds) ? l.conds : [], style: l.style && typeof l.style === "object" ? l.style : {} }));
	const save = (next: Look[]) => onChange({ looks: next.length ? next : undefined });
	return (
		<div class="states">
			<span class="hint">{t("editor.looks_hint")}</span>
			{looks.map((look, i) => (
				<LookRule
					key={i}
					look={look}
					n={i}
					count={looks.length}
					set={(next) => save(looks.map((x, k) => (k === i ? next : x)))}
					move={(by) => {
						const next = [...looks];
						next.splice(i + by, 0, next.splice(i, 1)[0]);
						save(next);
					}}
					remove={() => save(looks.filter((_, k) => k !== i))}
				/>
			))}
			<button type="button" class="btn dashed" onClick={() => save([...looks, { conds: [{ path: "", op: "true" }], style: {} }])}>
				<Icon name="plus" size={14} />
				{t("editor.look_add")}
			</button>
		</div>
	);
}
