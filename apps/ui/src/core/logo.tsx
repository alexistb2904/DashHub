import { useMemo } from "preact/hooks";
import "../styles/logo.css";

const KEYS = [
	{ x: 52, y: 55, fill: "r" },
	{ x: 166, y: 55, fill: "s" },
	{ x: 166, y: 169, fill: "c" },
	{ x: 52, y: 169, fill: "s" },
];
const SIZE = 102;
const CENTER = { x: 160, y: 163 };
let count = 0;

export function Logo({ size = 28, intro, busy, class: extra }: { size?: number; intro?: boolean; busy?: boolean; class?: string }) {
	const id = useMemo(() => `lg${++count}`, []);
	const classes = ["logo", intro && "intro", busy && "busy", extra].filter(Boolean).join(" ");
	return (
		<svg class={classes} width={size} height={size} viewBox="0 0 320 320" aria-hidden="true">
			<defs>
				<linearGradient id={`${id}b`} x1="0" y1="0" x2="0.16" y2="1">
					<stop offset="0" stop-color="#3b3f46" />
					<stop offset="1" stop-color="#292c33" />
				</linearGradient>
				<linearGradient id={`${id}r`} x1="0" y1="0" x2="0.1" y2="1">
					<stop offset="0" stop-color="#d52b3e" />
					<stop offset="1" stop-color="#cd2637" />
				</linearGradient>
				<linearGradient id={`${id}s`} x1="0" y1="0" x2="0.15" y2="1">
					<stop offset="0" stop-color="#90939f" />
					<stop offset="1" stop-color="#818592" />
				</linearGradient>
				<linearGradient id={`${id}c`} x1="0" y1="0" x2="0.1" y2="1">
					<stop offset="0" stop-color="#f64f4d" />
					<stop offset="1" stop-color="#ee4947" />
				</linearGradient>
				<linearGradient id={`${id}e`} x1="0" y1="0" x2="0" y2="1">
					<stop offset="0" stop-color="#fff" stop-opacity=".19" />
					<stop offset="1" stop-color="#fff" stop-opacity=".025" />
				</linearGradient>
				<linearGradient id={`${id}g`} x1="0" y1="0" x2="1" y2="0">
					<stop offset="0" stop-color="#fff" stop-opacity="0" />
					<stop offset="0.5" stop-color="#fff" stop-opacity=".16" />
					<stop offset="1" stop-color="#fff" stop-opacity="0" />
				</linearGradient>
				<clipPath id={`${id}p`}>
					<rect x="8" y="8" width="304" height="304" rx="65" />
				</clipPath>
			</defs>
			<rect class="lg-plate" x="8" y="8" width="304" height="304" rx="65" fill={`url(#${id}b)`} />
			<g class="lg-keys" stroke={`url(#${id}e)`} stroke-width="1.15">
				{KEYS.map((k, i) => (
					<rect
						key={i}
						class="lg-key"
						x={k.x}
						y={k.y}
						width={SIZE}
						height={SIZE}
						rx="26"
						fill={`url(#${id}${k.fill})`}
						style={{ "--i": i, "--dx": `${CENTER.x - k.x - SIZE / 2}px`, "--dy": `${CENTER.y - k.y - SIZE / 2}px` }}
					/>
				))}
			</g>
			{intro && (
				<g clip-path={`url(#${id}p)`}>
					<rect class="lg-sheen" x="-200" y="-40" width="160" height="400" fill={`url(#${id}g)`} />
				</g>
			)}
		</svg>
	);
}

export function Boot({ text }: { text: string }) {
	return (
		<div class="boot" role="status">
			<Logo size={112} intro busy />
			<p class="boot-text">{text}</p>
		</div>
	);
}
