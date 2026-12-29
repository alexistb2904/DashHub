/** Whether this device asks for less motion. It can change while the page is open, so it is read again each time. */
export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
/** How a page scrolls by itself to something. */
export const glide = (): ScrollBehavior => (calm() ? "auto" : "smooth");
