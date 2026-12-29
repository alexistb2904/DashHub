import { useId, useState } from "react";
import { MAX_DEPENDENCIES, type Dependency } from "../../dependencies";
import { Icon } from "../ui/Icon";
import { t } from "../../i18n";

type Option = { slug: string; title: string; logo: string | null; summary: string };

function Mark({ option }: { option?: Option }) {
	if (option?.logo) return <img className="dep-mark" src={option.logo} alt="" width="32" height="32" loading="lazy" referrerPolicy="no-referrer" />;
	return (
		<span className="dep-mark" aria-hidden="true">
			{option ? option.title.trim()[0]?.toUpperCase() : <Icon name="puzzle" size={16} />}
		</span>
	);
}

/** The extensions and apps a listing needs. Kept as JSON in a hidden field. */
export function DependencyField({ initial, options, describedBy, invalid }: { initial: Dependency[]; options: Option[]; describedBy?: string; invalid?: boolean }) {
	const [list, setList] = useState(initial);
	const [tab, setTab] = useState<"extension" | "app">("extension");
	const [q, setQ] = useState("");
	const [open, setOpen] = useState(false);
	const [active, setActive] = useState(0);
	const [name, setName] = useState("");
	const [url, setUrl] = useState("");
	const [error, setError] = useState("");
	const id = useId();
	const full = list.length >= MAX_DEPENDENCIES;
	const find = (slug: string) => options.find((o) => o.slug === slug);
	const term = q.trim().toLowerCase();
	const matches = options
		.filter((o) => !list.some((d) => d.kind === "extension" && d.slug === o.slug))
		.filter((o) => !term || o.title.toLowerCase().includes(term) || o.slug.includes(term))
		.slice(0, 6);

	const push = (dep: Dependency) => {
		if (full) return setError(t("store.up_to", MAX_DEPENDENCIES));
		setList((l) => [...l, dep]);
		setError("");
	};

	const pick = (o: Option) => {
		push({ kind: "extension", slug: o.slug });
		setQ("");
		setActive(0);
	};

	const addApp = () => {
		const n = name.trim();
		const u = url.trim();
		if (n.length < 2 || n.length > 60) return setError(t("store.give_the_app_a_name_of"));
		if (!/^https:\/\/[^\s/]+\.[^\s]+$/.test(u)) return setError(t("store.the_apps_link_starts_with_https"));
		push({ kind: "app", name: n, url: u });
		setName("");
		setUrl("");
	};

	const keys = (e: React.KeyboardEvent) => {
		if (e.key === "ArrowDown" || e.key === "ArrowUp") {
			e.preventDefault();
			setOpen(true);
			setActive((a) => (matches.length ? (a + (e.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length : 0));
		} else if (e.key === "Enter") {
			e.preventDefault();
			if (open && matches[active]) pick(matches[active]);
			else if (term) setError(t("store.pick_an_extension_from_the_list"));
		} else if (e.key === "Escape") setOpen(false);
	};

	const enter = (e: React.KeyboardEvent) => {
		if (e.key === "Enter") {
			e.preventDefault();
			addApp();
		}
	};

	return (
		<div className="depfield" aria-invalid={invalid || undefined}>
			<input type="hidden" name="dependencies" value={JSON.stringify(list)} />
			{list.length > 0 && (
				<ul className="deps" aria-describedby={describedBy}>
					{list.map((d, i) => {
						const o = d.kind === "extension" ? find(d.slug) : undefined;
						const label = d.kind === "extension" ? (o?.title ?? d.slug) : d.name;
						return (
							<li key={d.kind === "extension" ? d.slug : `${d.name}-${i}`}>
								{d.kind === "extension" ? (
									<Mark option={o} />
								) : (
									<span className="dep-mark app" aria-hidden="true">
										<Icon name="external" size={16} />
									</span>
								)}
								<span className="what">
									{label}
									<small>{d.kind === "extension" ? t("store.extension_and_name", d.slug) : t("store.app_and_name", d.url.replace(/^https:\/\//, ""))}</small>
								</span>
								<button type="button" className="icon-btn" onClick={() => setList((l) => l.filter((_, j) => j !== i))} aria-label={t("store.remove_name", label)}>
									<Icon name="close" size={16} />
								</button>
							</li>
						);
					})}
				</ul>
			)}
			{!full && (
				<div className="dep-add">
					<div className="seg" role="tablist" aria-label={t("store.what_to_add")}>
						{(["extension", "app"] as const).map((kind) => (
							<button key={kind} type="button" role="tab" aria-selected={tab === kind} onClick={() => (setTab(kind), setError(""))}>
								<Icon name={kind === "extension" ? "puzzle" : "external"} size={16} />
								{kind === "extension" ? t("store.an_extension") : t("store.an_app")}
							</button>
						))}
					</div>
					{tab === "extension" ? (
						<div className="combo">
							<Icon name="search" size={18} />
							<label className="sr" htmlFor={`${id}-q`}>
								{t("store.search_the_extensions")}
							</label>
							<input
								id={`${id}-q`}
								type="text"
								role="combobox"
								aria-expanded={open && matches.length > 0}
								aria-controls={`${id}-list`}
								aria-activedescendant={open && matches[active] ? `${id}-${matches[active].slug}` : undefined}
								aria-autocomplete="list"
								value={q}
								onChange={(e) => (setQ(e.target.value), setOpen(true), setActive(0), setError(""))}
								onFocus={() => setOpen(true)}
								onBlur={() => setOpen(false)}
								onKeyDown={keys}
								placeholder={t("store.search_by_name")}
								autoComplete="off"
								spellCheck={false}
							/>
							{open && (
								<ul className="combo-list" id={`${id}-list`} role="listbox" aria-label={t("common.extensions")}>
									{matches.length ? (
										matches.map((o, i) => (
											<li
												key={o.slug}
												id={`${id}-${o.slug}`}
												role="option"
												aria-selected={i === active}
												onMouseDown={(e) => e.preventDefault()}
												onMouseEnter={() => setActive(i)}
												onClick={() => pick(o)}>
												<Mark option={o} />
												<span className="what">
													<strong>{o.title}</strong>
													<small>{o.summary}</small>
												</span>
											</li>
										))
									) : (
										<li className="none">{t("store.no_published_extension_matches")}</li>
									)}
								</ul>
							)}
						</div>
					) : (
						<div className="dep-app">
							<label className="field">
								<span>{t("store.name")}</span>
								<input type="text" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={enter} placeholder={t("store.obs_studio")} maxLength={60} />
							</label>
							<label className="field">
								<span>{t("store.link")}</span>
								<input
									type="url"
									value={url}
									onChange={(e) => setUrl(e.target.value)}
									onKeyDown={enter}
									placeholder={"https://obsproject.com"}
									spellCheck={false}
								/>
							</label>
							<button type="button" className="btn" onClick={addApp}>
								<Icon name="add" size={18} />
								{t("store.add")}
							</button>
						</div>
					)}
				</div>
			)}
			{error && (
				<span className="error-text" role="alert">
					{error}
				</span>
			)}
		</div>
	);
}
