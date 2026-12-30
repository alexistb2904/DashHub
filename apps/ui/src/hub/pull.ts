import { calm } from "../core/motion";

const RUN_UP_MS = 480;
const PULL_MS = 950;

/** The pages slide in from the right while `face`, which covers them, gives way. What is in the face slides back as much as the face leaves, so it stays still:
 * a moving clip-path would paint the whole screen again for each picture. Answers where their left side is, from 1 to 0. */
export function pullIn(face: HTMLElement, done: () => void): () => number {
	const parts = [...(face.closest(".deck")?.querySelectorAll<HTMLElement>(":scope > .pages, :scope > .rail:not([inert])") ?? [])];
	if (calm() || !parts.length) {
		done();
		return () => 0;
	}
	const timing: KeyframeAnimationOptions = { duration: PULL_MS, delay: RUN_UP_MS, easing: "cubic-bezier(0.45, 0, 0.2, 1)", fill: "both" };
	const slides = parts.map((el) => el.animate([{ transform: `translateX(${innerWidth}px)` }, { transform: "translateX(0)" }], { ...timing, fill: "backwards" }));
	const slide = (el: Element, to: number) => el.animate([{ transform: "translateX(0)" }, { transform: `translateX(${to}px)` }], timing);
	const veil = slide(face, -innerWidth);
	const still = [...face.children].map((el) => slide(el, innerWidth));
	veil.onfinish = () => {
		done();
		// The face may stay if the PC left again meanwhile.
		requestAnimationFrame(() => [veil, ...still].forEach((a) => a.cancel()));
	};
	return () => (slides.length ? 1 - (veil.effect?.getComputedTiming().progress ?? 0) : 0);
}
