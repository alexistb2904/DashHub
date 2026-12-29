import { useEffect, useState } from "preact/hooks";

export function useClock(on: boolean, every = 1000) {
	const [now, setNow] = useState(() => new Date());
	useEffect(() => {
		if (!on) return;
		setNow(new Date());
		const id = setInterval(() => setNow(new Date()), every);
		return () => clearInterval(id);
	}, [on, every]);
	return now;
}
