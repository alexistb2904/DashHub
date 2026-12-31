import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { useFetcher } from "react-router";
import type { Results } from "../../../server/search";
import { localPath, t } from "../../i18n";
import { Form, Link } from "../../link";
import { DISCORD } from "../../seo";
import type { loader } from "../../routes/site/search";
import { markOf } from "../../content/brands";
import { ExtensionIcon } from "../ui/AppIcon";
import { Icon, type IconName } from "../ui/Icon";

export const GROUPS: Record<Results[number]["id"], { icon: IconName; label: string }> = {
	guides: { icon: "book", label: "common.guides" },
	questions: { icon: "question", label: "common.questions" },
	extensions: { icon: "puzzle", label: "common.extensions" },
	profiles: { icon: "dashboard", label: "common.profiles" },
	themes: { icon: "sparkle", label: "common.themes" },
	widgets: { icon: "apps", label: "common.widgets" },
	developers: { icon: "terminal", label: "common.developer_docs" },
};

export function HitIcon({ group, hit, size }: { group: Results[number]["id"]; hit: Results[number]["hits"][number]; size: number }) {
	const slug = group === "extensions" && !hit.image ? hit.to.split("/").pop()! : "";
	if (markOf(slug)) return <ExtensionIcon ext={{ slug, title: hit.title, builtin: true }} className="hit-icon" />;
	if (hit.image) return <img src={hit.image} width={size} height={size} alt="" referrerPolicy="no-referrer" />;
	return <Icon name={GROUPS[group].icon} size={size} />;
}

type Props = { id: string; className: string; q?: string; placeholder?: string; within?: "developers" };

/** Searches the guides, the questions and the store, or the developer documentation alone. Results show while typing, and Enter opens them on their own page. */
export function SiteSearch({ id, className, q = "", placeholder = "common.search_dashhub", within }: Props) {
	const [value, setValue] = useState(q);
	const [open, setOpen] = useState(false);
	const box = useRef<HTMLDivElement>(null);
	const { load, data } = useFetcher<typeof loader>();
	const words = value.trim().replace(/\s+/g, " ");
	const asked = useRef("");

	useEffect(() => {
		if (!open || words.length < 2 || words === asked.current) return;
		const wait = setTimeout(() => {
			asked.current = words;
			load(localPath(`/search?q=${encodeURIComponent(words)}${within ? `&in=${within}` : ""}`));
		}, 300);
		return () => clearTimeout(wait);
	}, [open, words, load, within]);
	useEffect(() => {
		const away = (e: Event) => !box.current?.contains(e.target as Node) && setOpen(false);
		document.addEventListener("pointerdown", away);
		document.addEventListener("focusin", away);
		return () => {
			document.removeEventListener("pointerdown", away);
			document.removeEventListener("focusin", away);
		};
	}, []);

	const keys = (e: KeyboardEvent) => {
		if (e.key === "Escape" && open) {
			e.stopPropagation();
			box.current!.querySelector("input")!.focus();
			setOpen(false);
		}
		if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
		const stops = [...box.current!.querySelectorAll<HTMLElement>("input, .found a, .found button")];
		const next = stops[stops.indexOf(document.activeElement as HTMLElement) + (e.key === "ArrowDown" ? 1 : -1)];
		if (!next) return;
		e.preventDefault();
		next.focus();
	};

	const shown = open && words.length > 1 && data;
	return (
		<div className={`${className} site-search`} ref={box} onKeyDown={keys}>
			<Form method="get" action="/search" role="search" onSubmit={() => setOpen(false)} data-track="search" data-track-field="q">
				<Icon name="search" size={className === "search" ? 22 : 18} />
				<label className="sr" htmlFor={id}>
					{t(within ? placeholder : "common.search_dashhub")}
				</label>
				{within && <input type="hidden" name="in" value={within} />}
				<input
					id={id}
					type="search"
					name="q"
					required
					maxLength={80}
					value={value}
					placeholder={t(placeholder)}
					autoComplete="off"
					onFocus={() => setOpen(true)}
					onChange={(e) => {
						setValue(e.target.value);
						setOpen(true);
					}}
				/>
				{shown && (
					<div className="found">
						{data.used !== data.q && data.results.length > 0 && <p>{t("common.corrected", data.q, data.used)}</p>}
						{data.results.map((g) => (
							<section key={g.id} aria-label={t(GROUPS[g.id].label)}>
								<h2>{t(GROUPS[g.id].label)}</h2>
								{g.hits.slice(0, within ? 8 : 3).map((hit) => (
									<Link key={hit.to} to={hit.to} onClick={() => setOpen(false)}>
										<HitIcon group={g.id} hit={hit} size={20} />
										<span>
											<strong>{hit.title}</strong>
											<small>{hit.text}</small>
										</span>
									</Link>
								))}
							</section>
						))}
						{data.results.length ? (
							<button type="submit">{t("common.all_results")}</button>
						) : (
							<>
								<p>{t("common.nothing_found", data.q)}</p>
								<a href={DISCORD} target="_blank" rel="noopener" data-track="discord_click">
									<Icon name="discord" size={20} />
									<strong>{t("common.ask_on_discord")}</strong>
								</a>
							</>
						)}
					</div>
				)}
			</Form>
			<p className="sr" role="status">
				{shown
					? t(
							"common.results_count",
							data.results.reduce((n, g) => n + g.total, 0)
						)
					: ""}
			</p>
		</div>
	);
}
