import { count } from "../../seo";
import { t } from "../../i18n";
import { Icon } from "../ui/Icon";

/** The download counter of a card. */
export function Downloads({ n }: { n: number }) {
	const words = t(n === 1 ? "store.one_download" : "store.n_downloads", n);
	return (
		<span title={words}>
			<Icon name="download" size={15} />
			<span aria-hidden="true">{count(n)}</span>
			<span className="sr">{words}</span>
		</span>
	);
}
