import { useState } from "react";
import { CHECKED, VERSUS, type Cell } from "../content/discover";
import { rich, t } from "../i18n";
import { Link } from "../link";

const RIVAL = { deck: "Stream Deck", macro: "Macro Deck", phonebox: "PhoneBox" };
type Rival = keyof typeof RIVAL;
const RIVALS = Object.keys(RIVAL) as Rival[];

function Mark({ cell }: { cell: Cell }) {
	return (
		<td className={cell.mark}>
			<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
				{cell.mark === "yes" ? <path d="m4 10.5 4 4 8-9" /> : cell.mark === "part" ? <path d="M4 10c2-3 4-3 6 0s4 3 6 0" /> : <path d="M6 10h8" />}
			</svg>
			{cell.mark === "part" && <span className="sr">{t("versus.in_part")} </span>}
			{t(cell.text)}
		</td>
	);
}

/* A phone has room for DashHub and one other column: the buttons pick which. */
export function Versus() {
	const [other, setOther] = useState<Rival>("deck");
	return (
		<section className="versus" id="compare" aria-labelledby="versus-title">
			<div className="show-head">
				<h2 id="versus-title">{t("versus.title")}</h2>
				<p>{t("versus.intro")}</p>
			</div>
			<div className="switch" role="group" aria-label={t("versus.compare_with")}>
				{RIVALS.map((id) => (
					<button type="button" key={id} aria-pressed={other === id} onClick={() => setOther(id)}>
						{RIVAL[id]}
					</button>
				))}
			</div>
			<table data-other={other}>
				<caption className="sr">{t("versus.caption")}</caption>
				<thead>
					<tr>
						<td />
						<th scope="col">DashHub</th>
						{RIVALS.map((id) => (
							<th scope="col" key={id}>
								{RIVAL[id]}
							</th>
						))}
					</tr>
				</thead>
				<tbody>
					{VERSUS.map((row) => (
						<tr key={row.topic}>
							<th scope="row">{t(row.topic)}</th>
							<Mark cell={row.dashhub} />
							{RIVALS.map((id) => (
								<Mark cell={row[id]} key={id} />
							))}
						</tr>
					))}
				</tbody>
			</table>
			<p className="fine">
				{rich(
					"versus.read_more",
					[<Link key={0} to="/compare/stream-deck" />, <Link key={1} to="/compare/macro-deck" />, <Link key={2} to="/compare/phonebox" />],
					t(CHECKED)
				)}
			</p>
		</section>
	);
}
