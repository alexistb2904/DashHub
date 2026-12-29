import type { ComponentChildren } from "preact";
import { Icon } from "../../core/icons";

export function StoreEmpty({ icon, title, hint, children }: { icon: string; title: string; hint?: string; children?: ComponentChildren }) {
	return (
		<div class="mk-empty" role="status">
			<span class="mk-empty-disc">
				<Icon name={icon} size={26} />
			</span>
			<p class="mk-empty-title">{title}</p>
			{hint && <p class="mk-empty-hint">{hint}</p>}
			{children}
		</div>
	);
}

export function StoreSearch({ value, label, onInput, onSubmit }: { value: string; label: string; onInput: (text: string) => void; onSubmit?: () => void }) {
	return (
		<form
			class="mk-search"
			role="search"
			onSubmit={(e) => {
				e.preventDefault();
				onSubmit?.();
			}}>
			<Icon name="search" size={18} />
			<input type="search" value={value} spellcheck={false} autoComplete="off" aria-label={label} placeholder={label} onInput={(e) => onInput(e.currentTarget.value)} />
		</form>
	);
}
