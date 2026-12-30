import "../core/legacy";
// Before core/appearance.ts, which adds the theme's own sheet: under Vite's dev server the last one added wins.
import "../styles/deck.css";
import "../styles/edit.css";
import "../styles/direct.css";
import "../styles/setup.css";
import { render } from "preact";
import { applyAccent } from "../core/appearance";
import { editorColor, openNewTabLinks } from "../core/server";
import { connect, editing, loadPlugins } from "../core/store";
import { Setup } from "../setup/Setup";
import "../widgets/charts";
import "../widgets/plot";
import "../widgets/pc";
import "../widgets/core";
import "../widgets/CustomHtml";
import "../widgets/Gallery";
import "../widgets/Mixer";
import "../widgets/OpenWindows";
import "../widgets/Stack";
import "../widgets/Video";

// Set before the first paint, so the editor does not fade in from the default red.
applyAccent(editorColor());
editing.value = true;
openNewTabLinks();
if (!CSS.supports("container-type", "inline-size")) await import("container-query-polyfill").catch(console.error);
await loadPlugins().catch(console.error);
connect();
render(<Setup />, document.getElementById("app")!);
