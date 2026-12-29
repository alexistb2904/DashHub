import assert from "node:assert/strict";
import { saverAt, within, worksAlone } from "../../src/hub/idle.ts";

const at = (h, m = 0) => new Date(2026, 0, 1, h, m);
assert.ok(within(at(23), "23:00", "07:00") && within(at(3), "23:00", "07:00") && within(at(6, 59), "23:00", "07:00"), "a range across midnight");
assert.ok(!within(at(7), "23:00", "07:00") && !within(at(22, 59), "23:00", "07:00"), "the end is outside");
assert.ok(within(at(12), "09:00", "18:00") && !within(at(18), "09:00", "18:00") && !within(at(8), "09:00", "18:00"), "a range within a day");

const idle = { seconds: 90, level: 0.6 };
assert.equal(saverAt(idle, at(12)), "dim", "a deck from before screensavers only dims");
assert.equal(saverAt({ ...idle, mode: "photos" }, at(12)), "photos");
const night = { ...idle, mode: "photos", night: { mode: "black", from: "23:00", to: "07:00" } };
assert.equal(saverAt(night, at(12)), "photos");
assert.equal(saverAt(night, at(1)), "black");
assert.equal(saverAt(night, at(12), "clock"), "clock", "a screen's own choice replaces the day");
assert.equal(saverAt(night, at(1), "clock"), "black", "the night wins on every screen");
const offline = new Set(["pet.home"]);
const alone = (w) => worksAlone(w, offline);
assert.ok(alone({ type: "clock" }) && alone({ type: "pet.home" }) && alone({ type: "text", text: "Back soon" }));
assert.ok(!alone({ type: "text", text: "{{system.cpu}} %" }) && !alone({ type: "button" }) && !alone({ type: "media.player" }), "what reads the PC does not");
assert.ok(alone({ type: "stack", children: [{ type: "clock" }] }) && !alone({ type: "stack", children: [{ type: "clock" }, { type: "gauge" }] }) && !alone({ type: "stack" }));
console.log("idle: ok");
