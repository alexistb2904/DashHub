import { useEffect, useState } from "preact/hooks";

/** The value once it has stopped changing for `ms`. */
export function useSettled<T>(value: T, ms: number): T {
	const [settled, setSettled] = useState(value);
	useEffect(() => {
		const id = setTimeout(() => setSettled(() => value), ms);
		return () => clearTimeout(id);
	}, [value]);
	return settled;
}
