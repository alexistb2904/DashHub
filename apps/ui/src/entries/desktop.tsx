import "../core/legacy";
import { render } from "preact";
import "../styles/deck.css";
import "../styles/desktop.css";
import "../core/fit";
import "../widgets/core";
import "../widgets/CustomHtml";
import "../widgets/Gallery";
import "../widgets/Mixer";
import "../widgets/OpenWindows";
import "../widgets/Video";
import "../widgets/Stack";
import "../widgets/charts";
import "../widgets/plot";
import "../widgets/pc";
import { openNewTabLinks } from "../core/server";
import { connect, desktopOptions, loadPlugins } from "../core/store";
import { DesktopPage } from "../hub/DesktopPage";

/** What widgets draw by themselves follows the pace the owner chose, not the monitor's. */
function capFrames() {
	const next = window.requestAnimationFrame.bind(window);
	const waiting = new Map<number, FrameRequestCallback>();
	let id = 0,
		due = 0,
		asked = false;
	const tick = (now: number) => {
		asked = false;
		const fps = desktopOptions.value?.fps;
		if (fps && now < due - 2) return ask();
		// Counted from the frame that was due, or 60 would come out as 37 on a 75 Hz monitor.
		due = fps ? Math.max(due + 1000 / fps, now) : 0;
		const draws = [...waiting.values()];
		waiting.clear();
		for (const draw of draws) {
			try {
				draw(now);
			} catch (e) {
				reportError(e);
			}
		}
	};
	const ask = () => {
		if (!asked) next(tick);
		asked = true;
	};
	window.requestAnimationFrame = (draw) => {
		waiting.set(++id, draw);
		ask();
		return id;
	};
	window.cancelAnimationFrame = (which) => void waiting.delete(which);
}

capFrames();
openNewTabLinks();
const field = (e: Event) => (e.target as Element | null)?.closest?.("input, textarea, [contenteditable]");
addEventListener("contextmenu", (e) => void (field(e) || e.preventDefault()));
addEventListener("wheel", (e) => void (e.ctrlKey && e.preventDefault()), { passive: false });
for (const type of ["dragover", "drop"]) addEventListener(type, (e) => e.preventDefault());
await loadPlugins().catch(console.error);
connect();
render(<DesktopPage />, document.getElementById("app")!);
