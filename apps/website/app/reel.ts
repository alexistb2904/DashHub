import { useEffect, useState } from "react";
import { START, type Pc } from "./stage.ts";

/** The hero of a phone plays by itself: a finger touches the deck, and the PC answers. `tap` is where it lands, in shares of the phone's screen (see demo/capture/hero.py). */
type Beat = { id: string; tap: [number, number]; drag?: boolean; before?: Partial<Pc>; after: Partial<Pc> };

export const BEATS: Beat[] = [
	{ id: "start", tap: [0.27, 0.36], after: { asked: "app:elden-ring.webp", times: 1 } },
	{ id: "music", tap: [0.8, 0.42], after: { title: "Viva La Vida", artist: "Coldplay", art: "/home/covers/viva-la-vida.webp", next: "Sunflower", pos: 1, dur: 241 } },
	{ id: "home", tap: [0.1, 0.17], drag: true, after: { lamp: 0 } },
	{ id: "agents", tap: [0.27, 0.53], before: { agent: "ask" }, after: { agent: "done" } },
	{ id: "discord", tap: [0.24, 0.61], after: { muted: true } },
];

/** What the PC shows. Its screen is empty until the finger opens the game. */
export const frame = ({ id, before, after }: Beat, done: boolean) => ({ chapter: id === "start" && !done ? "" : id, pc: { ...START, ...before, ...(done && after) } });

export const picture = (lang: string, id: string, done: boolean) => `/home/reel/${lang}-${id}${done && id !== "start" ? "-after" : ""}.webp`;

const REACH_MS = 1900;
const LOOK_MS = 3400;

/** It starts on its last picture, the game on the PC, so the page says it all before anything moves. A choice by the visitor plays once, then stays. */
export function useReel(seen: boolean) {
	const [on, setOn] = useState(false);
	const [moves, setMoves] = useState(false);
	const [at, setAt] = useState(0);
	const [done, setDone] = useState(true);
	const [held, setHeld] = useState(false);

	useEffect(() => {
		const phone = matchMedia("(max-width: 599px)");
		const still = matchMedia("(prefers-reduced-motion: reduce)");
		const read = () => {
			setOn(phone.matches);
			setMoves(!still.matches);
		};
		read();
		phone.addEventListener("change", read);
		still.addEventListener("change", read);
		return () => {
			phone.removeEventListener("change", read);
			still.removeEventListener("change", read);
		};
	}, []);

	useEffect(() => {
		if (!on || !moves || !seen || (done && held)) return;
		const next = () => {
			if (!done) return setDone(true);
			setAt((at + 1) % BEATS.length);
			setDone(false);
		};
		const id = setTimeout(next, done ? LOOK_MS : REACH_MS);
		return () => clearTimeout(id);
	}, [on, moves, seen, at, done, held]);

	const pick = (i: number) => {
		setHeld(true);
		setAt(i);
		setDone(!moves);
	};
	return { on, at, done, pick, beat: BEATS[at] };
}
