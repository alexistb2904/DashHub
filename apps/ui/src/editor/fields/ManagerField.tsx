import { useEffect, useId, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, type Field } from "../../core/store";
import { Fields } from "./Fields";
import { Modal } from "../ui";

type Act = { do: string; label: string; icon: string; danger?: boolean; main?: boolean };
type Item = { id: string; label: string; detail?: string; icon?: string; online?: boolean; status?: string; warn?: boolean; actions?: Act[] };
type Found = { id: string; label: string; detail?: string; icon?: string; do: string };
type Step = { busy?: boolean; done?: boolean; title?: string; text?: string; error?: string | null; submit?: string | null; fields?: Field[]; values?: Record<string, any> };
type Data = { items: Item[]; found?: Found[]; found_title?: string; add?: string | null; empty?: string; scanning?: boolean; scanned?: boolean; step?: Step | null };

const POLL = 1000;
const IDLE = 5000;
const ask = (url: string, query: string) => `${url}${url.includes("?") ? "&" : "?"}${query}`;

// A list the owner adds to, edits and removes from. The extension writes every text and every step, see apps/server/dashhub/toolkit/manager.py.
export function ManagerField({ field: f }: { field: Field }) {
	const head = `mg-${useId().replace(/[^a-z0-9]/gi, "")}`;
	const url = f.url ?? "";
	const [data, setData] = useState<Data | null>(null);
	const [error, setError] = useState("");
	const [step, setStep] = useState<Step | null>(null);
	const [values, setValues] = useState<Record<string, any>>({});
	const [sure, setSure] = useState("");
	const [said, setSaid] = useState("");
	const asked = useRef("");
	const open = useRef(false);

	const take = (out: Partial<Data>) => {
		if (out.items) setData(out as Data);
		setError("");
		const next = out.step ?? null;
		if (next?.done) {
			// What went wrong stays in the window, what went well only closes it.
			open.current = Boolean(next.error);
			setSaid(next.error ? "" : (next.text ?? ""));
			return setStep(next.error ? next : null);
		}
		open.current = Boolean(next);
		setStep(next);
		const key = next?.fields?.length ? JSON.stringify([next.title, next.fields.map((x) => x.key), next.values, next.error]) : "";
		if (key && key !== asked.current) setValues({ ...Object.fromEntries(next!.fields!.map((x) => [x.key, x.default])), ...next!.values });
		asked.current = key;
	};
	const post = (body: Record<string, unknown>) =>
		api<Data>("POST", url, body)
			.then(take)
			.catch((e: Error) => {
				if (open.current) setStep({ done: true, title: step?.title, error: e.message });
				else setError(e.message);
			});
	const start = (what: string, id = "") => {
		setSure("");
		setSaid("");
		void post({ do: what, id });
	};
	const load = (refresh = false) =>
		api<Data>("GET", refresh ? ask(url, "refresh=1") : url)
			.then((out) => !open.current && take(out))
			.catch((e: Error) => setError(e.message));

	useEffect(() => {
		void load();
		return () => {
			if (open.current) void api("POST", url, { do: "cancel" }).catch(() => {});
		};
	}, [url]);
	useEffect(() => {
		if (step && !step.busy) return;
		const timer = window.setTimeout(
			() =>
				step
					? api<Data>("GET", ask(url, "step=1"))
							.then((out) => open.current && take(out))
							.catch((e: Error) => setStep({ done: true, title: step.title, error: e.message }))
					: load(),
			step || data?.scanning ? POLL : IDLE
		);
		return () => clearTimeout(timer);
	}, [data, step, error]);

	const close = () => {
		const running = open.current && !step?.done;
		open.current = false;
		asked.current = "";
		setStep(null);
		if (running) void post({ do: "cancel" });
		else void load();
	};
	const answer = () => {
		asked.current = "";
		void post({ do: "answer", values });
	};
	const items = data?.items ?? [];
	const found = data?.found ?? [];
	return (
		<section class="field detect manager" aria-labelledby={head}>
			<div class="detect-head">
				<span class="label" id={head}>
					{f.label}
				</span>
				<span class="detect-status" aria-live="polite">
					{data?.scanning ? t("editor.devices_searching") : said}
				</span>
				{data?.scanned !== undefined && (
					<button type="button" class="btn ghost" aria-disabled={data.scanning} onClick={() => data.scanning || void load(true)}>
						<span class={data.scanning ? "detect-spin" : undefined}>
							<Icon name="refresh" size={14} />
						</span>
						{t("editor.devices_refresh")}
					</button>
				)}
				{data?.add && (
					<button type="button" class="btn small primary manager-add" onClick={() => start("add")}>
						<Icon name="plus" size={14} />
						{data.add}
					</button>
				)}
			</div>
			{error && (
				<span class="hint warn field-error" role="alert">
					<Icon name="alert" size={14} />
					{error}
				</span>
			)}
			{!data && !error && <span class="hint">{t("editor.loading")}</span>}
			{items.length > 0 && (
				<ul class="detect-list">
					{items.map((d) => (
						<li key={d.id} class={`detect-row manager-row${d.online === false ? " off" : ""}`}>
							<span class="detect-icon">
								<Icon name={d.icon || "devices"} size={18} />
							</span>
							<span class="detect-main">
								<span class="detect-name">
									{d.online !== undefined && <span class={`dot${d.online ? " on" : ""}`} aria-hidden="true" />}
									<span>{d.label}</span>
									{d.online !== undefined && <span class="sr">{t(d.online ? "editor.devices_online" : "editor.devices_offline")}</span>}
								</span>
								{(d.status || d.detail) && <span class={`manager-sub${d.warn ? " warn" : ""}`}>{[d.detail, d.status].filter(Boolean).join(" · ")}</span>}
							</span>
							<span class="manager-keys">
								{sure === d.id ? (
									<>
										{d
											.actions!.filter((a) => a.danger)
											.map((a) => (
												<button key={a.do} type="button" class="btn small danger" onClick={() => start(a.do, d.id)}>
													{a.label}
												</button>
											))}
										<button type="button" class="btn small" onClick={() => setSure("")}>
											{t("hosting.cancel")}
										</button>
									</>
								) : (
									(d.actions ?? []).map((a) =>
										a.main ? (
											<button key={a.do} type="button" class="btn small primary" onClick={() => start(a.do, d.id)}>
												{a.label}
											</button>
										) : (
											<button
												key={a.do}
												type="button"
												class="mini"
												title={a.label}
												aria-label={`${a.label}, ${d.label}`}
												onClick={() => (a.danger ? setSure(d.id) : start(a.do, d.id))}>
												<Icon name={a.icon} size={15} />
											</button>
										)
									)
								)}
							</span>
						</li>
					))}
				</ul>
			)}
			{found.length > 0 && (
				<>
					<span class="hint">{data?.found_title ?? t("editor.manager_found")}</span>
					<ul class="detect-list">
						{found.map((d) => (
							<li key={d.id} class="detect-row manager-row">
								<span class="detect-icon">
									<Icon name={d.icon || "devices"} size={18} />
								</span>
								<span class="detect-main">
									<span class="detect-name">
										<span>{d.label}</span>
									</span>
									{d.detail && <span class="manager-sub">{d.detail}</span>}
								</span>
								<span class="manager-keys">
									<button type="button" class="btn small" aria-label={`${t("editor.add")}, ${d.label}`} onClick={() => start(d.do, d.id)}>
										{t("editor.add")}
									</button>
								</span>
							</li>
						))}
					</ul>
				</>
			)}
			{data && !items.length && !found.length && !data.scanning && data.empty && (
				<div class="detect-empty">
					<Icon name="info" size={18} />
					<p>{data.empty}</p>
				</div>
			)}
			{f.help && <span class="hint">{f.help}</span>}
			{step && (
				<Modal
					title={step.title || f.label}
					onClose={close}
					class="manager-modal"
					footer={
						step.done ? (
							<button type="button" class="btn" onClick={close}>
								{t("hub.close")}
							</button>
						) : (
							<>
								<button type="button" class="btn" onClick={close}>
									{t("hosting.cancel")}
								</button>
								{!step.busy && (
									<button type="submit" class="btn primary" form={`${head}-form`}>
										{step.submit || t("editor.save")}
									</button>
								)}
							</>
						)
					}>
					<form
						id={`${head}-form`}
						class="manager-form"
						onSubmit={(e) => {
							e.preventDefault();
							if (!step.busy && !step.done) answer();
						}}>
						{step.busy && (
							<p class="manager-wait" role="status">
								<span class="detect-spin">
									<Icon name="refresh" size={18} />
								</span>
								{step.text || t("editor.loading")}
							</p>
						)}
						{!step.busy && step.text && <p class="manager-text">{step.text}</p>}
						{step.error && (
							<span class="hint warn field-error" role="alert">
								<Icon name="alert" size={14} />
								{step.error}
							</span>
						)}
						{!step.busy && !step.done && !!step.fields?.length && (
							<Fields fields={step.fields} values={values} onChange={(patch) => setValues((v) => ({ ...v, ...patch }))} />
						)}
					</form>
				</Modal>
			)}
		</section>
	);
}
