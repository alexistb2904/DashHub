// One shared widget, drawn by the real Hub code on demo data for the site's widget pages and cards.
// The page that frames it, as widget.html#name, sends { widget } once this page says it is ready, and hears back whether it could be drawn.
import "./font.css";
import "./mock";
import "../../web/src/core/legacy";
import { render } from "preact";
import "../../web/src/styles/deck.css";
import "../../web/src/core/fit";
import "../../web/src/widgets/core";
import "../../web/src/widgets/Gallery";
import "../../web/src/widgets/Mixer";
import "../../web/src/widgets/Video";
import "../../web/src/widgets/Stack";
import "../../web/src/widgets/charts";
import "../../web/src/widgets/pc";
import { widgetFor } from "../../web/src/core/registry";
import { connect, deck, loadPlugins, type Widget } from "../../web/src/core/store";
import { tileStyle, useTheme } from "../../web/src/deck/Deck";
import { untrusted } from "./untrusted";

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

await loadPlugins().catch(console.error);
connect();

addEventListener("message", (e) => {
	if (e.origin !== location.origin || !e.data || !("widget" in e.data)) return;
	const w = untrusted(e.data.widget, e.data.code === true) as Widget | null;
	if (!w || !widgetFor(w.type)) return tell({ drawn: false });
	render(<View w={w} />, document.getElementById("app")!);
	const wait = setInterval(() => deck.value && (clearInterval(wait), requestAnimationFrame(() => tell({ drawn: true }))), 50);
});
tell({ ready: true });
