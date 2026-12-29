import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { actionMeta, api, say, type Action } from "../../core/store";
import { buttonName } from "../fields/KeysField";
import { Duration } from "../fields/time";
import { summarize } from "./Logic";
import { LOOPBACK, onServer } from "../machines";
import { toActions, withPauses, type Pace, type Step } from "./macro";
import { Switch } from "../ui";

type Reading = { on: boolean; failed: boolean; full: boolean; steps: Step[] };

export const canRecord = () => LOOPBACK && !onServer();

function useRecording() {
	const [now, setNow] = useState<Reading | null>(null);
	const on = !!now?.on;
	const live = useRef(on);
	live.current = on;
	useEffect(() => {
		if (!on) return;
		const id = setInterval(() => void api<Reading>("GET", "/api/admin/record").then(setNow, () => {}), 300);
		return () => clearInterval(id);
	}, [on]);
	// The server leaves out the click or the key that pressed Stop, so it has to know which one it was.
	const stop = (e?: MouseEvent) => api<Reading>("POST", "/api/admin/record/stop", { pressed: e && (e.detail ? "click" : "key") }).then(setNow, (e) => say(e.message));
	useEffect(() => () => void (live.current && stop()), []);
	return { now, on, stop, start: (options: object) => api<Reading>("POST", "/api/admin/record", options).then(setNow, (e) => say(e.message)), clear: () => setNow(null) };
}

const stepText = (s: Step) => [...s.held, s.button ? buttonName(s.button) : s.key].join(" + ");

/** A pause of the recording. A click turns it into a number to type. */
function Pause({ seconds, onChange }: { seconds: number; onChange: (seconds: number) => void }) {
	const [open, setOpen] = useState(false);
	const text = summarize({ do: "flow.delay", ms: seconds * 1000 });
	if (!open)
		return (
			<button type="button" class="chip rec-wait" title={t("automate.rec_click_pause")} onClick={() => setOpen(true)}>
				<Icon name="clock" size={14} />
				{text}
			</button>
		);
	return (
		<span class="chip rec-wait on">
			<Icon name="clock" size={14} />
			<input
				autofocus
				type="text"
				inputMode="decimal"
				defaultValue={text.replace(/\s*s$/, "")}
				aria-label={`${t("automate.rec_click_pause")} (${t("automate.seconds")})`}
				onFocus={(e) => e.currentTarget.select()}
				onInput={(e) => onChange(Math.min(300, Math.max(0, Number(e.currentTarget.value.replace(",", ".")) || 0)))}
				onKeyDown={(e) => e.key === "Enter" && setOpen(false)}
				onBlur={() => setOpen(false)}
			/>
			s
		</span>
	);
}

export function Recorder({ onAdd, onClose }: { onAdd: (actions: Action[]) => void; onClose: () => void }) {
	const rec = useRecording();
	const [clicks, setClicks] = useState(true);
	const [places, setPlaces] = useState(true);
	const [count, setCount] = useState(0);
	const [pace, setPace] = useState<Pace>("mine");
	const [gap, setGap] = useState(0.2);
	const [changed, setChanged] = useState<Record<number, number>>({});
	useEffect(() => {
		if (!count) return;
		const id = setTimeout(() => (count > 1 ? setCount(count - 1) : void rec.start({ clicks, places }).then(() => setCount(0))), 1000);
		return () => clearTimeout(id);
	}, [count]);
	const again = () => {
		rec.clear();
		setChanged({});
		setCount(3);
	};
	const close = (
		<button type="button" class="btn ghost" onClick={onClose}>
			{t("profiles.cancel")}
		</button>
	);
	const steps = rec.now?.steps ?? [];
	let body;
	if (count) {
		body = (
			<>
				<p class="rec-count" role="status">
					<strong>{count}</strong>
					{t("automate.rec_get_ready")}
				</p>
				<div class="row">{close}</div>
			</>
		);
	} else if (rec.on) {
		body = (
			<>
				<p class="rec-live" role="status">
					<span class="dot bad rec-dot" />
					<strong>{t("automate.rec_recording")}</strong>
					<span class="hint">{t("automate.rec_stop_hint")}</span>
				</p>
				<div class="rec-steps">
					{steps.slice(-8).map((s) => (
						<span key={s.at} class="keycap">
							{stepText(s)}
						</span>
					))}
				</div>
				<div class="row">
					<button type="button" class="btn primary" onClick={(e) => void rec.stop(e)}>
						<Icon name="stop" size={14} />
						{t("automate.stop")}
					</button>
				</div>
			</>
		);
	} else if (rec.now) {
		const actions = toActions(steps, pace, gap);
		const lost = places && steps.some((s) => s.button && s.x === undefined);
		body = (
			<>
				{actions.length ? (
					<>
						<div class="field">
							<span class="label">{t("automate.rec_waits")}</span>
							<div class="segmented" role="radiogroup" aria-label={t("automate.rec_waits")}>
								{(["mine", "same", "none"] as const).map((p) => (
									<button type="button" key={p} role="radio" aria-checked={pace === p} class={pace === p ? "on" : ""} onClick={() => (setPace(p), setChanged({}))}>
										{t(`automate.rec_pace_${p}`)}
									</button>
								))}
							</div>
							{pace === "same" && <Duration value={gap} max={10} label={t("automate.rec_waits")} onChange={(s) => (setGap(s), setChanged({}))} />}
							{pace !== "none" && <span class="hint">{t("automate.rec_click_pause")}</span>}
						</div>
						<ol class="rec-steps" aria-label={t("automate.rec_result")}>
							{actions.map((a, i) =>
								a.do === "flow.delay" ? (
									<li key={`${pace}-${i}`}>
										<Pause seconds={changed[i] ?? a.ms / 1000} onChange={(s) => setChanged({ ...changed, [i]: s })} />
									</li>
								) : (
									<li key={i} class="chip static">
										<Icon name={actionMeta.value.get(a.do)?.icon ?? "bolt"} size={14} />
										{summarize(a)}
									</li>
								)
							)}
						</ol>
						{lost && <span class="hint warn">{t("automate.rec_no_place")}</span>}
						{rec.now.full && <span class="hint warn">{t("automate.rec_full")}</span>}
					</>
				) : (
					<p class="hint warn" role="status">
						{t(rec.now.failed ? "automate.run_input_unavailable" : "automate.rec_nothing")}
					</p>
				)}
				<div class="row">
					{actions.length > 0 && (
						<button type="button" class="btn primary" onClick={() => onAdd(withPauses(actions, changed))}>
							<Icon name="check" size={14} />
							{t("automate.rec_add")}
						</button>
					)}
					<button type="button" class="btn" onClick={again}>
						<Icon name="refresh" size={14} />
						{t("automate.rec_again")}
					</button>
					{close}
				</div>
			</>
		);
	} else {
		body = (
			<>
				<p class="hint">{t("automate.rec_intro")}</p>
				<div class="field inline">
					<span class="label">{t("automate.rec_clicks")}</span>
					<Switch checked={clicks} label={t("automate.rec_clicks")} onChange={setClicks} />
				</div>
				{clicks && (
					<div class="field inline">
						<span class="label">{t("automate.rec_places")}</span>
						<Switch checked={places} label={t("automate.rec_places")} onChange={setPlaces} />
					</div>
				)}
				<span class="hint">{t("automate.rec_privacy")}</span>
				<div class="row">
					<button type="button" class="btn primary" onClick={() => setCount(3)}>
						<Icon name="record" size={14} />
						{t("automate.rec_start")}
					</button>
					{close}
				</div>
			</>
		);
	}
	return (
		<section class={`rec${rec.on ? " on" : ""}`} aria-label={t("automate.rec_title")}>
			<h4>
				<Icon name="record" size={16} />
				{t("automate.rec_title")}
			</h4>
			{body}
		</section>
	);
}

type Spot = { x: number; y: number };

export function SpotField({ value, set }: { value?: Spot; set: (v?: Spot) => void }) {
	const rec = useRecording();
	const click = rec.now?.steps.find((s) => s.button);
	useEffect(() => {
		if (!click || !rec.on) return;
		void rec.stop();
		if (click.x === undefined) say(t("automate.rec_no_place"));
		else set({ x: click.x, y: click.y! });
	}, [!!click]);
	const axis = (key: keyof Spot) => (
		<label class="act-inline">
			<span>{key.toUpperCase()}</span>
			<input type="number" value={value![key]} onInput={(e) => set({ ...value!, [key]: Math.round(Number(e.currentTarget.value)) || 0 })} />
		</label>
	);
	return (
		<div class="spot">
			{value ? (
				<>
					{axis("x")}
					{axis("y")}
					<button type="button" class="mini" aria-label={t("automate.spot_clear")} title={t("automate.spot_clear")} onClick={() => set(undefined)}>
						<Icon name="x" size={14} />
					</button>
				</>
			) : (
				<span class="hint">{t("automate.spot_mouse")}</span>
			)}
			{canRecord() ? (
				<button type="button" class={`btn small${rec.on ? " primary" : ""}`} aria-pressed={rec.on} onClick={(e) => void (rec.on ? rec.stop(e) : rec.start({ clicks: true, places: true }))}>
					<Icon name="target" size={14} />
					{t(rec.on ? "automate.spot_waiting" : "automate.spot_point")}
				</button>
			) : (
				!value && (
					<button type="button" class="btn small" onClick={() => set({ x: 0, y: 0 })}>
						<Icon name="target" size={14} />
						{t("automate.spot_type")}
					</button>
				)
			)}
		</div>
	);
}
