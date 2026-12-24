import { Icon } from "../core/icons";
import { closeSheet } from "../core/store";

type Props = { icon: string; title: string; text: string; label: string; retry: () => void };

export function FixSheet({ icon, title, text, label, retry }: Props) {
	return (
		<div class="sheet-body">
			<h2 class="sheet-title">{title}</h2>
			<p class="sheet-sub">{text}</p>
			<div class="pf-keys">
				<button
					type="button"
					class="pf-key"
					onClick={() => {
						closeSheet();
						retry();
					}}>
					<Icon name={icon} size={26} />
					<span>{label}</span>
				</button>
			</div>
		</div>
	);
}
