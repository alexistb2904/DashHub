import type { ComponentChildren } from "preact";

const draw = (body: ComponentChildren, mark: string) => (
	<>
		<g class="body">{body}</g>
		<path class="mark" d={mark} />
	</>
);

export const DEVICE_ART: Record<string, ComponentChildren> = {
	mouse: draw(<rect x="17" y="5" width="30" height="54" rx="15" />, "M32 15V24"),
	keyboard: draw(
		<rect x="2" y="16" width="60" height="32" rx="7" />,
		"M11 25h.01M18 25h.01M25 25h.01M32 25h.01M39 25h.01M46 25h.01M53 25h.01M11 32h.01M18 32h.01M25 32h.01M32 32h.01M39 32h.01M46 32h.01M53 32h.01M21 39.5H43"
	),
	gamepad: draw(
		<path d="M19 15h26c8 0 12 7 14 17s2 18-5 18c-5 0-7-4-10-9H20c-3 5-5 9-10 9-7 0-7-8-5-18s6-17 14-17z" />,
		"M20 23v8M16 27h8M44 23h.01M40 27h.01M48 27h.01M44 31h.01"
	),
	headphones: draw(
		<>
			<rect x="5" y="34" width="14" height="23" rx="6.5" />
			<rect x="45" y="34" width="14" height="23" rx="6.5" />
		</>,
		"M11 34V29a21 21 0 0 1 42 0V34"
	),
	earbuds: draw(
		<>
			<path d="M17 9a11 11 0 0 1 11 11V51a4 4 0 0 1-8 0V30.6A11 11 0 1 1 17 9z" />
			<path d="M47 9a11 11 0 0 0-11 11V51a4 4 0 0 0 8 0V30.6A11 11 0 1 0 47 9z" />
		</>,
		"M13 17v6M51 17v6"
	),
	smartphone: draw(<rect x="17" y="3" width="30" height="58" rx="8" />, "M29 10h6"),
	tablet: draw(<rect x="9" y="4" width="46" height="56" rx="7" />, "M27 53H37"),
	watch: draw(<path d="M23 2H41L44 14a9 9 0 0 1 6 8V42a9 9 0 0 1-6 8L41 62H23L20 50a9 9 0 0 1-6-8V22a9 9 0 0 1 6-8z" />, "M32 24v8l6 4"),
	speaker: draw(<rect x="15" y="3" width="34" height="58" rx="10" />, "M32 16h.01M32 30a9 9 0 1 1 0 18a9 9 0 0 1 0-18z"),
	pen: draw(<path d="M44 7.5a5 5 0 0 1 7 0l5.5 5.5a5 5 0 0 1 0 7L23 53.5 7 57l3.5-16z" />, "M38 19.5 44.5 26"),
	computer: draw(
		<>
			<rect x="10" y="12" width="44" height="30" rx="5" />
			<rect x="3" y="45" width="58" height="7" rx="3.5" />
		</>,
		"M28 48.5h8"
	),
};
