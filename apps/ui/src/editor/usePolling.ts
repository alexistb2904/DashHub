import { useEffect } from "preact/hooks";

/** Reads once, then again every `every` ms while the page is visible. */
export function usePolling(read: () => unknown, every: number) {
	useEffect(() => {
		void read();
		const id = setInterval(() => {
			if (!document.hidden) void read();
		}, every);
		return () => clearInterval(id);
	}, []);
}
