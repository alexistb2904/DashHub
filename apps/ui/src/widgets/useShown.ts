import { useEffect, useState } from "preact/hooks";

// Timers only run while the tile is on screen: another page, a hidden tab or a screen gone to sleep costs nothing.
export function useShown(el: { current: HTMLElement | null }) {
	const [shown, setShown] = useState(true);
	useEffect(() => {
		const node = el.current;
		if (!node) return;
		let seen = true;
		const sync = () => setShown(seen && !document.hidden);
		const io = new IntersectionObserver(([e]) => {
			seen = e.isIntersecting;
			sync();
		});
		io.observe(node);
		document.addEventListener("visibilitychange", sync);
		return () => {
			io.disconnect();
			document.removeEventListener("visibilitychange", sync);
		};
	}, []);
	return shown;
}
