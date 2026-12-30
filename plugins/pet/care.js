import { act, fresh, live } from "./game.js";

const { access, effect, live: state, now, online } = window.DashHub;
const KEY = "dashhub.pet";
const SEND_AFTER = 500;

export const canCare = () => access.value !== "view";
const listeners = new Set();
// `base` is what the PC had when this screen started to change it: the PC adds the difference to what it has by then.
// `sent` is a difference whose answer never came: it leaves again as it was, under the same id, so the PC never adds it twice.
let { base, mine, dirty, sent } = saved(),
  timer = 0,
  sending = false,
  shown;

function saved() {
  try {
    const kept = JSON.parse(localStorage.getItem(KEY));
    if (kept?.mine?.v) return kept;
  } catch {}
  return { base: null, mine: null, dirty: false, sent: null };
}

function keep() {
  try {
    localStorage.setItem(KEY, JSON.stringify({ base, mine, dirty, sent }));
  } catch {}
  for (const tell of listeners) tell();
}

const later = () => {
  clearTimeout(timer);
  timer = setTimeout(flush, SEND_AFTER);
};

async function flush() {
  if (sending || !dirty || !online.value || !canCare()) return;
  sending = true;
  if (!sent) {
    sent = { id: Date.now().toString(36) + Math.random().toString(36).slice(2), base: base ?? mine, now: mine };
    keep();
  }
  const answer = await fetch("/p/pet/sync", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(sent),
  })
    .then((r) => (r.ok ? r.json() : null))
    .catch(() => null);
  sending = false;
  if (!answer || !sent) return;
  dirty = mine !== sent.now;
  if (dirty) {
    base = sent.now;
    later();
  } else base = mine = answer;
  sent = null;
  keep();
}

// Read again every minute too, which sends what could not leave earlier.
effect(() => {
  const theirs = state.value.pet;
  if (dirty && canCare()) return online.value ? later() : undefined;
  if (!theirs?.v) return;
  base = mine = theirs;
  dirty = false;
  sent = null;
  keep();
});

/** The pet as it is now, on this screen. The PC may be off. */
export const pet = () => live((mine ??= fresh(now())), now(), shown);
/** The screen of an absent PC shows it even without a widget or a screensaver: its needs go down for as long as that lasts. */
export const showing = (on) => void (shown = on ? now() : undefined);

export function care(what, arg) {
  const done = act(pet(), what, arg, now());
  if (done.no) return done;
  mine = done.state;
  dirty = true;
  keep();
  later();
  return done;
}

export function onChange(tell) {
  listeners.add(tell);
  return () => listeners.delete(tell);
}
