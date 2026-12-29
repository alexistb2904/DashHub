import { useEffect, useRef, useState } from "react";
import { BRANDS } from "../../content/brands";
import { t } from "../../i18n";
import { Link } from "../../link";
import { AppIcon } from "../ui/AppIcon";

/* A row that scrolls by itself under a finger. The two buttons turn a page of it and stop at each end. */
export function Apps({ children }: { children: React.ReactNode }) {
	const row = useRef<HTMLUListElement>(null);
	const [ends, setEnds] = useState({ first: true, last: false });

	useEffect(() => {
		const el = row.current!;
		const read = () => {
			const first = el.scrollLeft < 2;
			const last = el.scrollLeft + el.clientWidth > el.scrollWidth - 2;
			setEnds((was) => (was.first === first && was.last === last ? was : { first, last }));
		};
		read();
		el.addEventListener("scroll", read, { passive: true });
		const size = new ResizeObserver(read);
		size.observe(el);
		return () => {
			el.removeEventListener("scroll", read);
			size.disconnect();
		};
	}, []);

	const turn = (by: 1 | -1) =>
		row.current!.scrollBy({ left: by * row.current!.clientWidth, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
	const arrow = (by: 1 | -1, label: string, off: boolean) => (
		<button type="button" aria-label={label} title={label} aria-disabled={off} onClick={() => off || turn(by)}>
			<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
				<path d={by > 0 ? "m9 5 7 7-7 7" : "m15 5-7 7 7 7"} />
			</svg>
		</button>
	);

	return (
		<section className="works" id="extensions" aria-labelledby="works-title">
			<div className="works-head">
				{children}
				<div className="arrows">
					{arrow(-1, t("home.apps_back"), ends.first)}
					{arrow(1, t("home.apps_more"), ends.last)}
				</div>
			</div>
			<ul ref={row}>
				{BRANDS.map(({ name, icon, slug }) => (
					<li key={icon}>
						<Link to={`/extensions/${slug}`}>
							<AppIcon icon={icon} />
							<span>{name}</span>
						</Link>
					</li>
				))}
			</ul>
		</section>
	);
}
