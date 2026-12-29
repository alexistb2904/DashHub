// The real Hub on demo data. With ?stage, the landing page drives it and hears back what the visitor does:
// in  { page }, { approval }, { accent }, { mode }, { run }, { set: [path, value] }, { paused }
// out { state, now }, { page }, { touch }, each with stage: true
import "./font.css";
import "./stage.css";
import { dropApproval, pause, requestApproval, run, setPath, setTheme, stage, watchState } from "./mock";
import { closeSheet, goToPage, now, pageIndex, shownPages } from "../../ui/src/core/store";
import "../../ui/src/entries/hub.tsx";

const SHARED = ["media", "discord", "sonar", "windows", "agents_approvals", "obs", "obs_time", "homeassistant_entities", "system", "pc"];

if (stage && parent !== window) {
  document.documentElement.dataset.stage = "";
  // The last page either side named: only the visitor's own moves are worth telling.
  let told = "";
  // Tagged, because WebKit can name the parent as the source of what this frame sends.
  const tell = (message: object) => parent.postMessage({ stage: true, ...message }, location.origin);
  addEventListener("message", (e) => {
    if (e.origin !== location.origin || e.source !== parent) return;
    const { page, approval, accent, mode, run: action, set, paused } = e.data ?? {};
    if (typeof page === "string") {
      closeSheet();
      told = page;
      goToPage(page);
    }
    if (approval) requestApproval();
    else if (approval === false) dropApproval();
    if (typeof accent === "string") setTheme({ accent });
    if (typeof mode === "string") setTheme({ mode });
    if (typeof action?.do === "string") run([action]);
    if (Array.isArray(set)) setPath(set[0].split("."), set[1]);
    if (typeof paused === "boolean") pause(paused);
  });
  for (const type of ["pointerdown", "pointermove", "keydown"]) addEventListener(type, (e) => (type !== "pointermove" || (e as PointerEvent).buttons) && tell({ touch: true }), true);
  const share = (slice: Record<string, any>) => {
    const state = Object.fromEntries(SHARED.filter((k) => k in slice).map((k) => [k, slice[k]]));
    if (Object.keys(state).length) tell({ state, now: now() });
  };
  // The first page comes with the deck, once the clock is set.
  let shared = false;
  const report = () => {
    const page = shownPages.value[pageIndex.value];
    if (!page) return;
    if (!shared) watchState(share);
    shared = true;
    if (page.id !== told) tell({ page: page.id });
    told = page.id;
  };
  shownPages.subscribe(report);
  pageIndex.subscribe(report);
}
