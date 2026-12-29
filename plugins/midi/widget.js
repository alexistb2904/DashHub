const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, Icon, Empty, run, t } = window.DashHub;
const { useEffect, useRef, useState } = hooks;

const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const noteName = (n) => `${NAMES[n % 12]}${Math.floor(n / 12) - 1}`;
const isBlack = (n) => [1, 3, 6, 8, 10].includes(n % 12);
const device = (id) => state.value.midi?.devices?.[id || "default"];
const number = (value, fallback) => (Number.isFinite(Number(value)) && value !== "" && value !== null ? Number(value) : fallback);

// Each finger holds the key under it. Sliding to another key lets the first one go, and nothing stays down when the widget leaves the screen.
function useFingers(w, channel) {
  const held = useRef(new Map());
  const [down, setDown] = useState(new Set());
  const lines = useRef({});
  // The release of a note waits for its press: sent together, they could arrive the other way round and leave it ringing.
  const send = (note, on) => {
    lines.current[note] = (lines.current[note] ?? Promise.resolve()).then(() =>
      run(w, "midi.hold", { device: w.device || "default", note, down: on, channel, velocity: number(w.velocity, 100) })
    );
  };
  const show = () => setDown(new Set(held.current.values()));
  const move = (id, note) => {
    const was = held.current.get(id);
    if (was === note) return;
    if (note === undefined) held.current.delete(id);
    else held.current.set(id, note);
    const others = [...held.current.entries()].filter(([k]) => k !== id).map(([, n]) => n);
    if (was !== undefined && !others.includes(was)) send(was, false);
    if (note !== undefined && !others.includes(note)) send(note, true);
    show();
  };
  useEffect(
    () => () => {
      for (const id of [...held.current.keys()]) move(id, undefined);
    },
    []
  );
  const at = (e) => {
    const el = document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-note]");
    return el && e.currentTarget.contains(el) ? Number(el.dataset.note) : undefined;
  };
  return {
    down,
    hands: {
      onPointerDown: (e) => {
        if (editing.value) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        move(e.pointerId, at(e));
      },
      onPointerMove: (e) => held.current.has(e.pointerId) && move(e.pointerId, at(e) ?? held.current.get(e.pointerId)),
      onPointerUp: (e) => move(e.pointerId, undefined),
      onPointerCancel: (e) => move(e.pointerId, undefined),
      onContextMenu: (e) => e.preventDefault(),
      onKeyDown: (e) => {
        const note = e.target.dataset?.note;
        if (note === undefined || e.repeat || editing.value || (e.key !== "Enter" && e.key !== " ")) return;
        e.preventDefault();
        move("key", Number(note));
      },
      onKeyUp: () => move("key", undefined),
      onfocusout: () => move("key", undefined),
    },
  };
}

function Notes({ w, children }) {
  const d = device(w.device);
  if (!d) return html`<${Empty} icon="piano" title=${t("midi.none_yet")} hint=${t("midi.setup_help")} />`;
  return children(d);
}

function Piano({ w }) {
  const channel = number(w.channel, 1);
  const { down, hands } = useFingers(w, channel);
  const start = Math.min(120, number(w.start, 48) - (number(w.start, 48) % 12));
  const keys = Array.from({ length: Math.min(4, Math.max(1, number(w.octaves, 2))) * 12 + 1 }, (_, i) => start + i).filter((n) => n < 128);
  const white = keys.filter((n) => !isBlack(n));
  return html`<${Notes} w=${w}>${(d) => {
    const lit = d.notes[channel] ?? {};
    const key = (
      n,
      cls,
      style
    ) => html`<button type="button" key=${n} data-note=${n} class=${`mid-${cls}${down.has(n) || lit[n] ? " on" : ""}`} style=${style} aria-label=${noteName(n)}>
      ${cls === "white" && n % 12 === 0 && html`<span>${noteName(n)}</span>`}</button>`;
    return html`<div class=${`mid-piano${d.online ? "" : " away"}`} data-noswipe role="group" aria-label=${t("midi.piano")} ...${hands}>
      ${white.map((n) => key(n, "white"))}
      ${keys.filter(isBlack).map((n) => key(n, "black", `left: ${(white.filter((x) => x < n).length / white.length) * 100}%; width: ${62 / white.length}%`))}
    </div>`;
  }}<//>`;
}

function Pads({ w }) {
  const channel = number(w.channel, 10);
  const { down, hands } = useFingers(w, channel);
  const [rows, cols] = (w.size || "4x4").split("x").map(Number);
  const start = number(w.start, 36);
  // The lowest note is at the bottom left, as on a pad controller.
  const notes = Array.from({ length: rows }, (_, r) => Array.from({ length: cols }, (_, c) => start + (rows - 1 - r) * cols + c)).flat();
  return html`<${Notes} w=${w}>${(d) => {
    const lit = d.notes[channel] ?? {};
    return html`<div class=${`mid-pads${d.online ? "" : " away"}`} data-noswipe role="group" aria-label=${t("midi.pads")} style=${`grid-template-columns: repeat(${cols}, minmax(0, 1fr))`} ...${hands}>
      ${notes.map((n) =>
        n < 128
          ? html`<button type="button" key=${n} data-note=${n} class=${`mid-pad${down.has(n) || lit[n] ? " on" : ""}`} aria-label=${noteName(n)}>
        ${w.names !== false && html`<span data-fit>${noteName(n)}</span>`}</button>`
          : html`<i key=${n} />`
      )}
    </div>`;
  }}<//>`;
}

function Bend({ w }) {
  const drag = useRef(null);
  const flight = useRef({ busy: false, next: null });
  const [value, setValue] = useState(0);
  const push = (v) => {
    const f = flight.current;
    if (f.busy) return void (f.next = v);
    f.busy = true;
    run(w, "midi.pitch_send", { device: w.device || "default", value: v, channel: number(w.channel, 1) }).finally(() => {
      f.busy = false;
      const next = f.next;
      f.next = null;
      if (next !== null) push(next);
    });
  };
  const set = (v) => {
    const next = Math.round(Math.max(-1, Math.min(1, v)) * 100) / 100;
    setValue(next);
    push(next);
  };
  const back = () => {
    if (drag.current !== null) {
      drag.current = null;
      set(0);
    }
  };
  return html`<${Notes} w=${w}>${(
    d
  ) => html`<div class=${`mid-bend${d.online ? "" : " away"}`} data-noswipe role="slider" tabIndex="0" aria-label=${t("midi.bend")} aria-orientation="vertical"
    aria-valuemin="-1" aria-valuemax="1" aria-valuenow=${value}
    onPointerDown=${(e) => {
      if (editing.value) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      drag.current = e.clientY;
    }}
    onPointerMove=${(e) => drag.current !== null && set((drag.current - e.clientY) / (e.currentTarget.clientHeight / 2))}
    onPointerUp=${back} onPointerCancel=${back}
    onKeyDown=${(e) => {
      const to = { ArrowUp: 1, ArrowDown: -1 }[e.key];
      if (to && !e.repeat && !editing.value) {
        e.preventDefault();
        drag.current = 0;
        set(to);
      }
    }} onKeyUp=${back}>
    <i style=${`transform: translateY(${-value * 100}%)`}><${Icon} name="grip" size=${20} /></i></div>`}<//>`;
}

registerWidget("midi.piano", Piano);
registerWidget("midi.pads", Pads);
registerWidget("midi.bend", Bend);
