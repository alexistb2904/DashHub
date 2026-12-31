const held = new WeakMap<Element, Map<Animation, number>>();

function hold(page: Element, motion: Animation) {
	if (!(motion instanceof CSSTransition) && !(motion instanceof CSSAnimation)) return;
	if (Number.isFinite(motion.effect?.getComputedTiming().endTime)) return motion.finish();
	if (!motion.playbackRate) return;
	const rates = held.get(page) ?? new Map<Animation, number>();
	held.set(page, rates.set(motion, motion.playbackRate));
	// Not pause(): the animation would no longer follow its own animation-play-state, such as a record that stops with the music.
	motion.playbackRate = 0;
}

/** Stops what moves on a page nobody sees: the browser would ask for frames without end. */
export const holdPage = (page: Element) => page.getAnimations({ subtree: true }).forEach((motion) => hold(page, motion));

export function releasePage(page: Element) {
	for (const [motion, rate] of held.get(page) ?? []) motion.playbackRate = rate;
	held.delete(page);
}

/** What starts to move on a page that is already hidden. */
export function holdNew(e: Event) {
	const el = e.target as HTMLElement;
	const page = el.closest(".page.away");
	if (page) for (const motion of el.getAnimations({ subtree: Boolean((e as TransitionEvent).pseudoElement) })) hold(page, motion);
}
