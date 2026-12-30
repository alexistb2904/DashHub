// One shared widget, drawn by the real Hub code on demo data for the site's widget pages and cards.
// The page that frames it, as widget.html#name, sends { widget } once this page says it is ready, and hears back whether it could be drawn.
import "./font.css";
import { onlyCodeOf } from "./mock";
import "../../ui/src/core/legacy";
import { render } from "preact";
import "../../ui/src/styles/deck.css";
import "../../ui/src/core/fit";
import "../../ui/src/widgets/core";
import "../../ui/src/widgets/CustomHtml";
import "../../ui/src/widgets/Gallery";
import "../../ui/src/widgets/Mixer";
import "../../ui/src/widgets/Video";
import "../../ui/src/widgets/Stack";
import "../../ui/src/widgets/charts";
import "../../ui/src/widgets/plot";
import "../../ui/src/widgets/pc";
import { useTheme } from "../../ui/src/core/appearance";
import { widgetFor } from "../../ui/src/core/registry";
import { connect, deck, loadPlugins, type Widget } from "../../ui/src/core/store";
import { extensionsOf, untrusted } from "./untrusted";
import { tileStyle } from "../../ui/src/hub/PageGrid";

// WebKit can name the parent itself as the source of a message sent later, so each message carries the name the parent gave this frame.
const tell = (msg: Record<string, unknown>) => parent.postMessage({ dashhub: "preview", frame: decodeURIComponent(location.hash.slice(1)), ...msg }, location.origin);

function View({ w }: { w: Widget }) {
	useTheme(deck.value);
	const Component = widgetFor(w.type);
	if (!Component || !deck.value) return null;
	const cols = Math.min(8, Math.max(1, w.w)),
		rows = Math.min(8, Math.max(1, w.h));
	return (
		<div class="tile" data-type={w.type} style={{ ...tileStyle(w), aspectRatio: `${cols} / ${rows}`, width: `min(72vw, ${(72 * cols) / rows}vh)` }}>
			<Component w={w} />
		</div>
	);
}

let connected = false;
let last = 0;
addEventListener("message", async (e) => {
	if (e.origin !== location.origin || !e.data || !("widget" in e.data)) return;
	const w = untrusted(e.data.widget, e.data.code === true) as Widget | null;
	const turn = ++last;
	if (w) {
		onlyCodeOf(extensionsOf(w));
		await loadPlugins().catch(console.error);
		if (turn !== last) return;
		if (!connected) ((connected = true), connect());
	}
	if (!w || !widgetFor(w.type)) return tell({ drawn: false });
	render(<View w={w} />, document.getElementById("app")!);
	const wait = setInterval(() => deck.value && (clearInterval(wait), requestAnimationFrame(() => tell({ drawn: true }))), 50);
});
tell({ ready: true });
