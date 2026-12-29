import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, type Field } from "../../core/store";
import { type Corrections, carry, freshId, gray, guided, HEX, hexOf, type Profile, partsOf, type Spot, setLevel, setTo, type White, wantedOf } from "./correction";
import { ColorPop, Modal, type Option, Select, Track } from "../ui";

type Lamp = Option & { leds: number; own: string; on: boolean };
type Known = { ready: Profile[]; lights: Lamp[] };
type Shown = { color: string; profile?: Profile };

const SEND = 90;
// The light takes its own look back 15 seconds after the last word from here, in case the page is closed.
const KEEP = 5000;
const CHANNELS = ["red", "green", "blue"] as const;
const PURE = ["#ff0000", "#00ff00", "#0000ff"];
const TRIALS = ["#ffffff", "#808080", "#303030", "#ffb478", "#ff8000", "#8000ff", "#00b4ff"];
const NAMES: Record<string, string> = { "#ff0000": "editor.red", "#00ff00": "editor.green", "#0000ff": "editor.blue" };

const attempt = async (light: string, shown?: Shown) => {
	const { errors = [] } = await api<{ errors?: string[] }>("POST", "/api/admin/run", {
		actions: [{ do: "lights.try_color", light, color: shown?.color ?? "", ...(shown?.profile ? { profile: shown.profile } : {}) }],
	});
	return errors[0] ?? "";
};

// Keeps a color on the real light for as long as the window is open, and sends each change at most ten times a second.
function useLight(light: string, shown: Shown) {
	const [error, setError] = useState("");
	const latest = useRef(shown);
	latest.current = shown;
	const soon = useRef(0);
	const send = () =>
		void attempt(light, latest.current)
			.catch((e: Error) => e.message)
			.then(setError);
	useEffect(() => {
		if (!light) return;
		send();
		const beat = window.setInterval(send, KEEP);
		return () => {
			clearInterval(beat);
			clearTimeout(soon.current);
			soon.current = 0;
			void attempt(light).catch(() => {});
		};
	}, [light]);
	useEffect(() => {
		if (!light) return;
		soon.current ||= window.setTimeout(() => {
			soon.current = 0;
			send();
		}, SEND);
	}, [JSON.stringify(shown)]);
	return error;
}

function Slider({
	label,
	text,
	...track
}: {
	label: string;
	text: string;
	value: number;
	min: number;
	max: number;
	step: number;
	background?: string;
	onChange: (v: number) => void;
}) {
	return (
		<div class="correct-slider">
			<span>{label}</span>
			<Track label={label} {...track} />
			<output>{text}</output>
		</div>
	);
}

const percent = (v: number) => v.toLocaleString(locale(), { style: "percent", maximumFractionDigits: 0 });
const nameOf = (profile: Profile, spot: Spot) => {
	const wanted = wantedOf(profile, spot);
	return spot.of === "whites" ? t("editor.correct_white_at", { percent: percent(profile.whites[spot.at].level / 255) }) : NAMES[wanted] ? t(NAMES[wanted]) : wanted;
};

function Mixer({ to, change }: { to: string; change: (to: string) => void }) {
	const rgb = partsOf(to);
	return (
		<>
			{CHANNELS.map((channel, i) => (
				<Slider
					key={channel}
					label={t(`editor.${channel}`)}
					text={String(rgb[i])}
					value={rgb[i]}
					min={0}
					max={255}
					step={1}
					background={`linear-gradient(to right, #000, ${PURE[i]})`}
					onChange={(v) => change(hexOf(rgb.map((c, n) => (n === i ? v : c))))}
				/>
			))}
		</>
	);
}

function Calibrate({
	start,
	lamp,
	lamps,
	guide,
	onSave,
	onClose,
}: {
	start: Profile;
	lamp?: Lamp;
	lamps: Lamp[];
	guide: boolean;
	onSave: (p: Profile) => Promise<string>;
	onClose: () => void;
}) {
	const [profile, setProfile] = useState(start);
	const [light, setLight] = useState(lamp?.value ?? "");
	const [step, setStep] = useState(guide ? 0 : -1);
	const [picked, setPicked] = useState<Spot>({ of: "whites", at: 0 });
	const [before, setBefore] = useState(false);
	const [trial, setTrial] = useState("");
	const [failed, setFailed] = useState("");
	const [busy, setBusy] = useState(false);
	const tour: Spot[] = [...start.whites.map((_, at) => ({ of: "whites" as const, at })), ...[0, 1, 2].map((at) => ({ of: "colors" as const, at }))];
	const walking = step >= 0;
	const spot = walking ? tour[step] : picked;
	const wanted = trial || wantedOf(profile, spot);
	const to = profile[spot.of][spot.at].to;
	const error = useLight(light, trial ? { color: trial, profile: before ? undefined : profile } : { color: before ? wanted : to });
	const last = spot.of === "whites" && spot.at === profile.whites.length - 1;
	const go = (next: number) => {
		setBefore(false);
		if (next > step && spot.of === "whites") setProfile(carry(profile, spot.at));
		if (next < tour.length) return setStep(next);
		setStep(-1);
		setPicked({ of: "whites", at: 0 });
	};
	const pick = (next: Spot) => {
		setTrial("");
		setBefore(false);
		setPicked(next);
	};
	const adjust = (patch: Partial<Profile>) => setProfile({ ...profile, ...patch });
	const spots: Spot[] = (["whites", "colors"] as const).flatMap((of) => profile[of].map((_, at) => ({ of, at })));
	const level = spot.of === "whites" ? profile.whites[spot.at].level : 0;
	// Sliding the brightness down to nothing and back would round the balance away.
	const balance = useRef<White | null>(null);
	useEffect(() => {
		balance.current = null;
	}, [spot.of, spot.at]);
	const relevel = (v: number) => {
		const n = Math.max(1, Math.min(255, Math.round(v)));
		balance.current ??= profile.whites[spot.at];
		const next = setLevel(profile, spot.at, n, balance.current);
		setProfile(walking ? { ...next, least: n } : next);
	};
	const mix = (v: string) => {
		balance.current = null;
		setProfile(setTo(profile, spot, v));
	};
	const hint = !walking
		? ""
		: spot.of === "colors"
			? "editor.correct_step_color"
			: last
				? "editor.correct_step_least"
				: spot.at
					? "editor.correct_step_dim"
					: "editor.correct_step_white";
	const save = () => {
		setBusy(true);
		void onSave({ ...profile, name: profile.name.trim() || start.name }).then((e) => {
			setBusy(false);
			setFailed(e);
		});
	};
	return (
		<Modal
			wide
			class="correct-window"
			title={walking ? t("editor.correct_guide", { name: lamp?.label ?? "" }) : t("editor.correct_edit")}
			onClose={onClose}
			footer={
				<div class="row wrap end">
					{walking ? (
						<>
							<span class="hint correct-count">{t("editor.correct_step", { n: step + 1, of: tour.length })}</span>
							{step > 0 && (
								<button type="button" class="btn ghost" onClick={() => go(step - 1)}>
									{t("editor.correct_back")}
								</button>
							)}
							<button type="button" class="btn primary" onClick={() => go(step + 1)}>
								{t("editor.correct_next")}
							</button>
						</>
					) : (
						<button type="button" class="btn primary" disabled={busy} onClick={save}>
							{t("editor.save")}
						</button>
					)}
				</div>
			}>
			{!walking && (
				<>
					<label class="field">
						<span class="label">{t("editor.name")}</span>
						<input value={profile.name} maxLength={60} onInput={(e) => adjust({ name: e.currentTarget.value })} />
					</label>
					<div class="field">
						<span class="label">{t("editor.correct_shown_on")}</span>
						<Select value={light} label={t("editor.correct_shown_on")} options={[{ value: "", label: t("editor.correct_no_light") }, ...lamps]} onChange={setLight} />
					</div>
					<div class="field">
						<span class="label">{t("editor.correct_points")}</span>
						<span class="hint">{t("editor.correct_points_hint")}</span>
						<div class="correct-points">
							{spots.map((s) => {
								const on = !trial && s.of === picked.of && s.at === picked.at;
								return (
									<button type="button" key={`${s.of}${s.at}`} class={on ? "on" : ""} aria-pressed={on} onClick={() => pick(s)}>
										<i style={{ background: wantedOf(profile, s) }} aria-hidden="true" />
										{nameOf(profile, s)}
									</button>
								);
							})}
							<button
								type="button"
								onClick={() => {
									const next = 200;
									pick({ of: "whites", at: profile.whites.length });
									adjust({ whites: [...profile.whites, { level: next, to: gray(next) }] });
								}}>
								<Icon name="plus" size={14} />
								{t("editor.white")}
							</button>
							<button
								type="button"
								onClick={() => {
									pick({ of: "colors", at: profile.colors.length });
									adjust({ colors: [...profile.colors, { from: "#ff8000", to: "#ff8000" }] });
								}}>
								<Icon name="plus" size={14} />
								{t("editor.correct_a_color")}
							</button>
						</div>
					</div>
				</>
			)}
			{hint && <p class="correct-hint">{t(hint, { color: nameOf(profile, spot) })}</p>}
			<div class="correct-pair">
				<figure>
					<div style={{ background: wanted }} />
					<figcaption>{t("editor.correct_wanted")}</figcaption>
				</figure>
				<div class="correct-mix">
					{trial ? (
						<span class="hint">{t("editor.correct_trial_hint")}</span>
					) : (
						<>
							{spot.of === "whites" && (last || !walking) && (
								<Slider label={t("editor.brightness")} text={percent(level / 255)} value={level} min={1} max={walking ? 128 : 255} step={1} onChange={relevel} />
							)}
							{spot.of === "colors" && !walking && (
								<div class="correct-from">
									<span>{t("editor.correct_wanted")}</span>
									<ColorPop
										active
										value={wanted}
										label={t("editor.correct_wanted")}
										onChange={(c) =>
											HEX.test(c) &&
											c !== "#000000" &&
											adjust({ colors: profile.colors.map((m, i) => (i === spot.at ? { from: c, to: m.to === m.from ? c : m.to } : m)) })
										}
									/>
								</div>
							)}
							<Mixer to={to} change={mix} />
						</>
					)}
					<div class="ambient-acts">
						<button type="button" class={`btn${before ? " on" : ""}`} aria-pressed={before} onClick={() => setBefore(!before)}>
							<Icon name="eye" size={16} />
							{t("editor.correct_before")}
						</button>
						{!trial && (
							<button type="button" class="btn ghost" disabled={to === wanted} onClick={() => mix(wanted)}>
								{t("editor.correct_reset")}
							</button>
						)}
						{!walking && !trial && profile[spot.of].length > (spot.of === "whites" ? 1 : 0) && (
							<button
								type="button"
								class="btn ghost danger"
								onClick={() => {
									balance.current = null;
									pick({ of: "whites", at: 0 });
									adjust({ [spot.of]: (profile[spot.of] as unknown[]).filter((_, i) => i !== spot.at) });
								}}>
								{t("editor.delete")}
							</button>
						)}
					</div>
				</div>
			</div>
			{!walking && (
				<>
					<div class="field">
						<span class="label">{t("editor.correct_trial")}</span>
						<span class="hint">{t("editor.correct_trial_help")}</span>
						<div class="correct-from">
							{TRIALS.map((c) => (
								<button
									type="button"
									key={c}
									class={`swatch${trial === c ? " on" : ""}`}
									style={{ background: c }}
									aria-label={c}
									aria-pressed={trial === c}
									onClick={() => setTrial(trial === c ? "" : c)}
								/>
							))}
							<ColorPop
								active={Boolean(trial) && !TRIALS.includes(trial)}
								value={trial}
								label={t("editor.other_color")}
								onChange={(c) => HEX.test(c) && setTrial(c)}
							/>
						</div>
					</div>
					<div class="field">
						<span class="label">{t("editor.correct_more")}</span>
						<Slider
							label={t("editor.correct_least")}
							text={percent(profile.least / 255)}
							value={profile.least}
							min={0}
							max={128}
							step={1}
							onChange={(v) => adjust({ least: Math.round(v) })}
						/>
						<span class="hint">{t("editor.correct_least_hint")}</span>
						<Slider
							label={t("editor.correct_reach")}
							text={percent(profile.reach)}
							value={profile.reach}
							min={0.05}
							max={1}
							step={0.05}
							onChange={(v) => adjust({ reach: Math.round(v * 20) / 20 })}
						/>
						<span class="hint">{t("editor.correct_reach_hint")}</span>
						<Slider
							label={t("editor.saturation")}
							text={percent(profile.vivid)}
							value={profile.vivid}
							min={0}
							max={2}
							step={0.05}
							onChange={(v) => adjust({ vivid: Math.round(v * 20) / 20 })}
						/>
						<Slider
							label={t("editor.correct_curve")}
							text={profile.curve.toLocaleString(locale())}
							value={profile.curve}
							min={0.3}
							max={3}
							step={0.05}
							onChange={(v) => adjust({ curve: Math.round(v * 20) / 20 })}
						/>
						<span class="hint">{t("editor.correct_curve_hint")}</span>
					</div>
				</>
			)}
			{(failed || error) && (
				<span class="hint warn" role="alert">
					{failed || error}
				</span>
			)}
		</Modal>
	);
}

export function CorrectionField({ field: f, value, set }: { field: Field; value: Corrections; set: (v: Corrections) => void }) {
	const [known, setKnown] = useState<Known | null>(null);
	const [error, setError] = useState("");
	const [open, setOpen] = useState<{ start: Profile; lamp?: Lamp; guide: boolean } | null>(null);
	const latest = useRef(value);
	latest.current = value;
	useEffect(() => {
		const stop = new AbortController();
		api<Known>("GET", "/p/lights/corrections", undefined, stop.signal)
			.then(setKnown)
			.catch((e: Error) => !stop.signal.aborted && setError(e.message));
		return () => stop.abort();
	}, []);
	const mine = value.profiles ?? [];
	const ready = known?.ready ?? [];
	const all = [...mine, ...ready];
	const lamps = known?.lights ?? [];
	const chosen = (lamp: Lamp) => {
		const id = value.lights?.[lamp.value] ?? lamp.own;
		return all.some((p) => p.id === id) ? id : "";
	};
	const put = (patch: Partial<Corrections>) => set((latest.current = { ...latest.current, ...patch }));
	const copy = (p: Profile) => ({ ...p, id: freshId(), name: t("editor.correct_copy", { name: p.name }) });
	const wearing = (id: string) => lamps.find((l) => chosen(l) === id && l.on);
	// A finished calibration works at once, without waiting for the settings to be saved.
	const save = async (p: Profile) => {
		const now = latest.current.profiles ?? [];
		const light = open?.guide && open.lamp?.value;
		put({
			profiles: now.some((x) => x.id === p.id) ? now.map((x) => (x.id === p.id ? p : x)) : [...now, p],
			...(light ? { lights: { ...latest.current.lights, [light]: p.id } } : {}),
		});
		const failed = await api("PUT", "/api/admin/plugin/lights", { config: { [f.key]: latest.current } }).then(
			() => "",
			(e: Error) => e.message
		);
		if (!failed) setOpen(null);
		return failed;
	};
	return (
		<div class="field correct" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			{f.help && <span class="hint">{f.help}</span>}
			{known && !lamps.length && <span class="hint">{t("editor.correct_no_lights")}</span>}
			{lamps.map((lamp) => (
				<div class="ambient-light" role="group" aria-label={lamp.label} key={lamp.value}>
					<header>
						<Icon name="lightbulb" size={18} />
						<strong>{lamp.label}</strong>
						<button
							type="button"
							class="btn"
							disabled={!lamp.on}
							title={lamp.on ? undefined : t("editor.correct_turn_on")}
							onClick={() =>
								setOpen({
									start: guided(
										t("editor.correct_name", { name: lamp.label }),
										all.find((p) => p.id === chosen(lamp))
									),
									lamp,
									guide: true,
								})
							}>
							<Icon name="palette" size={16} />
							{t("editor.correct_start")}
						</button>
					</header>
					<Select
						value={chosen(lamp)}
						label={t("editor.correct_profile")}
						options={[
							{ value: "", label: t("editor.correct_none") },
							...ready.map((p) => ({ value: p.id, label: p.name, group: t("editor.correct_ready") })),
							...mine.map((p) => ({ value: p.id, label: p.name, group: t("editor.correct_mine") })),
						]}
						onChange={(id) => put({ lights: { ...latest.current.lights, [lamp.value]: id } })}
					/>
				</div>
			))}
			{known && (
				<div class="correct-list">
					{all.map((p) => {
						const own = mine.includes(p);
						return (
							<div class="correct-row" key={p.id}>
								<span class="correct-looks" aria-hidden="true">
									{[...p.whites, ...p.colors].slice(0, 7).map((x, i) => (
										<i key={i} style={{ background: x.to }} />
									))}
								</span>
								<strong>{p.name}</strong>
								<button type="button" class="btn ghost" onClick={() => setOpen({ start: own ? p : copy(p), lamp: wearing(p.id), guide: false })}>
									{t(own ? "editor.correct_edit" : "editor.correct_edit_copy")}
								</button>
								{own && (
									<>
										<button
											type="button"
											class="mini"
											title={t("editor.duplicate")}
											aria-label={`${t("editor.duplicate")}, ${p.name}`}
											onClick={() => put({ profiles: [...mine, copy(p)] })}>
											<Icon name="copy" size={15} />
										</button>
										<button
											type="button"
											class="mini danger"
											title={t("editor.remove_name", { name: p.name })}
											aria-label={t("editor.remove_name", { name: p.name })}
											onClick={() =>
												put({
													profiles: mine.filter((x) => x.id !== p.id),
													lights: Object.fromEntries(Object.entries(latest.current.lights ?? {}).filter(([, id]) => id !== p.id)),
												})
											}>
											<Icon name="x" size={15} />
										</button>
									</>
								)}
							</div>
						);
					})}
				</div>
			)}
			{error && (
				<span class="hint warn" role="alert">
					{error}
				</span>
			)}
			{open && <Calibrate {...open} lamps={lamps.filter((l) => l.on)} onSave={save} onClose={() => setOpen(null)} />}
		</div>
	);
}
