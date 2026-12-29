import { REMIX } from "./remix";

export const ICONS: Record<string, string> = REMIX;

export function Icon({ name, size = 24 }: { name?: string; size?: number }) {
	if (name?.startsWith("img:")) {
		return <img class="icon-img" src={`/icons/${encodeURIComponent(name.slice(4))}`} width={size} height={size} alt="" />;
	}
	return (
		<svg class="icon" viewBox="0 0 24 24" width={size} height={size} fill="currentColor" aria-hidden="true">
			<path d={ICONS[name ?? ""] ?? ICONS.grid} />
		</svg>
	);
}
