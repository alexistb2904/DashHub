import { render } from "preact";
import "./styles/deck.css";
import "./styles/edit.css";
import "./widgets/core";
import "./widgets/charts";
import { connect, editing, loadPlugins } from "./core/store";
import { Editor } from "./edit/Editor";
import { editorColor, openNewTabLinks } from "./core/server";

// Set before the first paint, so the editor does not fade in from the default red.
document.documentElement.style.setProperty("--accent-raw", editorColor() ?? "");
editing.value = true;
openNewTabLinks();
await loadPlugins().catch(console.error);
connect();
render(<Editor />, document.getElementById("app")!);
