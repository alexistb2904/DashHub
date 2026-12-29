import { useId } from "preact/hooks";
import { t } from "../../core/i18n";
import { dotsSide, navOf } from "../../core/profiles";
import { BARS, NAV, SIDES, type Bar, type Look, type Nav, type Side } from "../../core/theme";
import { LookThumb } from "./Themes";
import { Select, Switch } from "../ui";

type Props = {
	value: Nav;
	/** What applies where `value` says nothing, the strongest first. */
	under?: (Nav | undefined)[];
	look?: Look;
	/** Offers "Automatic", for the settings no other one sits above. */
	auto?: boolean;
	reset?: string;
	onChange: (patch: Nav) => void;
};

/** Gives every setting of the bar back to what sits above. */
export const NO_NAV: Nav = Object.fromEntries(NAV.map((key) => [key, undefined]));
export const hasNav = (n: Nav) => NAV.some((key) => n[key] !== undefined);

/** The settings of the navigation bar, the same in Appearance, a profile, a theme and the first setup. Each choice is drawn with the others applied. */
export function NavField({ value, under = [], look, auto, reset, onChange }: Props) {
	const id = useId();
	const now = navOf({ screen: value, profile: under[0], theme: under[1] });
	const side = now.side ?? "left";
	const said = value.bar ?? under.find((x) => x?.bar)?.bar;
	const bar: Bar | "auto" = said ?? (auto ? "auto" : now.bar);
	const automatic = auto && !under.some((x) => x?.bar);
	const card = (key: string, on: boolean, name: string, shown: Partial<Parameters<typeof LookThumb>[0]>, pick: () => void) => (
		<button type="button" key={key} role="radio" class={`look-opt${on ? " on" : ""}`} aria-checked={on} onClick={pick}>
			<LookThumb
				look={look}
				side={side}
				bar={now.bar}
				slim={now.slim}
				dots={now.dots}
				dotsAt={dotsSide({ ...now, ...shown, bar: shown.bar ?? now.bar }, shown.side ?? side)}
				{...shown}
			/>
			<span class="look-name">{name}</span>
		</button>
	);
	return (
		<div class="nav-field">
			<div class="nav-parts">
				<div class="nav-part">
					<span class="label">{t("access.nav")}</span>
					<div class="nav-opts" role="radiogroup" aria-label={t("access.nav")} aria-describedby={`${id}-bar`}>
						{(automatic ? (["auto", ...BARS] as const) : BARS).map((v) => {
							const as: Bar = v === "auto" ? "show" : v;
							const dots = navOf({ screen: { ...value, bar: as }, profile: under[0], theme: under[1] }).dots;
							return card(v, bar === v, t(`access.nav_${v}`), { bar: as, dots, phone: v === "auto" }, () => onChange({ bar: v === "auto" ? undefined : v }));
						})}
					</div>
					<p class="hint" id={`${id}-bar`}>
						{t(`access.nav_${bar}_hint`)}
					</p>
				</div>
				<div class="nav-part">
					<span class="label">{t("access.rail_side")}</span>
					<div class="nav-opts nav-sides" role="radiogroup" aria-label={t("access.rail_side")}>
						{SIDES.map((v) => card(v, side === v, t(`access.side_${v}`), { side: v }, () => onChange({ side: v })))}
					</div>
				</div>
				<div class="nav-part">
					<span class="label">{t("access.nav_pages")}</span>
					<div class="nav-opts" role="radiogroup" aria-label={t("access.nav_pages")} aria-describedby={`${id}-swipe`}>
						{(["x", "y"] as const).map((v) => card(v, (now.swipe ?? "x") === v, t(`access.nav_swipe_${v}`), { swipe: v }, () => onChange({ swipe: v })))}
					</div>
					{now.swipe === "y" && (
						<p class="hint" id={`${id}-swipe`}>
							{t("access.nav_swipe_y_hint")}
						</p>
					)}
				</div>
			</div>
			<div class="nav-more">
				<div class="field inline">
					<span class="label">{t("access.nav_style")}</span>
					<div class="segmented small" role="group" aria-label={t("access.nav_style")}>
						{(["full", "slim"] as const).map((v) => {
							const on = now.slim === (v === "slim");
							return (
								<button type="button" key={v} class={on ? "on" : ""} aria-pressed={on} onClick={() => onChange({ nav: v })}>
									{t(`access.nav_${v}`)}
								</button>
							);
						})}
					</div>
				</div>
				<div class="field inline">
					<span class="label">{t("access.nav_dots")}</span>
					<Switch checked={now.dots} label={t("access.nav_dots")} onChange={(dots) => onChange({ dots })} />
				</div>
				{now.dots && (
					<div class="field inline">
						<span class="label">{t("access.nav_dots_at")}</span>
						<Select
							label={t("access.nav_dots_at")}
							value={now.dotsAt ?? ""}
							options={["", ...SIDES].map((v) => ({ value: v, label: t(v ? `access.side_${v}` : "access.nav_auto") }))}
							onChange={(v) => onChange({ dotsAt: (v || undefined) as Side | undefined })}
						/>
					</div>
				)}
			</div>
			{reset && hasNav(value) && (
				<button type="button" class="btn small ghost nav-reset" onClick={() => onChange(NO_NAV)}>
					{reset}
				</button>
			)}
		</div>
	);
}

/** Writes a change of the field in a profile, a theme or the deck: what goes back to the default leaves no key behind. */
export function putNav(target: Nav, patch: Nav) {
	Object.assign(target, patch);
	for (const key of Object.keys(patch) as (keyof Nav)[]) if (patch[key] === undefined) delete target[key];
}
