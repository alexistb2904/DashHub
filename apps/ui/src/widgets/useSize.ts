import { useLayoutEffect, useRef, useState } from "preact/hooks";

export function useSize() {
	const ref = useRef<HTMLSpanElement>(null);
	const [size, setSize] = useState({ width: 0, height: 0 });
	useLayoutEffect(() => {
		const el = ref.current;
		if (!el) return;
		const watch = new ResizeObserver(([entry]) => {
			const { width, height } = entry.contentRect;
			setSize((old) => (old.width === width && old.height === height ? old : { width, height }));
		});
		watch.observe(el);
		return () => watch.disconnect();
	}, []);
	return [ref, size] as const;
}
