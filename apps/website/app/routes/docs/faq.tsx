import { useEffect, useMemo, useRef, useState } from "react";
import { env } from "../../../server/env";
import { Anchor } from "../../components/ui/Anchor";
import { Icon } from "../../components/ui/Icon";
import { Rich } from "../../components/ui/Rich";
import { COMMON, COMPARE, GROUPS, type Cell, type Part, type Question } from "../../content/faq";
import { DISCORD, crumbs, faqPage, plain, seo } from "../../seo";
import faqCss from "../../styles/faq.css?url";
import type { Route } from "./+types/faq";
import { lang, rich, t } from "../../i18n";
import { Link } from "../../link";
import { fold } from "../../search";

const REPO = "https://github.com/alexistb2904/DashHub";

const flat = (part: Part) => (typeof part === "string" ? plain(part) : part.map(([label, text]) => `${t(label)}: ${plain(text)}`).join("\n"));
const index = () =>
	GROUPS.map((group) => ({
		...group,
		questions: group.questions.map((item) => {
			const front = fold(`${t(item.q)} ${plain(item.a)} ${t(item.also ?? "")}`);
			return { ...item, front, all: `${front} ${fold((item.more ?? []).map(flat).join(" "))}` };
		}),
	}));

export const loader = () => ({ origin: env.publicUrl });

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: faqCss }];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	return seo({
		title: t("docs-faq.dashhub_faq_phones_tablets_nest_hub"),
		description: t("docs-faq.which_phones_tablets_screens_and_apps"),
		origin,
		path: "/docs/faq",
		jsonLd: [
			faqPage(GROUPS.flatMap((g) => g.questions).map((item) => ({ q: item.q, a: [item.a, ...(item.more ?? [])].map(flat).join("\n\n") }))),
			crumbs(origin, [
				["DashHub", "/"],
				[t("common.docs"), "/docs"],
				["FAQ", "/docs/faq"],
			]),
		],
	});
}

function openAnswer(hash: string) {
	const target = hash.length > 1 && document.getElementById(decodeURIComponent(hash.slice(1)));
	if (target instanceof HTMLDetailsElement) target.open = true;
}

function Mark({ cell }: { cell: Cell }) {
	if (cell === true) return <Icon name="check" size={20} label={t("docs-faq.yes")} />;
	if (cell === false) return <span className="no">{t("docs-faq.no")}</span>;
	return <>{t(cell)}</>;
}

function Row({ item, open, hidden }: { item: Question; open?: boolean; hidden: boolean }) {
	if (!item.more)
		return (
			<div id={item.id} className="faq-item" hidden={hidden}>
				<div className="faq-line">
					<strong>
						{t(item.q)}
						<Anchor id={item.id} />
					</strong>
					<p>
						<Rich text={item.a} />
					</p>
				</div>
			</div>
		);
	return (
		<details id={item.id} className="faq-item" open={open} hidden={hidden}>
			<summary className="faq-line">
				<strong>
					{t(item.q)}
					<Anchor id={item.id} />
				</strong>
				<span>{plain(item.a)}</span>
				<Icon name="chevron" size={20} />
			</summary>
			<div className="faq-answer">
				{item.more.map((part, i) =>
					typeof part === "string" ? (
						<p key={i}>
							<Rich text={part} />
						</p>
					) : (
						<dl key={i}>
							{part.map(([label, text]) => (
								<div key={label}>
									<dt>{t(label)}</dt>
									<dd>
										<Rich text={text} />
									</dd>
								</div>
							))}
						</dl>
					)
				)}
			</div>
		</details>
	);
}

function Compare() {
	return (
		<div id="compare" className="compare">
			<h3>
				{t("docs-faq.what_each_version_can_do")}
				<Anchor id="compare" />
			</h3>
			<div className="compare-scroll" role="region" aria-labelledby="compare-caption" tabIndex={0}>
				<table>
					<caption id="compare-caption" className="sr">
						{t("docs-faq.dashhub_on_windows_linux_and_macos")}
					</caption>
					<thead>
						<tr>
							<td />
							<th scope="col">
								<Icon name="windows" size={18} />
								{t("docs-faq.windows")}
							</th>
							<th scope="col">
								<Icon name="linux" size={18} />
								{t("docs-faq.linux")}
							</th>
							<th scope="col">
								<Icon name="apple" size={18} />
								{t("docs-faq.macos")}
							</th>
						</tr>
					</thead>
					<tbody>
						{COMPARE.map((row) => (
							<tr key={row.feature}>
								<th scope="row">{t(row.feature)}</th>
								{row.cells.map((cell, i) => (
									<td key={i} className={typeof cell === "string" ? "text" : undefined}>
										<Mark cell={cell} />
									</td>
								))}
							</tr>
						))}
					</tbody>
				</table>
			</div>
		</div>
	);
}

export default function Faq() {
	const [query, setQuery] = useState("");
	const search = useRef<HTMLInputElement>(null);
	const words = fold(query).split(/\s+/).filter(Boolean);
	const searching = words.length > 0;
	const language = lang();
	const all = useMemo(index, [language]);
	const groups = all.map((g) => ({ ...g, matches: g.questions.filter((item) => words.every((w) => item.all.includes(w))) }));
	const found = groups.reduce((n, g) => n + g.matches.length, 0);

	useEffect(() => {
		const sync = () => openAnswer(location.hash);
		sync();
		addEventListener("hashchange", sync);
		return () => removeEventListener("hashchange", sync);
	}, []);

	const jump = (e: React.MouseEvent) => {
		const link = (e.target as HTMLElement).closest<HTMLAnchorElement>('a[href^="#"]');
		if (!link) return;
		setQuery("");
		openAnswer(link.hash);
	};
	const clear = () => {
		setQuery("");
		search.current?.focus();
	};

	return (
		<main id="main" className="page faq-page" onClick={jump}>
			<header className="faq-head">
				<div>
					<p className="crumbs">{rich("docs-faq.docs_faq", [<Link key={0} to="/docs" />])}</p>
					<h1>{t("docs-faq.questions_and_answers")}</h1>
				</div>
				<div className="faq-find">
					<search className="search">
						<Icon name="search" size={22} />
						<label className="sr" htmlFor="faq-q">
							{t("docs-faq.search_the_questions")}
						</label>
						<input
							ref={search}
							id="faq-q"
							type="search"
							placeholder={t("docs-faq.ipad_antivirus_backup")}
							autoComplete="off"
							value={query}
							onChange={(e) => setQuery(e.target.value)}
						/>
					</search>
					<ul className="chips" aria-label={t("docs-faq.common_questions")}>
						{COMMON.map(([id, label]) => (
							<li key={id}>
								<a className="chip" href={`#${id}`}>
									{t(label)}
								</a>
							</li>
						))}
					</ul>
				</div>
			</header>

			<div className="faq-layout">
				<nav className={searching ? "faq-toc searching" : "faq-toc"} aria-label={t("docs-faq.topics")}>
					<ul>
						{GROUPS.map((g) => (
							<li key={g.id}>
								<a href={`#${g.id}`}>{t(g.title)}</a>
							</li>
						))}
						<li>
							<a href="#compare">{t("docs-faq.windows_linux_and_macos_compared")}</a>
						</li>
					</ul>
				</nav>

				<div className="faq-body">
					<p className={searching && found ? "faq-count" : "sr"} role="status">
						{searching && (found ? t(found === 1 ? "docs-faq.one_answer" : "docs-faq.n_answers", found) : t("docs-faq.no_answers"))}
					</p>
					{groups.map((g) => (
						<section key={g.id} id={g.id} hidden={!g.matches.length} className="faq-group" aria-labelledby={`${g.id}-title`}>
							<h2 id={`${g.id}-title`}>
								{t(g.title)}
								<Anchor id={g.id} />
							</h2>
							{g.questions.map((item) => (
								<Row
									key={item.id}
									item={item}
									hidden={!g.matches.includes(item)}
									open={searching && !words.every((w) => item.front.includes(w)) ? true : undefined}
								/>
							))}
							{g.id === "versions" && !searching && <Compare />}
						</section>
					))}

					{searching && !found && (
						<div className="faq-none">
							<h2>{t("docs-faq.nothing_here_about", query.trim())}</h2>
							<p>{t("docs-faq.try_one_word_such_as_the")}</p>
							<button type="button" className="btn" onClick={clear}>
								{t("docs-faq.clear_the_search")}
							</button>
						</div>
					)}

					<aside className="faq-more">
						<div>
							<h2>{t("docs-faq.didnt_find_it")}</h2>
							<p>{t("docs-faq.ask_on_discord_or_open_an")}</p>
						</div>
						<div className="actions">
							<a className="btn primary" href={DISCORD} target="_blank" rel="noopener">
								<Icon name="discord" size={18} />
								{t("docs-faq.ask_on_discord")}
							</a>
							<a className="btn" href={`${REPO}/issues`}>
								<Icon name="github" size={18} />
								{t("docs-faq.open_an_issue")}
							</a>
						</div>
					</aside>
				</div>
			</div>
		</main>
	);
}
