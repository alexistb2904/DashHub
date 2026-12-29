import { useState } from "react";
import { CHECKED, VERSUS } from "../../content/discover";
import { OTHERS, RIVAL_IDS, WIPES, type Cell, type Rival, type RoundId } from "../../content/rounds";
import { t } from "../../i18n";
import { Link } from "../../link";
import { Answer, Proof } from "./Proof";

function Mark({ cell }: { cell: Cell }) {
	return (
		<td className={cell.mark}>
			{cell.mark === "part" && <span className="sr">{t("versus.in_part")} </span>}
			{t(cell.text)}
		</td>
	);
}

/* One rival at a time, and one difference at a time to play with. A new rival starts at its first round: some rounds look the same for all of them. */
export function Versus() {
	const [rival, setRival] = useState<Rival>("deck");
	const [round, setRound] = useState<RoundId>(OTHERS.deck.rounds[0]);
	const { name, path, rounds } = OTHERS[rival];
	return (
		<section className="versus" id="compare" aria-labelledby="versus-title">
			<div className="versus-head">
				<div>
					<h2 id="versus-title">{t("versus.title")}</h2>
					<p>{t("versus.intro")}</p>
				</div>
				<div className="switch" role="group" aria-label={t("versus.compare_with")}>
					{RIVAL_IDS.map((id) => (
						<button type="button" key={id} aria-pressed={rival === id} onClick={() => (setRival(id), setRound(OTHERS[id].rounds[0]))}>
							{OTHERS[id].name}
						</button>
					))}
				</div>
			</div>
			<div className="duel">
				<div className="duel-picks" role="group" aria-label={t("versus.pick_round")}>
					{rounds.map((id) => (
						<button type="button" key={id} aria-pressed={round === id} onClick={() => setRound(id)}>
							{t(`versus.pick_${id}`)}
						</button>
					))}
				</div>
				<div className="duel-stage">
					<Proof round={round} rival={rival} />
				</div>
				<div className="duel-words" aria-live="polite">
					<h3>{t(`versus.round_${round}`)}</h3>
					<p>{t(`versus.round_${round}_text`)}</p>
				</div>
				<div className="duel-foot">
					<Answer round={round} rival={rival} />
					{(round === "look" || WIPES[round]) && <p className="fine">{t(`versus.credit_${rival}`)}</p>}
				</div>
				<Link className="button" to={path}>
					{t("versus.full", name)}
				</Link>
			</div>
			<details className="versus-all">
				<summary className="button">{t("versus.all_in_one")}</summary>
				<div role="region" aria-label={t("versus.caption")} tabIndex={0}>
					<table>
						<thead>
							<tr>
								<td />
								<th scope="col">DashHub</th>
								{RIVAL_IDS.map((id) => (
									<th scope="col" key={id}>
										{OTHERS[id].name}
									</th>
								))}
							</tr>
						</thead>
						<tbody>
							{VERSUS.map((row) => (
								<tr key={row.topic}>
									<th scope="row">{t(row.topic)}</th>
									<Mark cell={row.dashhub} />
									{RIVAL_IDS.map((id) => (
										<Mark cell={row[id]} key={id} />
									))}
								</tr>
							))}
						</tbody>
					</table>
				</div>
				<p className="fine">{t("versus.checked", t(CHECKED))}</p>
			</details>
		</section>
	);
}
