import { useEffect, useRef, useState } from "react";
import { t } from "../../i18n";

/* Six of the themes that come with DashHub: its name, the colour of its tiles and its accent. */
const LOOKS = [
	["dashhub", "#211a1b", "#86393f"],
	["candy", "#ffd3e6", "#ff6fb5"],
	["cobalt", "#17349a", "#ffd84d"],
	["paper", "#fbf6ec", "#c8583a"],
	["terminal", "#0e2417", "#3ddc84"],
	["coral", "#ff917d", "#3a0f08"],
];
const LOOK_MS = 2600;
const name = (id: string) => (id === "dashhub" ? "DashHub" : t(`home.look_${id}`));

/* The same two screens in one theme after the other, until the visitor picks one. */
export function Looks({ children }: { children: React.ReactNode }) {
	const [at, setAt] = useState(0);
	const [plays, setPlays] = useState(false);
	const held = useRef(false);
	const box = useRef<HTMLElement>(null);

	useEffect(() => {
		if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
		const seen = new IntersectionObserver(([entry]) => setPlays(entry.isIntersecting && !held.current), { threshold: 0.4 });
		seen.observe(box.current!);
		return () => seen.disconnect();
	}, []);
	useEffect(() => {
		if (!plays) return;
		const id = setTimeout(() => setAt((at + 1) % LOOKS.length), LOOK_MS);
		return () => clearTimeout(id);
	}, [plays, at]);

	const pick = (i: number) => {
		held.current = true;
		setPlays(false);
		setAt(i);
	};
	return (
		<section className="show flip looks" ref={box} aria-labelledby="looks-title">
			<div className="show-head">
				<h2 id="looks-title">{t("home.looks")}</h2>
				<p>{t("home.looks_text")}</p>
				<div className="looks-set" role="group" aria-label={t("home.looks_pick")}>
					{LOOKS.map(([id, tile, accent], i) => (
						<button type="button" key={id} aria-pressed={i === at} onClick={() => pick(i)} style={{ "--tile-of": tile, "--accent-of": accent } as React.CSSProperties}>
							<i />
							{name(id)}
						</button>
					))}
				</div>
				{children}
			</div>
			<div className="looks-shots" role="img" aria-label={t("home.looks_alt", name(LOOKS[at][0]))}>
				{LOOKS.map(([id], i) => (
					<picture key={id} className={i === at ? "on" : undefined}>
						<source
							media="(max-width: 700px)"
							srcSet={`/home/look-${id}-tall-720.webp 720w, /home/look-${id}-tall-1080.webp 1080w`}
							sizes="100vw"
							width="1080"
							height="972"
						/>
						<img
							src={`/home/look-${id}-1600.webp`}
							srcSet={`/home/look-${id}-900.webp 900w, /home/look-${id}-1600.webp 1600w`}
							sizes="(max-width: 700px) 100vw, (max-width: 999px) 94vw, 62vw"
							width="1600"
							height="900"
							loading="lazy"
							decoding="async"
							alt=""
						/>
					</picture>
				))}
			</div>
		</section>
	);
}
