import "../core/legacy";
// Before core/appearance.ts, which adds the theme's own sheet: under Vite's dev server the last one added wins.
import "../styles/deck.css";
import "../styles/edit.css";
import "../styles/desk.css";
import "../styles/direct.css";
import { render } from "preact";
import { applyAccent } from "../core/appearance";
import { editorColor, openNewTabLinks } from "../core/server";
import { connect, editing, loadPlugins, practicing } from "../core/store";
import { CommandPalette } from "../editor/CommandPalette";
import { Editor } from "../editor/Editor";
import "../core/fit";
import "../widgets/charts";
import "../widgets/plot";
import "../widgets/pc";
import "../widgets/core";
import "../widgets/CustomHtml";
import "../widgets/Gallery";
import "../widgets/Mixer";
import "../widgets/OpenWindows";
import "../widgets/Video";
import "../widgets/Stack";

// Set before the first paint, so the editor does not fade in from the default red.
applyAccent(editorColor());
editing.value = true;
openNewTabLinks();
if (!CSS.supports("container-type", "inline-size")) await import("container-query-polyfill").catch(console.error);
await loadPlugins().catch(console.error);
const Tour = practicing ? (await import("../editor/help/Tour")).startPractice() : null;
connect();
render(
	<>
		<Editor />
		<CommandPalette />
		{Tour && <Tour />}
	</>,
	document.getElementById("app")!
);
