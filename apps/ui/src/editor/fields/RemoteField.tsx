import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, enabledPlugins, plugins, type Field } from "../../core/store";
import { SoundManager } from "../extensions/SoundManager";
import { Select, type Option } from "../ui";
import type { Change, Values } from "./Fields";

const SEARCH_DELAY = 300;
const SEARCH_MIN = 2;

export function useRemote(field: Field, values: Values) {
	const searching = (field.url ?? "").includes("{query}");
	const min = field.min_chars ?? SEARCH_MIN;
	const wait = field.debounce ?? SEARCH_DELAY;
	const [typed, setTyped] = useState("");
	const [sent, setSent] = useState("");
	const [options, setOptions] = useState<Option[] | null>(null);
	const [error, setError] = useState("");
	const q = typed.trim();
	const owner = plugins.value.find((p) => field.url?.startsWith(`/p/${p.id}/`));
	const off = owner && !enabledPlugins.value.has(owner.id) ? t("automate.ext_off", { name: owner.name }) : undefined;
	const url =
		off || (searching && sent.length < min)
			? null
			: (field.url ?? "").replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(searching && key === "query" ? sent : (values[key] ?? "")));
	useEffect(() => {
		const timer = setTimeout(() => setSent(q), q ? wait : 0);
		return () => clearTimeout(timer);
	}, [q, wait]);
	useEffect(() => {
		setError("");
		if (url === null) return setOptions([]);
		const stop = new AbortController();
		setOptions(null);
		api<Option[]>("GET", url, undefined, stop.signal)
			.then((list) => stop.signal.aborted || setOptions(list))
			.catch((e) => {
				if (!stop.signal.aborted) {
					setOptions([]);
					setError(e.message);
				}
			});
		return () => stop.abort();
	}, [url]);
	const waiting = searching && q !== sent;
	const short = searching && q.length < min;
	const loading = !off && !short && (waiting || options === null);
	const blocked = [...(field.url ?? "").matchAll(/\{(\w+)\}/g)].some(([, key]) => key !== "query" && !values[key]);
	return {
		empty: off ?? (!searching && !loading && !(options ?? []).length ? t(blocked ? "editor.choose_above_first" : "editor.nothing_to_choose_yet") : undefined),
		options: waiting ? [] : (options ?? []),
		loading,
		searching,
		error,
		note: off || error || (short ? t("editor.type_to_search", { n: min }) : searching ? t("editor.nothing_matches_query", { query: q }) : undefined),
		onQuery: searching ? setTyped : undefined,
	};
}

export function RemoteField({ id, field, value, values, onChange }: { id: string; field: Field; value: string; values: Values; onChange: Change }) {
	const [manager, setManager] = useState(false);
	const [round, setRound] = useState(0);
	const sounds = field.url === "/p/soundboard/sounds";
	const remote = useRemote(round ? { ...field, url: `${field.url}${field.url?.includes("?") ? "&" : "?"}again=${round}` } : field, values);
	const labelKey = `${field.key}_label`;
	const kept = typeof values[labelKey] === "string" && values[labelKey] ? { value, label: values[labelKey] as string } : undefined;
	const pick = (v: string) => {
		const option = remote.options.find((o) => o.value === v);
		const label = option?.label ?? (v === value ? kept?.label : undefined);
		onChange({ [field.key]: v, ...option?.sets, ...(remote.searching ? { [labelKey]: label } : {}) });
	};
	return (
		<>
			<Select
				id={id}
				value={value}
				onChange={pick}
				options={remote.options}
				loading={remote.loading}
				search
				custom={field.custom}
				onQuery={remote.onQuery}
				note={remote.note}
				selected={kept}
				placeholder={(field.rescan && field.placeholder) || (remote.empty ?? t("editor.choose"))}
			/>
			{remote.error && <span class="hint">{remote.error}</span>}
			{field.rescan && (
				<button type="button" class="btn" disabled={remote.loading} onClick={() => setRound(round + 1)}>
					<Icon name="refresh" size={16} />
					{t(remote.loading ? "editor.devices_searching" : "settings.cast_search")}
				</button>
			)}
			{sounds && (
				<button type="button" class="btn" onClick={() => setManager(true)}>
					<Icon name="music" size={16} />
					{t("sounds.manage")}
				</button>
			)}
			{manager && (
				<SoundManager
					onClose={() => {
						setManager(false);
						setRound(round + 1);
					}}
				/>
			)}
		</>
	);
}

export function RemoteList({ field, value, values, set }: { field: Field; value: Option[]; values: Values; set: (v: Option[]) => void }) {
	const remote = useRemote(field, values);
	const free = remote.options.filter((o) => !value.some((v) => v.value === o.value));
	return (
		<>
			{value.length > 0 && (
				<span class="chips">
					{value.map((v) => (
						<button
							type="button"
							key={v.value}
							class="chip on"
							aria-label={t("editor.remove_name", { name: v.label })}
							onClick={() => set(value.filter((x) => x.value !== v.value))}>
							{v.label}
							{v.group && <span class="chip-sub">{v.group}</span>} <Icon name="x" size={12} />
						</button>
					))}
				</span>
			)}
			<Select
				value=""
				adder
				search
				custom={field.custom}
				options={free}
				loading={remote.loading}
				onQuery={remote.onQuery}
				note={remote.note}
				placeholder={remote.empty ?? t("editor.add")}
				onChange={(id) => {
					const o = free.find((x) => x.value === id) ?? (field.custom && id && !value.some((v) => v.value === id) ? { value: id, label: id } : undefined);
					if (o) set([...value, { value: o.value, label: o.label, ...(o.group ? { group: o.group } : {}) }]);
				}}
			/>
			{remote.error && <span class="hint">{remote.error}</span>}
		</>
	);
}
