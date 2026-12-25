import "./core/legacy";
import { render } from "preact";
import { editorColor, openNewTabLinks } from "./core/server";
import { applyAccent, connect, editing, loadPlugins } from "./core/store";
import { Setup } from "./setup/Setup";
import "./styles/deck.css";
import "./styles/edit.css";
import "./styles/setup.css";

// Set before the first paint, so the editor does not fade in from the default red.
applyAccent(editorColor());
editing.value = true;
openNewTabLinks();
if (!CSS.supports("container-type", "inline-size")) await import("container-query-polyfill").catch(console.error);
await loadPlugins().catch(console.error);
connect();
render(<Setup />, document.getElementById("app")!);
