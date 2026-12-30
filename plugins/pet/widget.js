import { Face } from "./face.js";

const { html, openSheet, registerFace, registerWidget } = window.DashHub;

registerFace("pet", Face);
registerWidget("pet.home", ({ w }) => html`<${Face} mode="tile" onOpen=${(start) => openSheet(Face, { start, opened: Date.now() }, w.id)} />`);
