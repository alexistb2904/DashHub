import type { Cond } from "./logic";
import type { Bar, Nav, Side } from "./theme";

export type Trigger = "foreground" | "fullscreen" | "launch" | "manual" | "hours" | "state";
export type Profile = Nav & {
	id: string;
	name: string;
	icon: string;
	pages: string[];
	defaultPage?: string;
	apps: string[];
	trigger?: Trigger;
	anyFullscreen?: boolean;
	exclude?: string[];
	review?: boolean;
	/** What travels with the profile when it is exported. */
	automations?: string[];
	sequences?: string[];
	machine?: string;
	only?: { conds: Cond[]; join?: "and" | "or" };
	when?: { conds: Cond[]; join?: "and" | "or" };
	hold?: number;
	from?: string;
	to?: string;
	days?: number[];
};
export type Foreground = { app: string; fullscreen?: boolean };
type Activity = Foreground & { started: string[] };

export type Choice = {
	active: string | null;
	automatic?: string;
	dismissed?: string;
	locked: boolean;
	follow: boolean;
	manual?: boolean;
	/** The machine whose app chose the profile on screen, for pages aimed at "profile". */
	by?: string;
	/** The profile whose hours are on, once applied, so choosing another one by hand is not undone a moment later. */
	timed?: string;
};

export const START: Choice = { active: null, locked: false, follow: true };

export function restoreChoice(saved: Partial<Choice> & { version?: number; previous?: string | null; auto?: boolean }): Choice {
	return {
		active: (saved.auto && !saved.locked ? saved.previous : saved.active) ?? null,
		manual: saved.manual,
		locked: saved.locked === true,
		follow: saved.version === 2 ? saved.follow !== false : true,
	};
}

export const appName = (app: string) =>
	app
		.trim()
		.toLowerCase()
		.split(/[\\/]/)
		.pop()!
		.replace(/\.(exe|app)$/, "");
const context = (front: Foreground) => `${appName(front.app)}:${front.fullscreen === true}`;
const mode = (p: Profile) => p.trigger ?? "foreground";
const timedMode = (p: Profile) => mode(p) === "hours" || mode(p) === "state";

export function follow(profiles: Profile[], activity: Activity, now: Choice, busy: boolean, by?: string): Choice {
	if (!now.follow || now.locked || busy) return now;
	const started = new Set(activity.started.map(appName));
	const launched = profiles.find((p) => mode(p) === "launch" && p.apps.some((app) => started.has(appName(app))));
	if (launched) return { ...pick(now, launched.id, activity), by };
	const name = appName(activity.app);
	const focus = name ? context(activity) : undefined;
	if (focus === now.dismissed && focus !== undefined) return now;

	const matching = profiles.filter((p) => name && !timedMode(p) && p.apps.some((app) => appName(app) === name));
	const previous = profiles.find((p) => p.id === now.automatic);
	const anyFull = (p: Profile) => !!p.anyFullscreen && mode(p) !== "manual";
	const keep = previous && (anyFull(previous) || (previous.apps.length && (mode(previous) === "foreground" || mode(previous) === "fullscreen")));
	const match = activity.fullscreen === true ? matching.find((p) => mode(p) === "fullscreen") : undefined;
	const any = activity.fullscreen === true && name ? profiles.find((p) => anyFull(p) && !p.exclude?.some((app) => appName(app) === name)) : undefined;
	const automatic =
		!name && keep
			? previous.id
			: activity.fullscreen === undefined && previous && (anyFull(previous) || (mode(previous) === "fullscreen" && matching.includes(previous)))
				? previous.id
				: (match ?? matching.find((p) => mode(p) === "foreground") ?? any ?? (previous && (timedMode(previous) ? previous : profiles.find((p) => p.id === now.timed))))?.id;
	const dismissed = name ? undefined : now.dismissed;
	return automatic === now.automatic && dismissed === now.dismissed ? now : { ...now, automatic, dismissed, by: automatic ? by : now.automatic ? undefined : now.by };
}

/** Whether a profile follows a machine: by default the screen's own (its Auto), "any" for every machine in sight. */
export const watches = (p: Profile, machine: string, auto: string) => p.machine === "any" || (p.machine || auto) === machine;

export type Watched = Foreground & { id: string; started: string[]; changed: number; steady: boolean; gone: boolean };

/** Follows every machine the profiles watch, oldest change first so the latest one wins. Another machine's app that
 * chooses no profile leaves the shown one alone, and a profile whose machine is gone goes back to the default. */
export function followAll(profiles: Profile[], machines: Watched[], auto: string, now: Choice, busy: boolean): Choice {
	if (!now.follow || now.locked || busy) return now;
	let choice = now;
	if (choice.by && machines.find((m) => m.id === choice.by)?.gone !== false)
		choice = { ...choice, automatic: undefined, by: undefined, ...(choice.automatic ? {} : { active: null, manual: false }) };
	// A call or a game that starts at night goes before the profile of the hours.
	const timed = (profiles.find((p) => mode(p) === "state") ?? profiles.find(timedMode))?.id;
	if (timed !== choice.timed) {
		const shown = !choice.automatic || choice.automatic === choice.timed;
		choice = { ...choice, timed, ...(shown ? { automatic: timed, by: undefined } : {}) };
	}
	for (const m of [...machines].sort((a, b) => a.changed - b.changed)) {
		const mine = profiles.filter((p) => watches(p, m.id, auto));
		if (!m.steady || !mine.length) continue;
		const activity = { app: m.app, fullscreen: m.fullscreen, started: m.started };
		const lead = machines.find((x) => x.id === choice.by);
		if (!choice.by || choice.by === m.id) choice = follow(mine, activity, choice, busy, m.id);
		else if (!lead || lead.changed < m.changed) {
			const next = follow(mine, activity, { ...choice, automatic: undefined, dismissed: undefined }, busy, m.id);
			if (next.by === m.id) choice = next;
		}
	}
	return choice;
}

export function pick(now: Choice, id: string | null, front?: Foreground): Choice {
	return { ...now, active: id, automatic: undefined, dismissed: front?.app ? context(front) : undefined, manual: true, by: undefined };
}

/** `front` is the app in front now: it does not take the profile back until another one comes. */
export function switchProfile(now: Choice, id: string, on: boolean, shown: string | null, front?: Foreground): Choice {
	if (now.locked) return now;
	if (on) return pick(now, id, front);
	return shown === id ? { ...pick(now, null, front), manual: false } : now;
}

/** The profile to open for a page that the one on screen does not have: the usual one when it has the page, else the first that does. */
export const profileWith = (profiles: Profile[], page: string, usual?: string) => {
	const found = profiles.filter((p) => p.pages.includes(page));
	return (found.find((p) => p.id === usual) ?? found[0])?.id ?? null;
};

export function activeProfile(profiles: Profile[], choice: Choice, fallback?: string) {
	if (choice.automatic && profiles.some((p) => p.id === choice.automatic)) return choice.automatic;
	if (choice.active === null && choice.manual) return null;
	return profiles.some((p) => p.id === choice.active) ? choice.active : (fallback ?? null);
}

const minutes = (text?: string) => {
	const [h, m] = (text ?? "").split(":").map(Number);
	return Number.isFinite(h) && Number.isFinite(m) ? h * 60 + m : null;
};

export function hoursConds(p: Profile): NonNullable<Profile["only"]> {
	const from = minutes(p.from) ?? 360,
		to = minutes(p.to) ?? 540;
	const after = { path: "clock.minute", op: ">=", value: String(from) },
		before = { path: "clock.minute", op: "<", value: String(to) };
	const days = (p.days ?? []).filter((d) => d >= 1 && d <= 7);
	const conds: Cond[] = [from <= to ? { join: "and", conds: [after, before] } : { join: "or", conds: [after, before] }];
	if (days.length && days.length < 7) conds.push({ join: "or", conds: days.map((d) => ({ path: "clock.weekday", op: "==", value: String(d) })) });
	return { conds, join: "and" };
}

export const STATE_HOLD = 5;

/** Keeps a state profile on for its hold after the state stops, so a state that flickers for a second does not switch the screen. */
export function lingering(heldAt: Map<string, number>, now: number) {
	return (p: Profile, on: boolean) => {
		if (on) heldAt.set(p.id, now);
		return on || now - (heldAt.get(p.id) ?? -Infinity) < (p.hold ?? STATE_HOLD) * 1000;
	};
}

export const eligible = (profiles: Profile[], holds: (only: NonNullable<Profile["only"]>) => boolean, held: (p: Profile, on: boolean) => boolean = (_, on) => on) =>
	profiles.filter(
		(p) =>
			(!p.only?.conds?.length || holds(p.only)) && (mode(p) !== "hours" || holds(hoursConds(p))) && (mode(p) !== "state" || held(p, !!p.when?.conds?.length && holds(p.when)))
	);

type Asked = { screen?: Nav; profile?: Nav; theme?: Nav; look?: Nav; handheld?: boolean };
/** Each setting on its own: the screen's wins, then the profile's, Appearance and the theme. When none says, only a phone hides its navigation. */
export function navOf({ screen, profile, theme, look, handheld }: Asked) {
	const from = [screen, profile, theme, look];
	const pick = <K extends keyof Nav>(key: K): Nav[K] => from.find((x) => x?.[key] !== undefined)?.[key];
	const bar: Bar = pick("bar") ?? (handheld ? "swipe" : "show");
	const slim = pick("nav") === "slim";
	return { bar, side: pick("side"), slim, dots: pick("dots") ?? (slim || bar !== "show"), size: slim ? 48 : 60, dotsAt: pick("dotsAt"), swipe: pick("swipe") };
}

/** The edge the page dots sit on. Without a choice they stay with the bar, unless they would then point the other way than the swipe someone asked for. */
export function dotsSide({ bar, dotsAt, swipe }: Pick<ReturnType<typeof navOf>, "bar" | "dotsAt" | "swipe">, side: Side): Side {
	if (dotsAt) return dotsAt;
	const along = side === "left" || side === "right" ? "y" : "x";
	if (bar === "show" || !swipe || swipe === along) return side;
	return swipe === "x" ? "bottom" : "right";
}

export function pagesOf<T extends { id: string }>(pages: T[], profiles: Profile[], active: string | null): T[] {
	const profile = active ? profiles.find((p) => p.id === active) : undefined;
	const shown = profile ? pages.filter((page) => profile.pages.includes(page.id)) : [];
	return shown.length ? shown : pages;
}

/** A profile opens on its default page, else the first page of its own list, so a page it shares from elsewhere can sit first in the rail. */
export function landingPage(shown: { id: string }[], profiles: Profile[], active: string | null) {
	const profile = profiles.find((p) => p.id === active);
	const first = [profile?.defaultPage, ...(profile?.pages ?? [])].find((id) => shown.some((page) => page.id === id));
	return Math.max(
		0,
		shown.findIndex((page) => page.id === first)
	);
}
