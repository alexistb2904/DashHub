import { calm } from "../core/motion";

const RUN_UP_MS = 480;
const PULL_MS = 950;

/** The pages slide in from the right while `face`, which covers them, gives way. Answers where their left side is, from 1 to 0. */
export function pullIn(face: HTMLElement, done: () => void): () => number {
	const parts = [...(face.closest(".deck")?.querySelectorAll<HTMLElement>(":scope > .pages, :scope > .rail:not([inert])") ?? [])];
	if (calm() || !parts.length) {
		done();
		return () => 0;
	}
	const timing: KeyframeAnimationOptions = { duration: PULL_MS, delay: RUN_UP_MS, easing: "cubic-bezier(0.45, 0, 0.2, 1)", fill: "both" };
	const slides = parts.map((el) => el.animate([{ transform: `translateX(${innerWidth}px)` }, { transform: "translateX(0)" }], { ...timing, fill: "backwards" }));
	const veil = face.animate([{ clipPath: "inset(0 0 0 0)" }, { clipPath: "inset(0 100% 0 0)" }], timing);
	veil.onfinish = () => {
		done();
		// The face may stay if the PC left again meanwhile.
		requestAnimationFrame(() => veil.cancel());
	};
	return () => (slides.length ? 1 - (veil.effect?.getComputedTiming().progress ?? 0) : 0);
}
