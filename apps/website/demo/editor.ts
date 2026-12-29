import "./font.css";
import "./demo.css";
import { resetDemo } from "./mock";
import { REMIX } from "../../ui/src/core/remix";
import "../../ui/src/entries/edit.tsx";

const icon = (name: string) => `<svg class="icon" viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true"><path d="${REMIX[name]}"/></svg>`;

const bar = document.getElementById("demo-bar")!;
bar.innerHTML = `
  <a class="demo-back" href="/">${icon("chevron-left")}DashHub</a>
  <p class="demo-note"><strong>Demo editor.</strong> The data is made up and your changes stay in this browser.</p>
  <button type="button" class="btn ghost" data-do="hub" aria-label="Open the Hub" title="Opens the Hub in its own window. It follows your edits as you make them.">${icon("monitor")}<span>Open the Hub</span></button>
  <button type="button" class="btn ghost" data-do="reset" aria-label="Start over">${icon("repeat")}<span>Start over</span></button>
  <a class="btn primary" href="/download">${icon("download")}Get DashHub</a>`;
bar.addEventListener("click", (e) => {
  const action = (e.target as HTMLElement).closest("button")?.dataset.do;
  if (action === "hub") window.open("hub.html", "dashhub-hub", "popup,width=1024,height=600");
  if (action === "reset") resetDemo();
});
