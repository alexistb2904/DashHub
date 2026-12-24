import { render } from "preact";
import { editorColor, openNewTabLinks } from "./core/server";
import { applyAccent, connect, editing, loadPlugins } from "./core/store";
import { CommandPalette } from "./edit/CommandPalette";
import { Editor } from "./edit/Editor";
import "./core/fit";
import "./styles/deck.css";
import "./styles/edit.css";
import "./widgets/charts";
import "./widgets/pc";
import "./widgets/core";
import "./widgets/Gallery";
import "./widgets/Mixer";
import "./widgets/OpenWindows";
import "./widgets/Video";
import "./widgets/Stack";

// Set before the first paint, so the editor does not fade in from the default red.
applyAccent(editorColor());
editing.value = true;
openNewTabLinks();
await loadPlugins().catch(console.error);
connect();
render(
	<>
		<Editor />
		<CommandPalette />
	</>,
	document.getElementById("app")!
);
