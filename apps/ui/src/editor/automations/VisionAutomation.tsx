import { useId, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api } from "../../core/store";
import { saving } from "../model/model";
import { Select } from "../controls/ui";

export type VisionMode = "color" | "gauge" | "ocr" | "digits" | "template";
export type VisionRole = "trigger" | "condition";
type Op = "==" | ">=" | "<=" | "contains";
export type VisionSource = {
	kind: "vision";
	monitor: number;
	aspect: string;
	hz: number;
	spec: { kind: VisionMode } & Record<string, unknown>;
	comparison: { op: Op; value: boolean | number | string };
};
const OPS: Record<Op, string> = {
	"==": "editor.equals",
	">=": "editor.is_at_least",
	"<=": "editor.is_at_most",
	contains: "editor.contains",
};

const MODES: Record<VisionMode, string> = {
	color: "vision.mode_color",
	gauge: "vision.mode_gauge",
	digits: "vision.mode_digits",
	ocr: "vision.mode_ocr",
	template: "vision.mode_template",
};

export function describeVision(src?: VisionSource): string {
	if (!src?.spec?.kind || !src.comparison) return t("vision.configure_source");
	const mode = src.spec.kind;
	const type = t(MODES[mode] ?? "vision.configure_source");
	if (mode === "color" || mode === "template") {
		const channel = src.spec.rgb;
		const hex =
			mode === "color" && Array.isArray(channel) && channel.length === 3
				? " #" +
					channel
						.map((x) => Number(x).toString(16).padStart(2, "0"))
						.join("")
						.toUpperCase()
				: "";
		return type + hex + " · " + t(src.comparison.value ? "vision.source_present" : "vision.source_absent");
	}
	return `${type} · ${t(OPS[src.comparison.op])} ${src.comparison.value}${mode === "gauge" ? "%" : ""}`;
}

export function VisionComparison({
	id,
	role,
	mode,
	monitor,
	spec,
	ready,
	aspect,
	initial,
	onSave,
}: {
	id: string;
	role: VisionRole;
	mode: VisionMode;
	monitor: number;
	spec: Record<string, unknown>;
	ready: boolean;
	aspect: string;
	initial?: VisionSource;
	onSave: (source: VisionSource) => void;
}) {
	const opId = useId();
	const bool = mode === "color" || mode === "template";
	const prev = initial?.spec.kind === mode ? initial : undefined;
	const [op, setOp] = useState<Op>(prev?.comparison.op ?? (mode === "ocr" || bool ? "==" : ">="));
	const [target, setTarget] = useState(prev ? String(prev.comparison.value) : mode === "gauge" ? "90" : bool ? "true" : "");
	const [hz, setHz] = useState(prev?.hz ?? 2);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const numberTarget = Number(target);
	const compareValid =
		bool ||
		(mode === "ocr"
			? !!target.trim()
			: !!target.trim() &&
				Number.isFinite(numberTarget) &&
				numberTarget >= 0 &&
				(mode === "gauge" ? numberTarget <= 100 : Number.isSafeInteger(numberTarget) && numberTarget <= 999999999));
	const value = bool ? target === "true" : mode === "ocr" ? target.trim() : numberTarget;
	const stillSaving = saving.value !== "saved";
	const canSave = ready && !!aspect && compareValid && Number.isInteger(hz) && hz >= 1 && hz <= 5 && !stillSaving;

	async function save() {
		if (!canSave || busy) return;
		setBusy(true);
		setError("");
		try {
			const result = await api<{ source: VisionSource }>("POST", "/api/admin/vision/source", {
				confirmed: true,
				id,
				role,
				monitor,
				spec,
				hz: role === "trigger" ? hz : 2,
				comparison: { op, value },
				aspect,
			});
			onSave(result.source);
		} catch (e) {
			setError(t((e as Error).message?.includes("too_many_rules") ? "vision.source_trigger_limit" : "vision.source_save_failed"));
		} finally {
			setBusy(false);
		}
	}

	return (
		<section class="vision-section">
			<h4>{t(role === "trigger" ? "vision.source_trigger_test" : "vision.source_condition_test")}</h4>
			<p class="hint">{t(role === "trigger" ? "vision.source_trigger_hint" : "vision.source_condition_hint")}</p>
			<fieldset class="vision-fields" disabled={busy}>
				{bool ? (
					<div class="field">
						<label class="label" for={opId}>
							{t("vision.source_match")}
						</label>
						<Select
							id={opId}
							value={target}
							options={[
								{ value: "true", label: t("vision.source_present") },
								{ value: "false", label: t("vision.source_absent") },
							]}
							onChange={setTarget}
						/>
					</div>
				) : (
					<div class="vision-grid">
						<div class="field">
							<label class="label" for={opId}>
								{t("vision.source_match")}
							</label>
							<Select
								id={opId}
								value={op}
								options={(mode === "ocr" ? (["==", "contains"] as Op[]) : ([">=", "<=", "=="] as Op[])).map((v) => ({ value: v, label: t(OPS[v]) }))}
								onChange={(v) => setOp(v as Op)}
							/>
						</div>
						<label class="field">
							<span class="label">{t(mode === "gauge" ? "vision.automation_fill_target" : "vision.automation_target")}</span>
							{mode === "ocr" ? (
								<input value={target} maxLength={120} onInput={(e) => setTarget(e.currentTarget.value)} />
							) : (
								<input
									type="number"
									min={0}
									max={mode === "gauge" ? 100 : 999999999}
									step={mode === "gauge" ? 0.1 : 1}
									value={target}
									onInput={(e) => setTarget(e.currentTarget.value)}
								/>
							)}
						</label>
					</div>
				)}
				{role === "trigger" && (
					<details class="vision-advanced">
						<summary>{t("vision.automation_frequency")}</summary>
						<label class="field">
							<span class="label">{t("vision.automation_frequency")}</span>
							<input type="number" min={1} max={5} step={1} value={hz} onInput={(e) => setHz(Number(e.currentTarget.value))} />
						</label>
					</details>
				)}
			</fieldset>
			{stillSaving && <p class="hint">{t("vision.automation_wait_save")}</p>}
			{!ready && <p class="hint">{t("vision.source_measure_first")}</p>}
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			<div class="vision-actions">
				<button type="button" class="btn primary" disabled={!canSave || busy} onClick={() => void save()}>
					<Icon name="check" size={16} />
					{t(role === "trigger" ? "vision.source_use_trigger" : "vision.source_use_condition")}
				</button>
			</div>
		</section>
	);
}
