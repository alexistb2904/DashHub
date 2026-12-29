import { useRef } from "preact/hooks";

/** Sends the values of a drag. One request at a time, the latest value wins: a slow device never gets an older value after the last one. */
export function useLatest(run: (value: number) => Promise<unknown>) {
	const flight = useRef<{ busy: boolean; next: number | null }>({ busy: false, next: null });
	const push = (v: number) => {
		const f = flight.current;
		if (f.busy) {
			f.next = v;
			return;
		}
		f.busy = true;
		run(v).finally(() => {
			f.busy = false;
			const next = f.next;
			f.next = null;
			if (next !== null) push(next);
		});
	};
	return push;
}
