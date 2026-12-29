import { useEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say } from "../../core/store";
import { format } from "../../widgets/charts";
import { Fields } from "../fields/Fields";
import { Select } from "../controls/ui";

const PERIODS = ["day", "week", "month", "year"] as const;
type Period = (typeof PERIODS)[number];
type Row = { label: string; value: number };
type Report = {
	screen: number;
	coding: number;
	gaming: number;
	ai_assistance: number | null;
	away: number;
	unknown: number | null;
	ai_added: number;
	ai_removed: number;
	ai_unmeasured: number;
	day_bounds?: {
		arrival: number | null;
		departure: number | null;
		breaks: number;
		break_seconds: number;
	} | null;
	paused?: number;
	projects?: Row[];
	backend?: string;
	idle_available?: boolean;
	current?: { status?: string };
	applications?: Row[];
};
type Scope = {
	before?: string;
	app?: string;
	project?: string;
	category?: string;
};

const clock = (seconds: number) =>
	new Date(seconds * 1000).toLocaleTimeString(locale(), {
		hour: "2-digit",
		minute: "2-digit",
	});
const whole = (n: number) => n.toLocaleString(locale());

function Facts({ items }: { items: [string, string][] }) {
	return (
		<dl class="mk-facts">
			{items.map(([name, value]) => (
				<div key={name}>
					<dt>{name}</dt>
					<dd>{value}</dd>
				</div>
			))}
		</dl>
	);
}

type Excluded = { kind: "app" | "project"; name: string; erase?: boolean };
type NamesProps = {
	title: string;
	kind: Excluded["kind"];
	rows: Row[];
	excluded: Excluded | null;
	onExclude: (item: Excluded, on: boolean) => void;
	onErase: (item: Excluded) => void;
	onAsk: (item: Excluded) => void;
};

function Names({ title, kind, rows, excluded, onExclude, onErase, onAsk }: NamesProps) {
	const done = excluded?.kind === kind ? excluded : null;
	const undo = useRef<HTMLButtonElement>(null);
	useEffect(() => undo.current?.focus(), [done?.name]);
	return (
		<>
			<h5>{title}</h5>
			<ul class="import-review act-apps" aria-label={title}>
				{rows.map(({ label, value }) =>
					done?.name === label ? (
						<li key={label}>
							<span id={`act-done-${kind}`} class={done.erase ? "warn" : ""}>
								{t(done.erase ? "activity.erase_confirm" : "activity.excluded_done", { name: label })}
							</span>
							<span class="act-time" />
							{/* Cancel takes the place of the button that was just pressed, so a second press by mistake erases nothing. */}
							{done.erase ? (
								<>
									<button type="button" class="btn small" aria-describedby={`act-done-${kind}`} onClick={() => onAsk({ ...done, erase: false })}>
										{t("profiles.cancel")}
									</button>
									<button type="button" class="btn small danger" aria-describedby={`act-done-${kind}`} onClick={() => onErase(done)}>
										{t("activity.erase_history")}
									</button>
								</>
							) : (
								<>
									<button type="button" class="btn small" onClick={() => onAsk({ ...done, erase: true })}>
										{t("activity.erase_too")}
									</button>
									<button ref={undo} type="button" class="btn small" aria-describedby={`act-done-${kind}`} onClick={() => onExclude(done, false)}>
										{t("activity.undo")}
									</button>
								</>
							)}
						</li>
					) : (
						<li key={label}>
							<span>{label}</span>
							<span class="act-time">{format(value, "minutes")}</span>
							<button
								type="button"
								class="btn small"
								aria-label={t("activity.exclude_name", { name: label })}
								onClick={() => onExclude({ kind, name: label }, true)}
							>
								{t("activity.exclude_this")}
							</button>
						</li>
					)
				)}
			</ul>
		</>
	);
}

export function ActivityHistory() {
	const [period, setPeriod] = useState<Period>("day");
	const [revision, setRevision] = useState(0);
	const [report, setReport] = useState<Report | null>(null);
	const [error, setError] = useState(false);
	const [showDelete, setShowDelete] = useState(false);
	const [ask, setAsk] = useState<Scope | "all" | null>(null);
	const [scope, setScope] = useState<Scope>({});
	const [busy, setBusy] = useState(false);
	const [excluded, setExcluded] = useState<Excluded | null>(null);
	useEffect(() => {
		const controller = new AbortController();
		setError(false);
		void api<Report>("GET", `/p/activity/metrics?period=${period}&limit=5`, undefined, controller.signal)
			.then(setReport)
			.catch(() => {
				if (!controller.signal.aborted) setError(true);
			});
		return () => controller.abort();
	}, [period, revision]);

	const erase = async () => {
		if (!ask) return;
		try {
			setBusy(true);
			await api("POST", "/p/activity/delete", ask === "all" ? { all: true } : ask);
			setRevision((n) => n + 1);
			setAsk(null);
			setScope({});
			setShowDelete(false);
			say(t("activity.delete_done"));
		} catch {
			say(t("activity.operation_failed"));
		} finally {
			setBusy(false);
		}
	};

	const change = async (work: () => Promise<unknown>) => {
		try {
			await work();
			setRevision((n) => n + 1);
			return true;
		} catch {
			say(t("activity.operation_failed"));
			return false;
		}
	};
	const track = (action: object) =>
		void change(async () => {
			const out = await api<{ errors?: string[] }>("POST", "/api/admin/run", { actions: [action] });
			if (out.errors?.length) throw new Error(out.errors[0]);
		});
	const exclude = async ({ kind, name }: Excluded, on: boolean) => {
		if (
			await change(() =>
				api("POST", "/p/activity/exclude", {
					value: `${kind}:${name}`,
					label: name,
					on,
				})
			)
		)
			setExcluded(on ? { kind, name } : null);
	};
	const forget = async ({ kind, name }: Excluded) => {
		if (!(await change(() => api("POST", "/p/activity/delete", { [kind]: name })))) return;
		setExcluded(null);
		say(t("activity.delete_done"));
	};
	const lists = {
		excluded,
		onAsk: setExcluded,
		onExclude: (item: Excluded, on: boolean) => void exclude(item, on),
		onErase: (item: Excluded) => void forget(item),
	};

	const named = Object.fromEntries(
		Object.entries(scope)
			.map(([k, v]) => [k, String(v ?? "").trim()])
			.filter(([, v]) => !!v)
	);
	return (
		<section aria-label={t("activity.details")}>
			<div class="act-head">
				<h4>{t("activity.details")}</h4>
				<Select
					value={period}
					label={t("activity.period")}
					onChange={(v) => setPeriod(v as Period)}
					options={PERIODS.map((p) => ({
						value: p,
						label: t(`activity.period_${p}`),
					}))}
				/>
			</div>
			{error ? (
				<p class="hint warn" role="status">
					{t("activity.unavailable_hint")}
				</p>
			) : report ? (
				<>
					{report.current?.status === "unavailable" && (
						<p class="hint warn">{t(report.backend === "gnome" ? "activity.gnome_hint" : "activity.platform_hint")}</p>
					)}
					<div class="act-head">
						<span class="hint">
							{report.paused
								? t("activity.paused_for", {
										time: format(report.paused, "minutes"),
									})
								: t("activity.tracking_on")}
						</span>
						<button type="button" class="btn small" onClick={() => track(report.paused ? { do: "activity.resume" } : { do: "activity.pause", minutes: 60 })}>
							<Icon name={report.paused ? "play" : "pause"} size={14} />
							{t(report.paused ? "activity.resume_now" : "activity.pause_hour")}
						</button>
					</div>
					<Facts
						items={[
							[t("activity.at_pc"), format(report.screen, "minutes")],
							[t("activity.away"), report.idle_available === false ? "–" : format(report.away, "minutes")],
							[t("activity.untracked"), format(report.unknown ?? 0, "minutes")],
						]}
					/>
					{report.day_bounds && (
						<p class="hint">
							{[
								report.day_bounds.arrival &&
									t("activity.arrived_at", {
										time: clock(report.day_bounds.arrival),
									}),
								report.day_bounds.departure &&
									t("activity.left_at", {
										time: clock(report.day_bounds.departure),
									}),
								t("activity.breaks_count", {
									n: report.day_bounds.breaks,
									time: format(report.day_bounds.break_seconds, "minutes"),
								}),
							]
								.filter(Boolean)
								.join(", ")}
						</p>
					)}
					<Facts
						items={[
							[t("activity.coding"), format(report.coding, "minutes")],
							[t("activity.gaming"), format(report.gaming, "minutes")],
							[t("activity.ai_lines"), `+${whole(report.ai_added)} −${whole(report.ai_removed)}`],
						]}
					/>
					{report.ai_unmeasured > 0 && (
						<p class="hint">
							{t("activity.unmeasured_hint", {
								n: whole(report.ai_unmeasured),
							})}
						</p>
					)}
					{report.unknown !== null && report.unknown >= 60 && <p class="hint">{t("activity.untracked_hint")}</p>}
					{report.applications?.length ? (
						<Names title={t("activity.applications")} kind="app" rows={report.applications} {...lists} />
					) : (
						<p class="hint">{t("activity.empty_hint")}</p>
					)}
					{!!report.projects?.length && <Names title={t("activity.projects")} kind="project" rows={report.projects} {...lists} />}
				</>
			) : (
				<p class="hint" role="status">
					{t("activity.loading")}
				</p>
			)}
			<details class="advanced">
				<summary>
					{t("activity.manage")}
					<Icon name="chevron-down" size={14} />
				</summary>
				<div class="act-manage">
					<p class="hint">{t("activity.details_hint")}</p>
					<div class="row wrap">
						<a class="btn small" href="/p/activity/export?format=csv" download>
							<Icon name="download" size={14} />
							{t("activity.export_csv")}
						</a>
						<a class="btn small" href="/p/activity/export?format=json" download>
							<Icon name="download" size={14} />
							{t("activity.export_json")}
						</a>
					</div>
					{!ask && (
						<div class="row wrap">
							<button type="button" class="btn small" onClick={() => setShowDelete(!showDelete)} aria-expanded={showDelete}>
								{t("activity.delete_select")}
							</button>
							<button type="button" class="btn small danger" onClick={() => setAsk("all")}>
								{t("activity.delete_all")}
							</button>
						</div>
					)}
					{showDelete && !ask && (
						<div class="prof-sub">
							<div class="field inline">
								<label class="label" for="activity-delete-date">
									{t("activity.delete_before")}
								</label>
								<input
									id="activity-delete-date"
									type="date"
									onInput={(e) => setScope({ ...scope, before: e.currentTarget.value })}
									value={scope.before ?? ""}
								/>
							</div>
							<Fields
								fields={["app", "category", "project"].map((key) => ({
									key,
									label: t(`activity.filter_${key}`),
									kind: "remote",
									url: `/p/activity/labels?dimension=${key}`,
									custom: true,
								}))}
								values={scope}
								onChange={(patch) => setScope({ ...scope, ...patch })}
							/>
							<button type="button" class="btn small danger" disabled={!Object.keys(named).length} onClick={() => setAsk(named)}>
								{t("activity.delete_selected")}
							</button>
						</div>
					)}
					{ask && (
						<div class="prof-sub">
							<p class="hint warn" role="alert">
								{t(ask === "all" ? "activity.delete_all_confirm" : "activity.delete_selected_confirm")}
							</p>
							<div class="row">
								<button type="button" class="btn small" disabled={busy} onClick={() => setAsk(null)}>
									{t("profiles.cancel")}
								</button>
								<button type="button" class="btn small danger" disabled={busy} onClick={() => void erase()}>
									{t("editor.confirm")}
								</button>
							</div>
						</div>
					)}
				</div>
			</details>
		</section>
	);
}
