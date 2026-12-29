import { Fragment } from "react";
import { Link } from "react-router";
import { t } from "../../i18n";
import { LINK } from "../../seo";

export function Rich({ text }: { text: string }) {
	const parts = t(text).split(LINK);
	return (
		<>
			{parts.map((part, i) => {
				if (i % 3 === 0) return <Fragment key={i}>{part}</Fragment>;
				if (i % 3 === 2) return null;
				const href = parts[i + 1];
				return href.startsWith("/") ? (
					<Link key={i} to={href}>
						{part}
					</Link>
				) : (
					<a key={i} href={href}>
						{part}
					</a>
				);
			})}
		</>
	);
}
