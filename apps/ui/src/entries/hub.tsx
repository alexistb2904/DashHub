import "../core/legacy";
import { render } from "preact";
import "../styles/deck.css";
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
import { Deck } from "../hub/Deck";
import { stayOnCast } from "../hub/castReceiver";
import { effect } from "@preact/signals";
import { access, api, connect, deck, loadPlugins, pageIndex, shownPages, watchLink } from "../core/store";
import { homeScreen } from "../core/homescreen";

// This module runs, so the browser is recent enough: a slow start must not show the "too old" page.
document.querySelector(".too-old")?.remove();
if (!CSS.supports("container-type", "inline-size")) await import("container-query-polyfill").catch(console.error);
await loadPlugins().catch(console.error);
homeScreen();
connect(true);
watchLink();
effect(() => {
	const page = shownPages.value[pageIndex.value];
	if (page && access.value !== "view" && deck.value?.apis?.some((a) => a.open)) void api("POST", "/api/feeds/open", { page: page.id }).catch(() => {});
});
render(<Deck />, document.getElementById("app")!);
stayOnCast();
