const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, t, locale } = window.DashHub;

const covered = (el) => document.documentElement.dataset.covered && !el.closest(".saver");
const shown = (el) => Boolean(el) && !document.hidden && !covered(el) && el.closest(".page")?.getAttribute("aria-hidden") !== "true";
const number = (n, digits = 0) => Number(n || 0).toLocaleString(locale(), { maximumFractionDigits: digits });

function register(id, about) {
  const { Key, Icon, Empty, Feed } = window.DashHub;
  const off = (s, icon) => html`<${Empty} icon=${icon} ...${about.off(s)} />`;

  function Scenes({ w }) {
    const s = state.value[id];
    if (!s?.connected) return off(s, "video");
    if (!s.scenes.length) return html`<${Empty} icon="video" title=${t("shared.studio_no_scene")} />`;
    return html`
      <div class="studio-w">
        <div class="studio-scenes" data-noswipe>
          ${s.scenes.map(
            (name) => html`
            <${Key} key=${name} label=${name} active=${name === s.scene} class="studio-scene"
              onPress=${() => run(w, `${id}.scene`, { scene: name })}>
              <span class="studio-name" data-fit="0.8">${name}</span>
            <//>`
          )}
        </div>
        <div class="studio-marks">
          <span class=${`studio-mark${s.streaming ? " on" : ""}`} data-fit="0.8">${t(s.streaming ? "shared.studio_live" : "shared.studio_not_live")}</span>
          <span class=${`studio-mark${s.recording ? " on" : ""}`} data-fit="0.8">
            ${t(s.recording ? (s.paused ? "shared.studio_paused" : "shared.studio_recording") : "shared.studio_not_recording")}
          </span>
        </div>
      </div>`;
  }

  function Status() {
    const s = state.value[id];
    const st = state.value[`${id}_stats`] ?? {};
    const time = state.value[`${id}_time`] ?? {};
    if (!s?.connected) return off(s, "pulse");
    const warn = s.reconnecting
      ? t("shared.studio_reconnecting")
      : st.dropping_now
        ? t("shared.studio_dropping_frames", { n: number(st.dropping, 1) })
        : st.low_disk
          ? t("shared.studio_disk_almost_full")
          : "";
    const output = (on, icon, label, clock) => html`
      <div class=${`studio-out${on ? " on" : ""}`}>
        <span class="studio-out-label"><${Icon} name=${icon} size=${14} /><span data-fit="0.8">${label}</span></span>
        <span class="studio-out-time" data-fit>${clock || "00:00"}</span>
      </div>`;
    const stat = (label, value, high) => html`
      <div class=${`studio-stat${high ? " high" : ""}`}><dt data-fit="0.8">${label}</dt><dd data-fit>${value}</dd></div>`;
    const percent = (n) => t("shared.studio_percent", { n: number(n, 1) });
    return html`
      <div class="studio-card">
        <div class="studio-outs">
          ${output(s.streaming, "broadcast", t(s.streaming ? "shared.studio_live" : "shared.studio_not_live"), time.stream)}
          ${output(s.recording, "record", t(s.recording ? (s.paused ? "shared.studio_paused" : "shared.studio_recording") : "shared.studio_not_recording"), time.record)}
        </div>
        ${warn && html`<div class="studio-warn" role="status"><${Icon} name="alert" size=${16} /><span data-fit="0.8">${warn}</span></div>`}
        <dl class="studio-stats">
          ${
            st.dropped_pct !== undefined &&
            stat(t("shared.studio_dropped_frames"), t("shared.studio_percent_of", { n: number(st.dropped_pct, 1), count: number(st.dropped) }), st.dropping_now)
          }
          ${st.bitrate !== undefined && stat(t("shared.studio_bitrate"), t("shared.studio_kbps", { n: number(st.bitrate) }))}
          ${st.cpu !== undefined && stat(t("shared.studio_cpu"), percent(st.cpu))}
          ${st.fps !== undefined && stat(t("shared.studio_fps"), number(st.fps))}
          ${st.disk !== undefined && stat(t("shared.studio_disk_space"), t("shared.studio_gb", { n: number(st.disk, 1) }), st.low_disk)}
          ${st.render_pct !== undefined && stat(t("shared.studio_render_lag"), percent(st.render_pct))}
          ${st.encode_pct !== undefined && stat(t("shared.studio_encoding_lag"), percent(st.encode_pct))}
          ${st.memory !== undefined && stat(t("shared.studio_memory"), t("shared.studio_mb", { n: number(st.memory) }))}
        </dl>
      </div>`;
  }

  function useLevels(on, box) {
    const [levels, setLevels] = hooks.useState({});
    hooks.useEffect(() => {
      if (!on) return setLevels({});
      let alive = true;
      let timer = 0;
      const keep = (next) => alive && setLevels((was) => (JSON.stringify(was) === JSON.stringify(next) ? was : next));
      const read = async () => {
        if (shown(box.current)) {
          try {
            const answer = await fetch(`/p/${id}/levels`);
            if (alive && answer.ok) keep(await answer.json());
          } catch {
            keep({});
          }
        }
        if (alive) timer = setTimeout(read, 200);
      };
      read();
      return () => {
        alive = false;
        clearTimeout(timer);
      };
    }, [on]);
    return levels;
  }

  function Strip({ w, name, value, muted, level }) {
    const [local, setLocal] = hooks.useState(null);
    const drag = hooks.useRef(null);
    const hold = hooks.useRef(0);
    hooks.useEffect(() => () => clearTimeout(hold.current), []);
    const at = local ?? value;
    const set = (v, final) => {
      const next = Math.min(1, Math.max(0, v));
      setLocal(next);
      const d = drag.current;
      if (final || !d || Date.now() - d.sent > 90) {
        if (d) d.sent = Date.now();
        run(w, `${id}.set_volume`, { input: name, level: Math.round(next * 1000) / 10 });
      }
      clearTimeout(hold.current);
      if (final) hold.current = setTimeout(() => setLocal(null), 1200);
    };
    const moved = (e) => drag.current.value + (e.clientX - drag.current.from) / Math.max(40, e.currentTarget.clientWidth);
    return html`
      <div class=${`studio-strip${muted ? " muted" : ""}`}>
        <button class="studio-mute" aria-pressed=${muted}
          aria-label=${t(muted ? "shared.studio_unmute_name" : "shared.studio_mute_name", { name })}
          onClick=${() => !editing.value && run(w, `${id}.mute`, { input: name })}>
          <${Icon} name=${muted ? "volume-off" : "volume"} size=${20} />
        </button>
        <div class="studio-fader" data-noswipe role="slider" tabindex="0" aria-label=${t("shared.studio_volume_of_name", { name })}
          aria-valuemin="0" aria-valuemax="100" aria-valuenow=${Math.round(at * 100)}
          style=${{ "--v": `${at * 100}%`, "--l": level ?? 0 }}
          onPointerDown=${(e) => {
            if (editing.value) return;
            e.currentTarget.setPointerCapture(e.pointerId);
            drag.current = { from: e.clientX, value: at, sent: 0 };
          }}
          onPointerMove=${(e) => drag.current && set(moved(e), false)}
          onPointerUp=${(e) => {
            if (!drag.current) return;
            if (Math.abs(e.clientX - drag.current.from) > 3) set(moved(e), true);
            drag.current = null;
          }}
          onPointerCancel=${() => (drag.current = null)}
          onKeyDown=${(e) => {
            const step = { ArrowRight: 0.05, ArrowUp: 0.05, ArrowLeft: -0.05, ArrowDown: -0.05 }[e.key];
            if (step && !editing.value) set(at + step, true);
          }}>
          <span class="studio-fill" />
          <span class="studio-level" />
          <span class="studio-fader-name" data-fit="0.8">${name}</span>
          <span class="studio-fader-pct">${t(muted ? "shared.studio_muted" : "shared.studio_percent", { n: Math.round(at * 100) })}</span>
        </div>
      </div>`;
  }

  function Mixer({ w }) {
    const s = state.value[id];
    const box = hooks.useRef(null);
    const levels = useLevels(Boolean(s?.connected && s.meters) && !editing.value, box);
    if (!s?.connected) return off(s, "sliders");
    const picked = (w.inputs ?? []).map((x) => x?.value ?? x).filter((name) => name in s.volume);
    const names = picked.length ? picked : (s.mixer ?? []).filter((name) => name in s.volume);
    if (!names.length) return html`<${Empty} icon="sliders" title=${t("shared.studio_no_audio_source")} />`;
    return html`
      <div class="studio-mixer" ref=${box}>
        ${names.map(
          (name) => html`
          <${Strip} key=${name} w=${w} name=${name} value=${s.volume[name] ?? 0} muted=${Boolean(s.muted[name])} level=${levels[name]} />`
        )}
      </div>`;
  }

  function Monitor({ w }) {
    const s = state.value[id];
    const box = hooks.useRef(null);
    const [picture, setPicture] = hooks.useState("");
    const away = s?.connected ? about.monitor(s) : null;
    const on = Boolean(s?.connected) && !away && !editing.value;
    const source = w.source?.value ?? w.source ?? "";
    const view = w.view === "source" && !source ? "program" : w.view || "program";
    const every = Number(w.every) ? Math.max(0.25, Number(w.every)) * 1000 : 1000 / (Number(w.fps) || 30);
    hooks.useEffect(() => {
      if (!on) return;
      let alive = true;
      let asked = 0;
      let drawn = 0;
      let slot = 0;
      let seen = "";
      let changed = performance.now();
      const timers = {};
      const read = async (lane) => {
        let wait = 500;
        if (shown(box.current)) {
          const turn = ++asked;
          const fit = Math.min(1280, Math.ceil((box.current.clientWidth * Math.min(2, window.devicePixelRatio || 1)) / 160) * 160);
          wait = Math.max(every, 2000);
          try {
            const answer = await fetch(`/p/${id}/shot?view=${view}&source=${encodeURIComponent(source)}&w=${Number(w.resolution) || fit}&every=${Math.round(every)}&seen=${seen}`);
            if (answer.status === 200) {
              const next = new Image();
              next.src = URL.createObjectURL(await answer.blob());
              // A slow screen would never finish a picture that the next one replaces.
              await next.decode().catch((e) => {
                URL.revokeObjectURL(next.src);
                throw e;
              });
              if (alive && turn > drawn) {
                drawn = turn;
                seen = answer.headers.get("X-Shot") ?? "";
                changed = performance.now();
                setPicture(next.src);
              } else URL.revokeObjectURL(next.src);
            }
            if (answer.ok) {
              const now = performance.now();
              // A picture that has not moved for a second is looked at less often, until it moves again.
              slot = Math.max(now, slot + (now - changed > 1000 ? Math.max(every, 100) : every));
              wait = slot - now;
            }
          } catch {}
        }
        if (alive) timers[lane] = setTimeout(read, wait, lane);
      };
      // Two at once, so the time on the network does not lower the rate.
      read(0);
      if (every < 200) timers[1] = setTimeout(read, every, 1);
      return () => {
        alive = false;
        Object.values(timers).forEach(clearTimeout);
      };
    }, [on, view, source, every, w.resolution]);
    hooks.useEffect(() => () => URL.revokeObjectURL(picture), [picture]);
    if (!s?.connected) return off(s, "monitor");
    if (editing.value) return html`<${Empty} icon="monitor" title=${t("shared.studio_monitor")} hint=${t("shared.studio_monitor_hint")} />`;
    if (away) {
      const why = html`<${Empty} icon="camera" title=${away.title} hint=${away.hint} />`;
      return away.start ? html`<${Key} class="studio-start" label=${away.title} onPress=${() => run(w, `${id}.virtualcam`, { mode: "start" })}>${why}<//>` : why;
    }
    const label = view === "source" ? source : t(view === "preview" && s.preview ? "shared.studio_preview" : "shared.studio_program");
    return html`
      <div class="studio-monitor" ref=${box}>
        ${picture && html`<img class="studio-picture" alt=${label} src=${picture} />`}
        <span class="studio-tag" data-fit="0.8">${label}</span>
        ${s.streaming && html`<span class="studio-tag on live" data-fit="0.8">${t("shared.studio_live")}</span>`}
        ${s.recording && html`<span class="studio-tag on rec" data-fit="0.8">${t(s.paused ? "shared.studio_paused" : "shared.studio_recording")}</span>`}
      </div>`;
  }

  function Events() {
    return html`<${Feed} items=${state.value[`${id}_feed`]} empty=${about.feed(state.value[id])} />`;
  }

  registerWidget(`${id}.scenes`, Scenes);
  registerWidget(`${id}.status`, Status);
  registerWidget(`${id}.mixer`, Mixer);
  registerWidget(`${id}.events`, Events);
  if (about.monitor) registerWidget(`${id}.monitor`, Monitor);
}

window.DashHub.studio = { register };
