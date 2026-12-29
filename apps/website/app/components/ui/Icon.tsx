import { PATHS } from "./icons";

export type IconName = keyof typeof PATHS;

export function Icon({ name, size = 20, label }: { name: IconName; size?: number; label?: string }) {
	return (
		<svg viewBox="0 0 24 24" width={size} height={size} aria-hidden={label ? undefined : true} role={label ? "img" : undefined} aria-label={label} className="icon">
			<path d={PATHS[name]} fill="currentColor" />
		</svg>
	);
}
