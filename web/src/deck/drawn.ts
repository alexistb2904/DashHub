/** Whether a page is drawn: the one on screen, the ones a swipe or a slide passes, and the neighbours of the page the screen has settled on. */
export function isDrawn(page: number, index: number, near: [number, number] | null, ahead: number) {
	return page === index || (near !== null && page >= near[0] && page <= near[1]) || (ahead === index && Math.abs(page - index) === 1);
}
