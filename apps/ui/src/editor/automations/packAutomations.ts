import { t } from "../../core/i18n";
import type { Action, Deck } from "../../core/store";
import { uid } from "../model/model";
import { blocking, TEMPLATES, usesOf, type Template } from "./templates";

export function* walk(list?: Action[]): Generator<Action> {
	for (const a of list ?? []) {
		if (!a || typeof a !== "object") continue;
		yield a;
		for (const key of ["then", "else", "actions"]) yield* walk(a[key]);
		for (const branch of a.branches ?? []) yield* walk(branch?.then);
		for (const button of a.buttons ?? []) yield* walk(button?.actions);
	}
}

// What the server holds for approval, among the actions the templates use, and the fields a template leaves to fill in.
const SENSITIVE = /^(homeassistant|googlehome|mqtt)\.|^(keyboard\.(text|hotkey)|windows\.(command|open|app|power|lock|sleep)|(twitch|youtube|kick)\.chat)$/;
const TO_FILL = ["action", "game", "light"];

/** What a template builds, whatever it was named, switched or approved since. */
const shape = ({ id: _i, name: _n, enabled: _e, review: _r, onApproval: _o, ...rest }: Record<string, any>) =>
	JSON.stringify(rest, (key, value) => (key === "off" || key === "review" || key === "todo" ? undefined : value));

export const usable = (ids: string[]): Template[] =>
	ids.map((id) => TEMPLATES.find((x) => x.id === id)).filter((x): x is Template => !!x && !blocking(usesOf(x)).length);

export function attachAutomations(draft: Deck, profileId: string, ids: string[], on: boolean) {
	const profile = draft.profiles?.find((x) => x.id === profileId);
	if (!profile) return;
	for (const tpl of usable(ids)) {
		const made: Record<string, any> = tpl.make();
		let waits = false;
		for (const a of walk(made.actions)) {
			const empty = TO_FILL.filter((key) => a[key] === "");
			if (!empty.length && !SENSITIVE.test(a.do)) continue;
			Object.assign(a, { off: true, review: true }, empty.length ? { todo: empty } : {});
			waits = true;
		}
		const automation = tpl.kind === "automation";
		const list: any[] = automation ? (draft.automations ??= []) : (draft.sequences ??= []);
		let item = list.find((x) => shape(x) === shape(made));
		if (!item) {
			const state = automation ? { enabled: on && !waits, ...(waits && { review: true, ...(on && { onApproval: true }) }) } : {};
			list.push((item = { id: uid(), name: t(`automate.tpl_${tpl.id}`), ...state, ...made }));
			if (waits) profile.review = true;
		} else if (automation && on && !item.review) item.enabled = true;
		const key = automation ? "automations" : "sequences";
		profile[key] = [...new Set([...(profile[key] ?? []), item.id])];
	}
}
