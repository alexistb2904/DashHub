import type { ComponentChildren } from "preact";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import type { Grants } from "../screens/DeviceMap";

export type Rights = Record<string, boolean>;
export type Entry = { at: number; do: string; result: string; name?: string; detail?: string };

export const PRESET_LABEL: Record<string, string> = {
	recommended: "hosting.preset_recommended",
	none: "hosting.preset_none",
	all: "hosting.preset_all",
	custom: "hosting.preset_custom",
};
const RESULT_LABEL: Record<string, string> = {
	ok: "hosting.result_ok",
	failed: "hosting.result_failed",
	offline: "hosting.result_offline",
	refused: "hosting.result_refused",
	timeout: "hosting.result_timeout",
	paired: "hosting.result_paired",
	scheduled: "hosting.result_scheduled",
	dry_run: "hosting.result_dry_run",
	cancelled_pc: "hosting.result_cancelled",
	cancelled_server: "hosting.result_cancelled",
	refused_device: "hosting.result_refused_device",
	edited: "hosting.result_edited",
};
export const ROLE_LABEL: Record<string, string> = {
	screens: "hosting.role_screens",
	editor: "hosting.role_editor",
	admin: "hosting.role_admin",
	custom: "hosting.role_custom",
};

export const POWER_LABEL: Record<string, string> = { shutdown: "hosting.power_shutdown", restart: "hosting.power_restart", sleep: "hosting.power_sleep" };

export function reason(e: unknown) {
	const text = (e as Error).message ?? String(e);
	try {
		const parsed = JSON.parse(text);
		return typeof parsed?.error === "string" ? parsed.error : text;
	} catch {
		return text;
	}
}

export function roleOf(roles: Record<string, Grants> | undefined, grants: Grants) {
	return Object.entries(roles ?? {}).find(([, set]) => Object.keys(set).every((g) => !!grants[g] === set[g]))?.[0] ?? "custom";
}

export function allows(name: string, preset: string, n: number) {
	const shown = t(PRESET_LABEL[preset] ?? "hosting.preset_custom");
	return n ? t("hosting.pc_allows", { name, preset: shown, n }) : t("hosting.pc_allows_plain", { name, preset: shown });
}

export function when(at?: number) {
	if (!at) return t("hosting.never");
	return new Date(at * 1000).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" });
}

export function Status({ online, text }: { online: boolean; text: string }) {
	return (
		<span class={`host-status${online ? " on" : ""}`}>
			<span class="host-dot" aria-hidden="true" />
			{text}
		</span>
	);
}

export function Log({ entries, server }: { entries: Entry[]; server: boolean }) {
	if (!entries.length) return <p class="hint">{t("hosting.log_empty")}</p>;
	return (
		<ul class="host-log">
			{entries.slice(0, 12).map((e, i) => (
				<li key={`${e.at}-${i}`} class={`host-log-row ${e.result}`}>
					<time>{when(e.at)}</time>
					<span class="host-log-what">{[server && e.name, e.do].filter(Boolean).join(" · ")}</span>
					<span class="host-log-result">{t(RESULT_LABEL[e.result] ?? "hosting.result_failed")}</span>
					{e.detail && <span class="hint host-log-detail">{e.detail}</span>}
				</li>
			))}
		</ul>
	);
}

export function Fold({ id, title, hint, count, children }: { id?: string; title: string; hint?: string; count?: number; children: ComponentChildren }) {
	return (
		<details class="host-fold" id={id && `set-${id}`}>
			<summary>
				<span class="host-fold-text">
					<b>
						{title}
						{count !== undefined && <span class="host-count">{count}</span>}
					</b>
					{hint && <span class="hint">{hint}</span>}
				</span>
				<Icon name="chevron-down" size={16} />
			</summary>
			<div class="host-fold-body">{children}</div>
		</details>
	);
}

export function HostConfirm({ text, label, danger, busy, onYes, onNo }: { text: string; label: string; danger?: boolean; busy?: boolean; onYes: () => void; onNo: () => void }) {
	return (
		<div class="host-confirm" role="alert">
			<span>{text}</span>
			<div class="row">
				<button type="button" class={`btn ${danger ? "danger" : "primary"}`} disabled={busy} onClick={onYes}>
					{label}
				</button>
				<button type="button" class="btn ghost" onClick={onNo}>
					{t("hosting.cancel")}
				</button>
			</div>
		</div>
	);
}
