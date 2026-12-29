import { useState } from "react";
import { ANSWERS, DESKS, DEVICES, LINKS, LOOKS, OTHERS, PRICES, SHOP, WIPES, type Cell, type Rival, type RoundId } from "../../content/rounds";
import { lang, locale, t } from "../../i18n";
import { Icon } from "../ui/Icon";

/* A phone gets the picture framed closer, and so does the top of a page. A plain capture is always whole. */
function Pic({ name, alt, className, hero, whole }: { name: string; alt: string; className?: string; hero?: boolean; whole?: boolean }) {
	const at = `/compare/${name}`;
	const close = `${at}-tall-720.webp 720w, ${at}-tall-1080.webp 1080w`;
	const near = hero && !whole;
	return (
		<picture className={className}>
			{!hero && !whole && <source media="(max-width: 700px)" srcSet={close} sizes="100vw" width="1080" height="972" />}
			<img
				src={near ? `${at}-tall-1080.webp` : `${at}-1600.webp`}
				srcSet={near ? close : `${at}-900.webp 900w, ${at}-1600.webp 1600w`}
				sizes={`(max-width: 700px) 100vw, (max-width: 999px) 94vw, ${hero ? "740px" : "840px"}`}
				width={near ? 1080 : 1600}
				height={near ? 972 : 900}
				loading={hero ? "eager" : "lazy"}
				fetchPriority={hero ? "high" : undefined}
				decoding="async"
				draggable={false}
				alt={alt}
			/>
		</picture>
	);
}

/* Both pictures at the same place, and a line to drag. */
type Sides = { theirs: string; ours: string; tag: string; alts: [string, string]; start?: number; hero?: boolean; whole?: boolean };

function Wipe({ theirs, ours, tag, alts, start = 40, hero, whole }: Sides) {
	const [at, setAt] = useState(start);
	return (
		<div className={whole ? "wipe whole" : "wipe"} style={{ "--at": `${at}%` } as React.CSSProperties}>
			<Pic name={ours} alt={alts[1]} hero={hero} whole={whole} />
			<Pic name={theirs} alt={alts[0]} hero={hero} whole={whole} className="over" />
			<b className="tag">{tag}</b>
			<b className="tag ours">DashHub</b>
			<i />
			<input type="range" value={at} aria-label={t("versus.drag")} aria-valuetext={`${tag} ${at} %, DashHub ${100 - at} %`} onChange={(e) => setAt(+e.target.value)} />
		</div>
	);
}

/* Plain captures of the same page. DashHub shows a fuller one first, then the same as theirs. */
function Look({ rival, hero }: { rival: Rival; hero?: boolean }) {
	const [page, setPage] = useState(LOOKS[0]);
	const [version, setVersion] = useState("rich");
	const rich = version === "rich";
	return (
		<div className="look-proof">
			<Wipe
				theirs={`rivals/${rival}-${page}`}
				ours={`panel-${page}${rich ? "-rich" : ""}`}
				tag={OTHERS[rival].name}
				alts={[t(`versus.look_alt_${rival}`), t(rich ? "versus.look_alt_rich" : "versus.look_alt")]}
				start={45}
				hero={hero}
				whole
			/>
			<div className="picks" role="group" aria-label={t("versus.look_pick")}>
				{LOOKS.map((id) => (
					<button type="button" key={id} aria-pressed={id === page} onClick={() => setPage(id)}>
						{t(`versus.look_${id}`)}
					</button>
				))}
			</div>
			<div className="look-version">
				<span>{t("versus.look_version")}</span>
				<div className="switch" role="group" aria-label={t("versus.look_version")}>
					{["rich", "same"].map((id) => (
						<button type="button" key={id} aria-pressed={id === version} onClick={() => setVersion(id)}>
							{t(`versus.look_${id}`, OTHERS[rival].name)}
						</button>
					))}
				</div>
			</div>
		</div>
	);
}

/* What DashHub answers, and what the other one does. */
function Says({ rival, ours, theirs, live }: { rival: Rival; ours: string; theirs: Cell; live?: boolean }) {
	return (
		<dl className="says" aria-live={live ? "polite" : undefined}>
			<div className="yes">
				<dt>DashHub</dt>
				<dd>{t(ours)}</dd>
			</div>
			<div className={theirs.mark}>
				<dt>{OTHERS[rival].name}</dt>
				<dd>{t(theirs.text)}</dd>
			</div>
		</dl>
	);
}

export function Answer({ round, rival }: { round: RoundId; rival: Rival }) {
	const theirs = ANSWERS[round]?.[rival];
	return theirs && <Says rival={rival} ours={`versus.ours_${round}`} theirs={theirs} />;
}

/* Where you are, and what still links the phone to the PC there. */
function Connect({ rival }: { rival: Rival }) {
	const [at, setAt] = useState(2);
	const { id, icon, them } = LINKS[at];
	return (
		<div className="links-proof">
			<div className="link-scene">
				<span className="link-phone">
					<img
						src={rival === "phonebox" ? "/compare/panel-up-360.webp" : `/home/deck-${lang()}-360.webp`}
						width="360"
						height="676"
						loading="lazy"
						decoding="async"
						alt=""
					/>
					<img src="/home/rig-phone-400.webp" width="400" height="658" loading="lazy" decoding="async" alt="" />
				</span>
				<span className="link-line" key={id}>
					<i />
					<b>
						<Icon name={icon} size={26} />
					</b>
					<i />
				</span>
				<span className="link-pc">
					<img src={`/compare/${DESKS[rival]}-900.webp`} width="900" height="506" loading="lazy" decoding="async" alt="" />
				</span>
			</div>
			<div className="picks" role="group" aria-label={t("versus.link_pick")}>
				{LINKS.map((link, i) => (
					<button type="button" key={link.id} aria-pressed={i === at} onClick={() => setAt(i)}>
						<Icon name={link.icon} size={20} />
						{t(`versus.link_${link.id}`)}
					</button>
				))}
			</div>
			<Says rival={rival} ours={`versus.link_${id}_ours`} theirs={them[rival]} live />
		</div>
	);
}

function Screens({ rival }: { rival: Rival }) {
	const at = rival === "phonebox" ? "/compare/devices-calm" : "/home/screens";
	return (
		<div className="screens-proof">
			<picture>
				<source media="(max-width: 700px)" srcSet={`${at}-tall-720.webp 720w, ${at}-tall-1080.webp 1080w`} sizes="100vw" width="1080" height="972" />
				<img
					src={`${at}-1600.webp`}
					srcSet={`${at}-900.webp 900w, ${at}-1600.webp 1600w`}
					sizes="(max-width: 700px) 100vw, (max-width: 999px) 94vw, 840px"
					width="1600"
					height="900"
					loading="lazy"
					decoding="async"
					alt={t("versus.screens_alt")}
				/>
			</picture>
			<table>
				<thead>
					<tr>
						<td />
						<th scope="col">DashHub</th>
						<th scope="col">{OTHERS[rival].name}</th>
					</tr>
				</thead>
				<tbody>
					{DEVICES.map(({ name, icon, ours, them }) => (
						<tr key={name}>
							<th scope="row">
								<Icon name={icon} size={20} />
								{t(name)}
							</th>
							<td>{t(ours)}</td>
							<td className={them[rival].mark}>{t(them[rival].text)}</td>
						</tr>
					))}
				</tbody>
			</table>
		</div>
	);
}

/* Widgets of the store. A tap puts one on the page, another tap takes it off. */
function Shop() {
	const [mine, setMine] = useState<string[]>([SHOP[0].slug]);
	return (
		<ul className="shop">
			{SHOP.map(({ slug, title }) => {
				const on = mine.includes(slug);
				return (
					<li key={slug}>
						<button type="button" aria-pressed={on} onClick={() => setMine(on ? mine.filter((s) => s !== slug) : [...mine, slug])}>
							<img src={`/compare/widget-${slug}.webp`} width="480" height="480" loading="lazy" decoding="async" alt="" />
							<span>
								<b>{title}</b>
								<em>
									<Icon name={on ? "check" : "download"} size={18} />
									{t(on ? "versus.shop_added" : "versus.shop_install")}
								</em>
							</span>
						</button>
					</li>
				);
			})}
		</ul>
	);
}

const money = (amount: number, currency: string) =>
	new Intl.NumberFormat(locale(), { style: "currency", currency, currencyDisplay: "narrowSymbol", minimumFractionDigits: amount ? 2 : 0 }).format(amount);

/* The more keys, the higher the price. DashHub stays where it is. */
function Price({ rival }: { rival: Rival }) {
	const steps = PRICES[rival]!;
	const [at, setAt] = useState(steps.length >> 1);
	const { keys, price, currency, what, model } = steps[at] ?? steps[0];
	return (
		<div className="price-proof">
			{keys && (
				<label>
					<span>
						{t("versus.price_keys")} <b>{keys}</b>
					</span>
					<input type="range" min={0} max={steps.length - 1} value={at} aria-valuetext={String(keys)} onChange={(e) => setAt(+e.target.value)} />
				</label>
			)}
			<div className="bill" aria-live="polite">
				<p>
					<span>{OTHERS[rival].name}</span>
					<strong>{money(price, currency)}</strong>
					<em>{t(what, model)}</em>
				</p>
				<p className="ours">
					<span>DashHub</span>
					<strong>{money(0, currency)}</strong>
					<em>{t("versus.price_ours")}</em>
				</p>
			</div>
		</div>
	);
}

/* What there is to see and to touch in a round. The key starts it afresh when the rival changes. */
export function Proof({ round, rival, hero }: { round: RoundId; rival: Rival; hero?: boolean }) {
	if (round === "look") return <Look rival={rival} hero={hero} />;
	const wipe = WIPES[round];
	const other = wipe?.them[rival];
	if (wipe && other)
		return (
			<Wipe
				key={rival + round}
				theirs={other.theirs}
				ours={other.ours}
				tag={OTHERS[rival].name}
				alts={[t(other.alt), t(wipe.alt)]}
				start={hero ? 45 : other.start}
				hero={hero}
			/>
		);
	if (round === "desktop")
		return (
			<Wipe
				key={rival + round}
				theirs={`${DESKS[rival]}-off`}
				ours={DESKS[rival]}
				tag={t("versus.without")}
				alts={[t("versus.desktop_off_alt"), t("versus.desktop_alt")]}
				hero={hero}
			/>
		);
	if (round === "connect") return <Connect rival={rival} />;
	if (round === "screens") return <Screens rival={rival} />;
	if (round === "store") return <Shop />;
	return <Price key={rival} rival={rival} />;
}
