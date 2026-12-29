import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { Icon } from "../core/icons";
import { saveSettings, type SettingsView } from "../core/server";
import { ember } from "../widgets/core";

export type Mode = "phone" | "iphone" | "cast" | "web" | "deck";
export const PLACES = ["screens", "desktop", "both"] as const;
export type Place = (typeof PLACES)[number];
export type Ctx = {
	view: SettingsView;
	setView: (v: SettingsView) => void;
	hubLit: boolean;
	setHubLit: (v: boolean) => void;
	seen: string | null;
	setSeen: (ip: string | null) => void;
	mode: Mode | null;
	setMode: (m: Mode) => void;
	/** Nothing where this computer has no desktop to offer. */
	place: Place | null;
	setPlace: (p: Place) => void;
	macos: boolean;
};
export type Ready = (save: () => Promise<void>) => void;

export function Choice(props: {
	on?: boolean;
	icon?: string;
	image?: string;
	mark?: string;
	art?: ComponentChildren;
	title: string;
	hint?: string;
	disabled?: boolean;
	onClick: () => void;
}) {
	const [failed, setFailed] = useState(false);
	return (
		<button
			type="button"
			class={`su-key${props.on ? " on" : ""}`}
			aria-pressed={props.on}
			disabled={props.disabled}
			onPointerDown={(e) => ember(e.currentTarget, e)}
			onClick={props.onClick}>
			<span class="ember" />
			{props.on && (
				<span class="su-check" aria-hidden="true">
					<Icon name="check" size={14} />
				</span>
			)}
			{props.art ? (
				props.art
			) : props.mark ? (
				<span class="su-mark">{props.mark}</span>
			) : props.image && !failed ? (
				<img class="su-app-icon" src={props.image} width={28} height={28} alt="" onError={() => setFailed(true)} />
			) : (
				<Icon name={props.icon ?? "grid"} size={28} />
			)}
			<span class="su-key-title">{props.title}</span>
			{props.hint && <span class="su-key-hint">{props.hint}</span>}
		</button>
	);
}

export async function save(patch: Parameters<typeof saveSettings>[0], ctx: Ctx) {
	const v = await saveSettings(patch);
	ctx.setView({ ...v, restart: v.restart || ctx.view.restart });
	return v;
}
