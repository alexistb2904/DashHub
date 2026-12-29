const { html, hooks, live: state = window.DashHub.state, access, registerWidget, run, t, locale, Key, Icon, Empty, TextField, openSheet } = window.DashHub;
const { useState, useEffect, useRef, useMemo } = hooks;
const WAIT = 60_000;

let short;
function count(value) {
  if (typeof value !== "number") return value ?? "–";
  if (value < 100_000) return value.toLocaleString(locale());
  short ??= new Intl.NumberFormat(locale(), { notation: "compact", maximumFractionDigits: 1 });
  return short.format(value);
}

function Trend({ values }) {
  const path = useMemo(() => {
    const low = Math.min(...values),
      span = Math.max(...values) - low || 1;
    return values.map((v, i) => `${((i / (values.length - 1)) * 100).toFixed(1)} ${(28 - ((v - low) / span) * 26).toFixed(1)}`).join("L");
  }, [values.join()]);
  return html`
    <svg class="lv-trend" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">
      <path class="lv-area" d=${`M0 30L${path}L100 30Z`} /><path class="lv-curve" d=${`M${path}`} />
    </svg>`;
}

function register(id, { text: words, more, quiet, seen = "", note = () => "", writes = () => true }) {
  const away = () => html`<${Empty} icon=${id} title=${t(words.away)} hint=${t(words.awayHint)} />`;

  function Live({ w }) {
    const s = state.value[id];
    if (!s?.connected) return away();
    const stats = more(s).filter(([, value]) => value != null);
    const [icon, value, label] = s.live || !stats.length ? ["eye", s.viewers, words.viewers] : stats.shift();
    return html`
      <div class="lv-live">
        ${s.live && w.trend !== false && s.trend?.length > 2 && html`<${Trend} values=${s.trend} />`}
        <div class="lv-top">
          <span class=${`lv-pill${s.live ? " on" : ""}`}>${s.live && html`<${Icon} name="broadcast" size=${15} />`}${s.live ? (s.uptime ?? "0:00") : t(words.off)}</span>
          <${Icon} name=${id} size=${22} />
        </div>
        <div class="lv-main">
          <span class="lv-count" data-fit>${count(value)}</span>
          <span class="lv-label"><${Icon} name=${icon} size=${16} />${t(label)}</span>
        </div>
        ${s.title && html`<div class="lv-title">${s.title}</div>`}
        ${(s.game || s.category) && html`<div class="lv-game">${s.game || s.category}</div>`}
        ${
          !!stats.length &&
          html`<div class="lv-stats">${stats.map(
            ([icon, value, label]) => html`
          <span key=${label} class="lv-stat"><${Icon} name=${icon} size=${16} /><b>${count(value)}</b><span>${t(label)}</span></span>`
          )}</div>`
        }
      </div>`;
  }

  function Line({ m, pick }) {
    this.shouldComponentUpdate = (next) => next.pick !== this.props.pick || next.m.text !== this.props.m.text || next.m.tag !== this.props.m.tag;
    const said = html`
      <span class="lv-name" style=${m.color ? { "--c": m.color } : undefined}>${m.name}</span>${" "}
      ${m.tag && html`<span class="lv-tag">${m.tag}</span>`}${" "}<span>${m.text}</span>`;
    return html`<li class=${m.tag ? "lv-paid" : ""}>${pick ? html`<button type="button" class="lv-line" onClick=${() => pick(m)}>${said}</button>` : html`<div class="lv-line">${said}</div>`}</li>`;
  }

  function PersonSheet({ w, m, done, close }) {
    const [sure, setSure] = useState(false);
    const act = async (what) => {
      if (what === "ban" && !sure) return setSure(true);
      if (await run(w, `${id}.moderate`, { what, message: m.id, user: m.user })) {
        done();
        close();
      }
    };
    return html`
      <div class="sheet-body lv-sheet">
        <h2 class="sheet-title">${m.name}</h2>
        <p class="lv-said">${m.text || m.tag}</p>
        <div class="lv-actions">
          ${["delete", "timeout", "ban"].map((what) => {
            const label = t(what === "ban" && sure ? words.sure : words[what]);
            return html`<${Key} key=${what} class=${`lv-go${what === "ban" ? " lv-bad" : ""}`} label=${label} onPress=${() => act(what)}>${label}<//>`;
          })}
        </div>
      </div>`;
  }

  function WriteSheet({ w, close }) {
    const [text, setText] = useState("");
    const send = async () => {
      if (text.trim() && (await run(w, `${id}.chat`, { text: text.trim() }))) close();
    };
    return html`
      <div class="sheet-body lv-sheet">
        <h2 class="sheet-title">${t(words.chat)}</h2>
        <${TextField} class="lv-field" value=${text} onInput=${setText} label=${t(words.write)} placeholder=${t(words.write)}
          onKeyDown=${(e) => e.key === "Enter" && (e.preventDefault(), send())} />
        <div class="lv-actions">
          <${Key} class="lv-go" label=${t("hub.confirm_cancel")} onPress=${close}>${t("hub.confirm_cancel")}<//>
          <${Key} class="lv-go lv-send" label=${t("hub.send_answer")} onPress=${send}>${t("hub.send_answer")}<//>
        </div>
      </div>`;
  }

  function useSeen(box) {
    useEffect(() => {
      if (!seen || !box.current) return;
      let shown = false;
      const tell = () => shown && document.visibilityState === "visible" && fetch(seen).catch(() => {});
      const watch = new IntersectionObserver(([e]) => {
        shown = e.isIntersecting;
        tell();
      });
      watch.observe(box.current);
      const timer = setInterval(tell, 40_000);
      document.addEventListener("visibilitychange", tell);
      return () => {
        watch.disconnect();
        clearInterval(timer);
        document.removeEventListener("visibilitychange", tell);
      };
    }, []);
  }

  function Chat({ w }) {
    const s = state.value[id],
      now = state.value[`${id}_chat`] ?? [];
    const [held, hold] = useState(null);
    const box = useRef(null),
      list = useRef(null);
    const latest = () => {
      hold(null);
      if (list.current) list.current.scrollTop = 0;
    };
    useSeen(box);
    // A wall screen nobody touches any more goes back to the newest messages by itself.
    useEffect(() => {
      if (!held) return;
      const timer = setTimeout(latest, WAIT);
      return () => clearTimeout(timer);
    }, [held]);
    const mine = access.value !== "view",
      lines = held ?? now;
    const pick = useMemo(() => (s?.moderate && mine ? (m) => openSheet(PersonSheet, { w, m, done: latest }) : null), [s?.moderate, mine, w]);
    const drawn = useMemo(() => lines.map((m) => html`<${Line} key=${m.id} m=${m} pick=${pick} />`), [lines, pick]);
    const [title, hint] = s?.connected ? quiet(s) : [];
    const told = s?.connected ? note(s) : "";
    return html`
      <div class="lv-chat" ref=${box}>
        ${
          !s?.connected
            ? away()
            : html`
          ${told && html`<p class="lv-note">${told}</p>`}
          <div class="lv-room">
            ${
              lines.length
                ? html`
              <div class="lv-scroll" ref=${list} role="log" aria-label=${t(words.chat)}
                onScroll=${(e) => (e.currentTarget.scrollTop < -60 ? held || hold(now) : held && hold(null))}><ul>${drawn}</ul></div>`
                : html`<${Empty} icon="chat" title=${t(title)} hint=${hint && t(hint)} />`
            }
            ${held && html`<${Key} class="lv-latest" label=${t(words.latest)} onPress=${latest}><${Icon} name="chevron-down" size=${18} />${t(words.latest)}<//>`}
          </div>
          ${
            mine &&
            w.write !== false &&
            writes(s) &&
            html`
            <${Key} class="lv-write" label=${t(words.write)} onPress=${() => openSheet(WriteSheet, { w })}><${Icon} name="chat" size=${18} />${t(words.write)}<//>`
          }`
        }
      </div>`;
  }

  registerWidget(`${id}.live`, Live);
  registerWidget(`${id}.chat`, Chat);
}

window.DashHub.channel = { register };
