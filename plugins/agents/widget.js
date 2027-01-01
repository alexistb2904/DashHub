import { fitRace, fitTeam, leadLook, leftOf, lookOf, moodOf, shareOf, show, stuck, wallOf } from "./team.js";

const {
  html,
  hooks,
  live: state = window.DashHub.state,
  editing,
  access,
  run,
  registerWidget,
  registerOpener,
  Icon,
  openSheet,
  closeSheet,
  Approval,
  Markdown,
  TextField,
  t,
  locale,
  now,
  Empty,
} = window.DashHub;

const STATUS = {
  approval: "agents.who_is_waiting_for_permission",
  waiting: "agents.who_is_waiting_for_your_answer",
  error: "agents.who_stopped_on_an_error",
  working: "agents.who_is_working",
  done: "agents.who_is_done",
  idle: "agents.who_is_idle",
  ended: "agents.who_session_ended",
};
const status = (s) => t(STATUS[s.status], { who: NAMES[s.agent] });
const NAMES = {
  claude: "Claude",
  codex: "Codex",
  copilot: "Copilot",
  gemini: "Gemini",
  cursor: "Cursor",
  muse: "Muse",
  antigravity: "Antigravity",
  opencode: "OpenCode",
  amp: "Amp",
  hermes: "Hermes",
  grok: "Grok",
  qwen: "Qwen",
  workbuddy: "WorkBuddy",
  zcode: "ZCode",
  kiro: "Kiro",
  kimi: "Kimi",
  vibe: "Vibe",
  cline: "Cline",
  commandcode: "Command Code",
  droid: "Droid",
  auggie: "Auggie",
  pi: "Pi",
};
const machineName = (m) => (m.startsWith("wsl:") ? t("agents.wsl_name", { name: m.slice(4) }) : m);
const ATTENTION = ["approval", "waiting", "error"];
const hour = (t) => new Date(t * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });

const MAX_SHOWN = 400;
const cache = new Map();

async function loadDiff(id) {
  if (!cache.has(id)) {
    const r = await fetch(`/p/agents/diff?id=${encodeURIComponent(id)}`);
    cache.set(id, r.ok ? await r.json() : null);
    if (cache.size > 12) cache.delete(cache.keys().next().value);
  }
  return cache.get(id);
}

function numbered(text) {
  let oldN = 0,
    newN = 0;
  return text.split("\n").map((line) => {
    if (line.startsWith("@@")) {
      const head = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);
      oldN = head ? +head[1] : 0;
      newN = head ? +head[2] : 0;
      return { kind: "hunk", text: head ? line.replace(/^(@@[^@]*@@).*/, "$1") : line.slice(2).trim() || "···", n: "" };
    }
    const sign = line[0];
    if (sign === "+") return { kind: "add", text: line.slice(1), n: newN ? newN++ : "" };
    if (sign === "-") return { kind: "del", text: line.slice(1), n: oldN ? oldN++ : "" };
    const n = newN ? newN++ : "";
    if (oldN) oldN++;
    return { kind: "ctx", text: line.slice(1), n };
  });
}

function Blocks({ add, del }) {
  const total = add + del || 1;
  const lit = Math.round((add / total) * 5);
  const dim = Math.min(5 - lit, Math.round((del / total) * 5));
  return html`<span class="as-blocks" aria-hidden="true">
    ${[0, 1, 2, 3, 4].map((i) => html`<i class=${i < lit ? "a" : i < lit + dim ? "d" : ""} />`)}
  </span>`;
}

function Counts({ add, del }) {
  return html`<span class="as-counts"><b class="a">+${add}</b> <b class="d">−${del}</b></span>`;
}

async function post(url, body) {
  try {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    return r.ok ? "" : (await r.text()) || t("agents.didnt_work");
  } catch {
    return t("agents.didnt_work");
  }
}

const kilo = (n) => (n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : `${n}`);
const minutes = (m) => (m >= 60 ? `${Math.floor(m / 60)} h ${String(Math.round(m % 60)).padStart(2, "0")}` : `${Math.round(m)} min`);
const TESTS_TEXT = { pass: "agents.tests_passed", fail: "agents.tests_failed", stale: "agents.tests_out_of_date", none: "agents.tests_not_run" };
const money = (n, currency = "USD") => new Intl.NumberFormat(locale(), { style: "currency", currency }).format(n);
const took = (sec) => (sec < 60 ? t("agents.n_sec", { n: Math.max(0, Math.round(sec)) }) : minutes(sec / 60));
function ago(at) {
  const min = Math.max(0, Math.round((now() - at) / 60));
  const [n, unit] = min < 60 ? [min, "minute"] : min < 1440 ? [Math.round(min / 60), "hour"] : [Math.round(min / 1440), "day"];
  return new Intl.RelativeTimeFormat(locale(), { numeric: "auto", style: "short" }).format(-n, unit);
}

function useTick(every) {
  const [, tick] = hooks.useState(0);
  hooks.useEffect(() => {
    const id = setInterval(() => tick((n) => n + 1), every);
    return () => clearInterval(id);
  }, [every]);
}

function useMedia(query) {
  const [on, setOn] = hooks.useState(() => matchMedia(query).matches);
  hooks.useEffect(() => {
    const media = matchMedia(query);
    const change = () => setOn(media.matches);
    change();
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, [query]);
  return on;
}

function Elapsed({ since }) {
  useTick(now() - since < 60 ? 1000 : 15000);
  return html`<span class="as-time">${took(now() - since)}</span>`;
}

function Ago({ at }) {
  useTick(30000);
  return html`<span class="as-time">${ago(at)}</span>`;
}

// undefined while it loads, null when there is nothing to read, false when this screen may not read it.
function useTalk(url, status) {
  const [talk, setTalk] = hooks.useState(undefined);
  const seen = hooks.useRef("");
  hooks.useEffect(() => {
    if (!url) return;
    let on = true;
    const load = async () => {
      // The hub keeps the last sheet mounted after it closes.
      if (!document.querySelector(".sheet.show .as")) return;
      try {
        const r = await fetch(url);
        const text = r.ok ? await r.text() : "";
        // The same text keeps the same object, so an unchanged conversation is not laid out again.
        if (!on || (text && text === seen.current)) return;
        seen.current = text;
        setTalk(r.status === 403 ? false : text ? JSON.parse(text) : null);
      } catch {
        if (on) setTalk((old) => old ?? null);
      }
    };
    load();
    // The last message can reach the transcript after the event that ends the turn.
    const timer = status === "working" ? setInterval(load, 3000) : setTimeout(load, 2500);
    return () => {
      on = false;
      clearInterval(timer);
    };
  }, [url, status]);
  return talk;
}

// Agents start most commands with a cd into the project, which fills the line and cuts the command itself.
const command = (text) => text.replace(/^cd ("[^"]*"|\S+?) *(&&|;) */, "");

const folderOf = (file, cwd) => {
  const path = file.replace(/\\/g, "/"),
    base = cwd ? `${cwd.replace(/\\/g, "/").replace(/\/$/, "")}/` : "";
  return (base && path.toLowerCase().startsWith(base.toLowerCase()) ? path.slice(base.length) : path).split("/").slice(0, -1).join("/");
};

function PaneHead({ onBack, children }) {
  const back = hooks.useRef(null);
  hooks.useEffect(() => back.current?.focus({ preventScroll: true }), []);
  return html`
    <header class="as-pane-head">
      ${onBack && html`<button class="as-back" ref=${back} aria-label=${t("hub.back")} onClick=${onBack}><${Icon} name="chevron-left" size=${24} /></button>`}
      ${children}
    </header>`;
}

function Split({ open, list, detail }) {
  return html`<div class=${`as-split${open ? " open" : ""}`}><div class="as-list">${list}</div>${detail}</div>`;
}

function DiffView({ s, entry, onBack }) {
  const [diff, setDiff] = hooks.useState(undefined);
  hooks.useEffect(() => {
    let live = true;
    setDiff(cache.get(entry.diff));
    loadDiff(entry.diff)
      .then((d) => live && setDiff(d))
      .catch(() => live && setDiff(null));
    return () => {
      live = false;
    };
  }, [entry.diff]);
  const lines = hooks.useMemo(() => (diff ? numbered(diff.diff) : []), [diff]);
  return html`
    <section class="as-detail" aria-label=${t("agents.change_to_file", { file: entry.text })}>
      <${PaneHead} onBack=${onBack}>
        <span class="as-pane-main">
          <span class="as-file">${entry.text}</span>
          <span class="as-quiet as-path">${folderOf(entry.file, s.cwd)}</span>
        </span>
        <${Counts} add=${entry.add} del=${entry.del} />
      <//>
      <div class="as-surface">
        ${entry.n > 1 && !entry.net && html`<p class="as-note">${t("agents.showing_the_last_of_n_changes", { n: entry.n })}</p>`}
        ${
          diff === undefined
            ? html`<p class="as-note">${t("agents.loading")}</p>`
            : diff === null
              ? html`<p class="as-note">${t("agents.this_change_is_no_longer_available")}</p>`
              : html`<div class="as-code" tabindex="0">
              ${lines.slice(0, MAX_SHOWN).map(
                (l, i) => html`
                <div key=${i} class=${`as-line ${l.kind}`}><span class="as-n">${l.n}</span><span class="as-src">${l.text || " "}</span></div>`
              )}
              ${(lines.length > MAX_SHOWN || diff.truncated) && html`<p class="as-note">${t("agents.the_rest_is_too_long_to")}</p>`}
            </div>`
        }
      </div>
    </section>`;
}

const ASK_TITLE = { approval: "agents.permission_requested", waiting: "agents.an_answer_is_needed", error: "agents.the_session_stopped" };
const ASK_ICON = { approval: "lock", waiting: "help", error: "alert" };

// The end of a Claude Code turn, with what Claude said when this screen may read the conversation. A typed reply
// becomes Claude's next instruction; Done lets the turn end.
function ReplyPane({ id }) {
  const r = state.value.agents_approvals?.[id];
  const [text, setText] = hooks.useState("");
  const [busy, setBusy] = hooks.useState(false);
  const [note, setNote] = hooks.useState("");
  if (!r || r.redacted) return html`<${Approval} id=${id} expanded />`;
  const done = r.options?.find((o) => o.id === "done");
  async function send(choice) {
    if (busy || editing.value) return;
    setBusy(true);
    setNote("");
    try {
      const res = await fetch("/p/agents/decide", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(choice === "reply" ? { id, choice, message: text } : { id, choice }),
      });
      if (!res.ok) setNote((await res.text()) || t("agents.the_reply_wasnt_sent"));
    } catch {
      setNote(t("agents.the_reply_wasnt_sent"));
    }
    setBusy(false);
  }
  return html`
    <div class="as-reply">
      ${r.message ? html`<div class="as-reply-said">${prose(r.message)}</div>` : html`<p class="as-reply-said">${r.detail}</p>`}
      <${TextField} multiline rows=${2} value=${text} disabled=${busy} label=${t("agents.your_reply")}
        placeholder=${t("agents.what_should_claude_do_next")} onInput=${setText} />
      <div class="as-reply-buttons">
        <button class="us-btn primary" disabled=${busy || !text.trim()} onClick=${() => send("reply")}>${t("agents.send_reply")}</button>
        ${done && html`<button class="us-btn" disabled=${busy} onClick=${() => send("done")}>${done.label}</button>`}
      </div>
      ${note && html`<p class="us-note" role="status">${note}</p>`}
    </div>`;
}

function AskPane({ s }) {
  const [first, ...others] = s.approvals ?? [];
  const request = state.value.agents_approvals?.[first];
  const { reply, kind } = request ?? {};
  return html`
    <section class=${`as-ask${kind === "question" || kind === "plan" ? " titled" : ""}`}>
      <header class="as-ask-head">
        <${Icon} name=${ASK_ICON[s.status]} size=${22} />
        <h3>${reply || kind === "plan" ? request.tool : t(ASK_TITLE[s.status])}</h3>
        ${others.length > 0 && html`<span>${t("agents.n_more", { n: others.length })}</span>`}
      </header>
      ${
        reply
          ? html`<${ReplyPane} key=${first} id=${first} />`
          : first
            ? html`<${Approval} key=${first} id=${first} expanded />`
            : html`
        <div class="as-ask-body">
          ${s.choices ? html`<p class="as-ask-question">${s.detail}</p>` : s.detail && html`<code class="as-ask-detail">${s.detail}</code>`}
          ${s.choices?.length > 0 && html`<ul aria-label=${t("agents.choices_offered")}>${s.choices.map((c, i) => html`<li key=${i}>${c}</li>`)}</ul>`}
          <p class="as-ask-how"><${Icon} name="monitor" size=${18} /><span>${t("agents.answer_in_who_on_the_pc", { who: NAMES[s.agent] })}</span></p>
        </div>`
      }
    </section>`;
}

const DOING = { reading: "agents.doing_reading", searching: "agents.doing_searching", testing: "agents.doing_testing" };

function Doing({ s }) {
  if (s.tests && s.status !== "ended") {
    return html`<span class=${`ag-doing ${s.tests.ok ? "ok" : "fail"}`}>${t(s.tests.ok ? "agents.tests_ok" : "agents.tests_failing")}</span>`;
  }
  return s.doing && s.status === "working" ? html`<span class="ag-doing">${t(DOING[s.doing])}</span>` : null;
}

const given = (m, q, o) => {
  const a = m.answers?.[q.question];
  return typeof a === "string" && (a === o.label || a.split(", ").includes(o.label));
};

function Ask({ m }) {
  return html`
    <li class="ask">
      ${m.questions.map((q) => {
        const a = m.answers?.[q.question];
        const known = q.options.some((o) => given(m, q, o));
        return html`
          <div key=${q.question} class="ask-q">
            <p class="ask-title">${q.header && html`<b>${q.header}</b>`}${q.question}</p>
            <ul>${q.options.map(
              (o) => html`
              <li key=${o.label} class=${given(m, q, o) ? "on" : ""}><span>${o.label}</span>${o.description && html`<small>${o.description}</small>`}</li>`
            )}</ul>
            <p class="ask-answer">${
              m.answers === null
                ? t("agents.waiting_for_your_answer_here")
                : a === null || a === undefined
                  ? t("agents.not_answered")
                  : known
                    ? ""
                    : t("agents.you_answered", { answer: a })
            }</p>
          </div>`;
      })}
    </li>`;
}

const prose = (text) => (Markdown ? html`<${Markdown} text=${text || ""} links />` : text);

const picture = (from, p, small) => `/p/agents/picture?${new URLSearchParams({ ...from, ref: p.ref, ...(small ? { small: 1 } : {}) })}`;

function Slides({ list, from, at, onAt, full, onPress }) {
  const box = hooks.useRef(null),
    timer = hooks.useRef(0),
    placed = hooks.useRef(false);
  hooks.useLayoutEffect(() => {
    const el = box.current;
    const calm = !placed.current || matchMedia("(prefers-reduced-motion: reduce)").matches;
    placed.current = true;
    if (Math.round(el.scrollLeft / el.clientWidth) !== at) el.scrollTo({ left: at * el.clientWidth, behavior: calm ? "auto" : "smooth" });
  }, [at]);
  hooks.useEffect(() => () => clearTimeout(timer.current), []);
  const onScroll = (e) => {
    const el = e.currentTarget;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      const i = Math.round(el.scrollLeft / el.clientWidth);
      if (i !== at && list[i]) onAt(i);
    }, 120);
  };
  return html`
    <div class="as-slides" ref=${box} data-noswipe onScroll=${onScroll}>
      ${list.map(
        (x, i) => html`
        <div key=${x.ref} class=${`as-viewer-pic${full && i === at ? " full" : ""}`}>
          ${Math.abs(i - at) < 2 && html`<img src=${picture(from, x)} alt=${x.name || t("agents.picture")} onClick=${onPress} />`}
        </div>`
      )}
    </div>`;
}

function Pictures({ list, from }) {
  const [open, setOpen] = hooks.useState(null);
  const [full, setFull] = hooks.useState(false);
  const [lost, setLost] = hooks.useState({});
  const strip = hooks.useRef(null),
    viewer = hooks.useRef(null);
  hooks.useEffect(() => {
    if (open !== null) viewer.current?.focus({ preventScroll: true });
  }, [open === null]);
  if (!list?.length || !from) return null;
  const show = (i) => {
    setFull(false);
    setOpen(i);
  };
  const close = () => {
    const from = open;
    show(null);
    setTimeout(() => strip.current?.children[from]?.focus({ preventScroll: true }));
  };
  const onKey = (e) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (e.key !== "Escape" && !step) return;
    e.preventDefault();
    e.stopPropagation();
    if (!step) close();
    else if (list[open + step]) show(open + step);
  };
  const p = list[open];
  return html`
    <div class="as-pics" ref=${strip}>
      ${list.map(
        (x, i) => html`
        <button key=${x.ref} hidden=${lost[x.ref]} aria-label=${x.name || t("agents.picture")} onClick=${() => show(i)}>
          <img src=${picture(from, x, true)} alt="" loading="lazy" onError=${() => setLost((old) => ({ ...old, [x.ref]: true }))} />
        </button>`
      )}
    </div>
    ${
      p &&
      html`
      <div class="as-viewer" role="dialog" aria-modal="true" aria-label=${p.name || t("agents.picture")} tabindex="-1" ref=${viewer} onKeyDown=${onKey}>
        <div class="as-viewer-bar">
          <button aria-label=${t("agents.back_to_conversation")} onClick=${close}><${Icon} name="x" size=${22} /></button>
          <span>${p.name || t("agents.picture")}</span>
          ${
            list.length > 1 &&
            html`
            <button disabled=${!open} aria-label=${t("agents.previous_picture")} onClick=${() => show(open - 1)}><${Icon} name="chevron-left" size=${22} /></button>
            <small>${open + 1}/${list.length}</small>
            <button disabled=${open === list.length - 1} aria-label=${t("agents.next_picture")} onClick=${() => show(open + 1)}><${Icon} name="chevron-right" size=${22} /></button>`
          }
        </div>
        <${Slides} list=${list} from=${from} at=${open} onAt=${show} full=${full} onPress=${() => setFull(!full)} />
      </div>`
    }`;
}

function Messages({ talk, from }) {
  const list = hooks.useRef(null);
  const follow = hooks.useRef(true);
  const [away, setAway] = hooks.useState(false);
  hooks.useLayoutEffect(() => {
    if (follow.current) list.current.scrollTop = list.current.scrollHeight;
  }, [talk]);
  const onScroll = (e) => {
    const el = e.currentTarget;
    const below = el.scrollHeight - el.scrollTop - el.clientHeight;
    follow.current = below < 40;
    setAway(below > el.clientHeight / 2);
  };
  const toEnd = () => {
    list.current.scrollTop = list.current.scrollHeight;
    list.current.focus({ preventScroll: true });
  };
  const lines = hooks.useMemo(
    () => html`
    <ol class="as-talk-list" ref=${list} tabindex="0" aria-label=${t("agents.conversation")} onScroll=${onScroll}>
      ${talk.cut && html`<li class="as-talk-cut">${t("agents.the_start_of_this_conversation_is")}</li>`}
      ${talk.messages.map((m, i) =>
        m.role === "tool"
          ? html`
        <li key=${i} class=${`tool ${m.state || "done"}`}>
          <details>
            <summary>
              <${Glyph} status=${m.state === "running" ? "working" : m.state || "done"} />
              ${m.icon && html`<${Icon} name=${m.icon} size=${16} />`}
              <span class="as-talk-tool">${command(m.text)}</span>
              ${m.sub && !m.command && html`<span class="as-talk-arg">${m.sub}</span>`}
            </summary>
            ${(m.command || command(m.text) !== m.text) && html`<p class="as-talk-out as-talk-cmd">${m.command || m.text}</p>`}
            <p class="as-talk-out">${m.result || (m.state === "running" ? t("agents.running") : t("agents.no_output"))}</p>
          </details>
          <${Pictures} list=${m.pictures} from=${from} />
        </li>`
          : m.role === "result"
            ? html`<li key=${i} class=${`result${m.error ? " error" : ""}`}>${m.text || t("agents.no_output")}</li>`
            : m.role === "thinking"
              ? html`
          <li key=${i} class="thinking"><details><summary>${t("agents.thinking")}<${Icon} name="chevron-down" size=${16} /></summary>${prose(m.text)}</details></li>`
              : m.role === "actions"
                ? html`
          <li key=${i} class=${`actions${m.failed ? " error" : ""}`}>
            <details>
              <summary>${t(m.n > 1 ? "agents.n_actions" : "agents.n_action", { n: m.n })}${m.failed > 0 && html` · ${t("agents.n_failed", { n: m.failed })}`}<${Icon} name="chevron-down" size=${16} /></summary>
              <ul>${m.items.map((x, j) =>
                x.icon === "terminal" && x.sub
                  ? html`<li key=${j} class="told"><details><summary><${Icon} name="terminal" size=${16} /><span>${x.text}</span></summary><p class="as-talk-out as-talk-cmd">${x.sub}</p></details></li>`
                  : html`<li key=${j}>${x.icon && html`<${Icon} name=${x.icon} size=${16} />`}<span>${x.text}</span>${x.sub && html`<small>${x.sub}</small>`}</li>`
              )}
                ${m.n > m.items.length && html`<li class="more">${t("agents.and_n_more", { n: m.n - m.items.length })}</li>`}</ul>
            </details>
            <${Pictures} list=${m.pictures} from=${from} />
          </li>`
                : m.role === "compact"
                  ? html`
          <li key=${i} class="compact"><span>${t(m.trigger === "manual" ? "agents.compacted_manual" : "agents.compacted_auto", { before: kilo(m.before), after: kilo(m.after) })}</span></li>`
                  : m.role === "ask"
                    ? html`<${Ask} key=${i} m=${m} />`
                    : m.role === "plan"
                      ? html`
          <li key=${i} class="plan"><details open=${i === talk.messages.length - 1}><summary>${t("agents.plan")}<${Icon} name="chevron-down" size=${16} /></summary>${prose(m.text)}</details></li>`
                      : html`<li key=${i} class=${`${m.role}${m.role === "assistant" ? (m.final ? " as-talk-final" : " as-talk-note") : ""}`}>
            ${m.relay && html`<span class="relay"><${Icon} name="bot" size=${14} />${t("agents.started_by", { who: m.relay })}</span>`}${m.text && prose(m.text)}<${Pictures} list=${m.pictures} from=${from} /></li>`
      )}
    </ol>`,
    [talk]
  );
  return html`
    <div class="as-talk">
      ${lines}
      ${away && html`<button class="as-to-end" aria-label=${t("agents.back_to_the_latest_message")} title=${t("agents.back_to_the_latest_message")} onClick=${toEnd}><${Icon} name="chevron-down" size=${24} /></button>`}
    </div>`;
}

function Conversation({ s, talk }) {
  return html`
    <section class="as-convo" aria-label=${t("agents.conversation")}>
      ${
        talk === undefined
          ? html`<p class="as-note">${t("agents.loading")}</p>`
          : !talk?.messages?.length
            ? html`<p class="as-note">${t("agents.nothing_to_read_in_this_conversation")}</p>`
            : html`<${Messages} talk=${talk} from=${{ agent: s.agent, id: s.id }} />`
      }
      ${s.compacting && html`<p class="as-compacting" role="status"><span class="as-dot working" />${t(s.compacting.trigger === "manual" ? "agents.compacting_manual" : "agents.compacting_auto")}</p>`}
    </section>`;
}

const shown = (x) => Boolean(x.name || x.conv || x.calls?.length);
const flowsOf = (s, live) => (s.workflows ?? []).filter((flow) => (flow.status === "working") === live);
const subsOf = (s) =>
  Object.entries(s.subagents ?? {})
    .filter(([, x]) => shown(x))
    .sort(byActivity);
const agentsOf = (s) => {
  const inside = (flow) => Object.entries(flow.agents).sort(byActivity);
  return [...flowsOf(s, true).flatMap(inside), ...subsOf(s), ...flowsOf(s, false).flatMap(inside)];
};
const running = (s) => agentsOf(s).filter(([, x]) => x.status === "working").length;
const SUB_TEXT = { unknown: "agents.status_unknown", working: "agents.running", stopped: "agents.stopped", error: "agents.failed", done: "agents.done" };
const byActivity = ([, a], [, b]) => (a.status === "working" ? 0 : 1) - (b.status === "working" ? 0 : 1) || (b.began ?? b.since) - (a.began ?? a.since);
const liveCalls = (x) => (x.calls ?? []).filter((c) => c.state === "running");
const callText = (c) => (c.text ? command(c.text) : t("agents.command_hidden"));
const typeOf = (x) => (x.name && x.type && x.type !== "Agent" && x.type !== "workflow-subagent" ? x.type : "");

function Calls({ calls }) {
  if (!calls?.length) return null;
  return html`<ul class="as-calls">
    ${calls.map(
      (c, i) => html`<li key=${i} class=${c.state}>
      <${Glyph} status=${c.state === "running" ? "working" : c.state} /><span>${callText(c)}</span>
    </li>`
    )}
  </ul>`;
}

function Glyph({ status }) {
  const icon = { done: "check", error: "alert" }[status];
  return html`<span class=${`as-glyph ${status}`} role="img" aria-label=${t(SUB_TEXT[status])}>${icon ? html`<${Icon} name=${icon} size=${18} />` : html`<span class=${`as-dot ${status}`} />`}</span>`;
}

function agentLine(x) {
  if (x.status !== "working") return [x.status !== "done" && t(SUB_TEXT[x.status]), x.detail].filter(Boolean).join(", ") || t("agents.done");
  const calls = liveCalls(x);
  return calls.length ? callText(calls.at(-1)) : command(x.detail) || x.prompt || t(now() - x.since > 60 ? "agents.running" : "agents.starting");
}

function Dashy({ look, x, W = 44, H = 34, k, room, run: runs, still, late }) {
  const box = hooks.useRef(null),
    pet = hooks.useRef(null);
  useTick(30000);
  const next = { W, H, look, mood: moodOf(x, now()), live: liveCalls(x).length > 0, room, run: runs, still, late };
  hooks.useEffect(() => {
    pet.current = show(box.current, next);
    return () => pet.current.stop();
  }, []);
  hooks.useEffect(() => pet.current.set(next), Object.values(next));
  return html`<canvas ref=${box} class=${`tm-px${next.mood === "asleep" ? " off" : ""}`} width=${W} height=${H} style=${k ? { width: `${W * k}px`, height: `${H * k}px` } : null} role="img" aria-label=${t(stuck(x) ? "agents.stuck" : (MOOD_TEXT[x.status] ?? "agents.running"))} />`;
}
const MOOD_TEXT = {
  approval: "hub.answer",
  waiting: "hub.answer",
  error: "agents.failed",
  stopped: "agents.stopped",
  done: "agents.done",
  idle: "agents.idle",
  ended: "agents.session_ended",
  unknown: "agents.status_unknown",
};

const LEAD = "lead";
const nameOf = (s, id, x) => (id === LEAD ? NAMES[s.agent] : x.name || x.type);
const byArrival = ([, a], [, b]) => (a.began ?? a.since) - (b.began ?? b.since);
const arrivedIn = (s) =>
  agentsOf(s)
    .sort(byArrival)
    .map(([id]) => id);
const lookFor = (s, id) => (id === LEAD ? leadLook(s.agent) : lookOf(`${s.agent} ${s.id}`, id, () => arrivedIn(s)));

function AgentRow({ s, id, x, on, onOpen }) {
  const more = liveCalls(x).length - 1;
  return html`
    <button class=${`as-agent ${x.status}${on ? " on" : ""}`} aria-pressed=${on} onClick=${onOpen}>
      <${Dashy} look=${lookFor(s, id)} x=${x} W=${26} H=${28} k=${1.5} run still />
      <span class="as-row-main">
        <span class="as-row-top"><b>${nameOf(s, id, x)}</b>${typeOf(x) && html`<small>${typeOf(x)}</small>`}</span>
        <span class="as-row-note">${sayOf(s, id, x)}</span>
        <span class=${`as-row-note${stuck(x) ? " tm-warn" : ""}`}><${Timing} id=${id} x=${x} /></span>
      </span>
      ${x.status === "working" && more > 0 && html`<span class="as-row-side"><span>+${more}</span></span>`}
    </button>`;
}

// One mark per phase, filled by its agents that are done: the phases still to come show how far the workflow is.
function Phases({ flow }) {
  return html`<span class="as-track" aria-hidden="true">
    ${flow.phases.map((p) => html`<i key=${p.title} class=${p.n && p.done < p.n && flow.status === "working" ? "on" : ""}><b style=${{ transform: `scaleX(${p.n ? p.done / p.n : 0})` }} /></i>`)}
  </span>`;
}

const flowName = (flow) => flow.name || t("agents.workflow");

function FlowFacts({ flow }) {
  return html`<span class="as-row-note as-facts">
    ${!["working", "done"].includes(flow.status) && html`<span class=${flow.status === "error" ? "bad" : ""}>${t(SUB_TEXT[flow.status])}</span>`}
    <span>${t("agents.workflow_agents", { done: flow.done, n: flow.n })}</span>
    ${flow.status === "working" ? html`<${Elapsed} since=${flow.since} />` : flow.took > 0 && html`<span>${took(flow.took)}</span>`}
    ${flow.tokens > 0 && html`<span>${t("agents.n_tokens", { n: kilo(flow.tokens) })}</span>`}
  </span>`;
}

function Flow({ s, flow, open, onOpen }) {
  const live = flow.status === "working";
  const [unfolded, setUnfolded] = hooks.useState(null);
  const [folds, setFolds] = hooks.useState({});
  const expanded = unfolded ?? live;
  const all = Object.entries(flow.agents);
  const phases = flow.phases.filter((p) => p.n);
  const next = live
    ? flow.phases
        .slice(flow.phases.map((p) => p.n > 0).lastIndexOf(true) + 1)
        .map((p) => p.title)
        .filter(Boolean)
    : [];
  return html`
    <section class="as-flow" aria-label=${flowName(flow)}>
      <button class="as-fold" aria-expanded=${expanded} onClick=${() => setUnfolded(!expanded)}>
        <${Glyph} status=${flow.status} />
        <span class="as-row-main">
          <span class="as-row-top"><b>${flowName(flow)}</b></span>
          <${FlowFacts} flow=${flow} />
        </span>
        <${Icon} name=${expanded ? "chevron-up" : "chevron-down"} size=${20} />
      </button>
      ${
        expanded &&
        html`
        ${live && html`<${Phases} flow=${flow} />`}
        ${(flow.error || flow.description) && html`<p class=${`as-about${flow.error ? " bad" : ""}`}>${flow.error || flow.description}</p>`}
        ${phases.map((p) => {
          const list = all.filter(([, x]) => x.phase === p.title).sort(byActivity);
          const opened = folds[p.title] ?? (!live || p.done < p.n);
          return html`
            <div key=${p.title} class="as-phase">
              ${
                (p.title || phases.length > 1) &&
                html`
                <button class="as-fold" aria-expanded=${opened} onClick=${() => setFolds({ ...folds, [p.title]: !opened })}>
                  <span class="as-phase-name">${p.title || t("agents.workflow_other")}</span>
                  <span class="as-time">${p.done}/${p.n}</span>
                  <${Icon} name=${opened ? "chevron-up" : "chevron-down"} size=${18} />
                </button>`
              }
              ${
                (opened || !(p.title || phases.length > 1)) &&
                html`
                ${list.map(([id, x]) => html`<${AgentRow} key=${id} s=${s} id=${id} x=${x} on=${open === id} onOpen=${() => onOpen(id)} />`)}
                ${p.n > list.length && html`<p class="as-about">${t("agents.and_n_more", { n: p.n - list.length })}</p>`}`
              }
            </div>`;
        })}
        ${next.length > 0 && html`<p class="as-about">${t("agents.next_phases", { names: next.join(", ") })}</p>`}`
      }
    </section>`;
}

const plain = (text) =>
  text
    .replace(/^[ \t]*\[\d+\/\d+\].*$/gm, "")
    .replace(/[*`#>]/g, "")
    .replace(/\s+/g, " ")
    .trim();
const clip = (text, size) => (text.length > size ? `${text.slice(0, size).replace(/\s+\S*$/, "")}…` : text);

function doneBy(talk) {
  const from = talk.messages.map((m) => m.role).lastIndexOf("user");
  const calls = talk.messages.slice(from + 1).flatMap((m) => (m.role === "tool" ? [m] : m.role === "actions" ? m.items : []));
  const rows = [];
  for (const c of calls) {
    const kind = ["read", "search"].includes(c.act) ? "look" : c.text;
    const last = rows.at(-1);
    if (last?.kind === kind) {
      last.n++;
      last.reads += c.act === "read";
    } else rows.push({ kind, text: c.text, n: 1, reads: +(c.act === "read"), at: c.at });
  }
  return rows.map((row, i) => ({
    text: row.kind !== "look" || row.n === 1 ? row.text : row.reads > 1 ? t("agents.tool_reads_n_files", { n: row.reads }) : t("agents.cmd_searches_n", { n: row.n }),
    n: row.kind === "look" ? 1 : row.n,
    took: row.at && rows[i + 1]?.at ? rows[i + 1].at - row.at : 0,
  }));
}

function filesOf(talk) {
  const out = new Map();
  for (const [file, add, del] of talk.messages.flatMap((m) => m.files ?? [])) {
    const old = out.get(file) ?? { add: 0, del: 0 };
    out.set(file, { add: old.add + (add ?? 0), del: old.del + (del ?? 0) });
  }
  return [...out].map(([file, n]) => ({ file, ...n }));
}

function Mission({ text }) {
  const [all, setAll] = hooks.useState(false);
  const short = clip(text, 280);
  return html`<p>${all ? text : short} ${short !== text && html`<button class="tm-more" onClick=${() => setAll(!all)}>${t(all ? "agents.show_less" : "agents.show_all")}</button>`}</p>`;
}

function Did({ rows, working }) {
  const last = rows.slice(-7);
  return html`
    <h4>${t("agents.what_it_did")}</h4>
    <ol class="tm-steps">
      ${rows.length > last.length && html`<li class="more"><i /><span>${t("agents.and_n_more", { n: rows.length - last.length })}</span></li>`}
      ${last.map((row, i) => {
        const now = working && i === last.length - 1;
        return html`<li key=${i} class=${now ? "now" : "done"}><i /><span>${row.text}${row.n > 1 && ` ×${row.n}`}</span><small>${now ? t("agents.in_progress") : row.took >= 5 && took(row.took)}</small></li>`;
      })}
    </ol>`;
}

const LONG = 9;

function PlanList({ plan }) {
  const [all, setAll] = hooks.useState(false);
  const current = plan.steps.map((step) => step.status !== "next").lastIndexOf(true);
  const long = plan.steps.length > LONG;
  const from = long && !all ? Math.max(0, Math.min(current - 2, plan.steps.length - LONG + 2)) : 0;
  const to = long && !all ? Math.min(plan.steps.length, from + LONG - 2) : plan.steps.length;
  const before = plan.steps.slice(0, from);
  const more = (kind, text) =>
    html`<li class=${kind}><button aria-expanded="false" onClick=${() => setAll(true)}><i /><span>${text}</span><${Icon} name="chevron-down" size=${18} /></button></li>`;
  return html`
    <ol class="tm-steps">
      ${before.length > 0 && more("done", before.every((step) => step.status === "done") ? t("agents.n_done", { n: before.length }) : t("agents.and_n_more", { n: before.length }))}
      ${plan.steps.slice(from, to).map((step, i) => html`<li key=${from + i} class=${step.status}><i /><span>${stepName(plan, from + i)}</span><small>${step.status === "now" ? t("agents.in_progress") : step.took > 0 && took(step.took)}</small></li>`)}
      ${to < plan.steps.length && more("next", t("agents.and_n_more", { n: plan.steps.length - to }))}
      ${long && all && html`<li><button class="tm-more" onClick=${() => setAll(false)}>${t("agents.show_less")}</button></li>`}
    </ol>`;
}

function AgentPane({ s, id, x, readable, onBack, go }) {
  const [details, setDetails] = hooks.useState(false);
  const lead = id === LEAD;
  const query = { agent: s.agent, id: s.id, ...(lead ? {} : { sub: id }) };
  const read = readable && (lead ? s.talk : x.conv);
  const talk = useTalk(read ? `/p/agents/${lead ? "conversation" : "subagent"}?${new URLSearchParams(query)}` : null, x.status);
  const messages = talk?.messages?.length ? talk : null;
  const { rows, files, mission, report, quote } = hooks.useMemo(() => {
    const users = messages?.messages.filter((m) => m.role === "user" && m.text) ?? [];
    const said = messages?.messages.filter((m) => m.role === "assistant" && m.text).at(-1)?.text ?? "";
    return {
      rows: messages ? doneBy(messages) : (x.calls ?? []).map((c) => ({ text: callText(c), n: 1 })),
      files: lead || !messages ? [] : filesOf(messages),
      mission: (lead ? users.at(-1) : users[0])?.text || x.prompt || "",
      report: !lead && x.status === "done" && said ? prose(said) : null,
      quote: x.status === "working" ? clip(plain(said), 150) : "",
    };
  }, [messages, x.status, x.calls]);
  const flow = s.workflows?.find((f) => f.agents[id]);
  const look = lookFor(s, id);
  const mood = moodOf(x, now());
  const [wall] = wallOf(look, mood);
  const changed = lead
    ? Object.entries(s.files ?? {})
        .sort((a, b) => b[1].t - a[1].t)
        .map(([file, f]) => ({ file: f.name || file, add: f.add, del: f.del }))
    : files;
  const plan = x.plan && (x.status === "working" || x.plan.done === x.plan.n) ? x.plan : null;
  if (details && messages) {
    return html`
      <section class="as-detail" aria-label=${t("agents.conversation_of_name", { name: nameOf(s, id, x) })}>
        <${PaneHead} onBack=${() => setDetails(false)}>
          <span class="as-pane-main"><span class="as-pane-title">${nameOf(s, id, x)}</span><span class="as-quiet">${t("agents.show_details")}</span></span>
        <//>
        <div class="as-surface"><${Messages} talk=${messages} from=${query} /></div>
      </section>`;
  }
  return html`
    <section class="as-detail tm-one" aria-label=${nameOf(s, id, x)}>
      <header class=${`tm-stage${mood === "asleep" ? " off" : ""}`} style=${{ "--wall": wall }}>
        ${onBack && html`<button class="as-back" aria-label=${t("hub.back")} onClick=${onBack}><${Icon} name="chevron-left" size=${24} /></button>`}
        <${Dashy} look=${look} x=${x} W=${56} room late=${isLate(x)} />
        <div>
          <h3>${nameOf(s, id, x)}</h3>
          <p>${sayOf(s, id, x)}</p>
          ${quote && html`<p class="tm-quote">« ${quote} »</p>`}
          <b class=${stuck(x) ? "tm-warn" : ""}><${Timing} id=${id} x=${x} /></b>
        </div>
      </header>
      ${stuck(x) && html`<p class="tm-block"><b>${t("agents.what_blocks_it")}</b> ${t("agents.failed_in_a_row", { what: x.fails.text || t("agents.command_hidden"), n: x.fails.n })}${x.fails.why && html` <span>${x.fails.why}</span>`}</p>`}
      <div class="tm-cols">
        <section>
          ${report && html`<h4>${t("agents.its_report")}</h4><div class="tm-report">${report}</div>`}
          ${
            plan
              ? html`
            <h4>${t("agents.its_steps", { done: plan.done, n: plan.n })}</h4>
            <${PlanList} plan=${plan} />`
              : rows.length > 0
                ? html`<${Did} rows=${rows} working=${x.status === "working"} />`
                : html`<p class="tm-quote">${t(read && talk === undefined ? "agents.loading" : "agents.nothing_done_yet")}</p>`
          }
          ${messages && html`<button class="us-btn" onClick=${() => (lead ? go("talk") : setDetails(true))}>${t("agents.show_details")}</button>`}
        </section>
        <section>
          ${mission && html`<h4>${t("agents.its_mission")}</h4><${Mission} text=${mission} />`}
          ${
            changed.length > 0 &&
            html`
            <h4>${t("agents.files_changed")}</h4>
            <ul class="tm-files">${changed.slice(0, 8).map((f) => html`<li key=${f.file}><span>${f.file}</span>${(f.add > 0 || f.del > 0) && html`<${Counts} add=${f.add} del=${f.del} />`}</li>`)}
              ${changed.length > 8 && html`<li>${t("agents.and_n_more", { n: changed.length - 8 })}</li>`}</ul>`
          }
          <p class="tm-quote tm-facts">${[
            flow && flowName(flow),
            x.phase,
            typeOf(x),
            x.status === "working" && (x.began || (lead && turnLive(s)))
              ? html`<${WorkedFor} since=${lead ? s.turn.at : x.began} />`
              : x.took > 0 && t("agents.worked_for", { time: took(x.took) }),
          ]
            .filter(Boolean)
            .map((fact, i) => html`<span key=${i}>${fact}</span>`)}</p>
        </section>
      </div>
    </section>`;
}

function WorkedFor({ since }) {
  useTick(15000);
  return t("agents.at_work_for", { time: took(now() - since) });
}

function Agents({ s, open, onOpen, onBack, two, readable, go }) {
  const list = subsOf(s);
  const hidden = Object.keys(s.subagents ?? {}).length - list.length;
  const all = [[LEAD, leadOf(s)], ...agentsOf(s)];
  // The first working agent opens by itself, and stays open when another one starts.
  const auto = hooks.useRef(null);
  if (!all.some(([id]) => id === auto.current)) auto.current = (all.slice(1).find(([, x]) => x.status === "working") ?? all[0])[0];
  const strip = !two && !s.workflows?.length;
  const id = all.some(([key]) => key === open) ? open : two || strip ? auto.current : null;
  const flowRows = (live) => flowsOf(s, live).map((flow) => html`<${Flow} key=${flow.id} s=${s} flow=${flow} open=${id} onOpen=${onOpen} />`);
  const pane = id && html`<${AgentPane} key=${id} s=${s} id=${id} x=${all.find(([key]) => key === id)[1]} readable=${readable} go=${go} onBack=${two || strip ? null : onBack} />`;
  if (strip) {
    return html`
      <div class="tm-sheet"><div class="tm-strip" hidden=${all.length < 2}>
        ${all.map(([key, x]) => html`<button key=${key} class=${id === key ? "on" : ""} aria-pressed=${id === key} aria-label=${nameOf(s, key, x)} onClick=${() => onOpen(key)}><${Dashy} look=${lookFor(s, key)} x=${x} W=${26} H=${28} k=${2} run still /></button>`)}
      </div>
      ${pane}</div>`;
  }
  const row = ([key, x]) => html`<${AgentRow} key=${key} s=${s} id=${key} x=${x} on=${id === key} onOpen=${() => onOpen(key)} />`;
  return html`<${Split} open=${Boolean(id)} detail=${pane} list=${html`
    ${row(all[0])}
    ${flowRows(true)}
    ${
      (list.length > 0 || hidden > 0) &&
      html`
      <section class="as-flow" aria-label=${t("agents.subagents")}>
        ${s.workflows?.length > 0 && list.length > 0 && html`<h3 class="as-h">${t("agents.subagents")}</h3>`}
        ${list.map(row)}
        ${hidden > 0 && html`<p class="as-about">${t("agents.n_background_tasks", { n: hidden })}</p>`}
      </section>`
    }
    ${flowRows(false)}`} />`;
}

const GIT_TEXT = { modified: "agents.still_changed", clean: "agents.committed_or_undone" };

function FileRow({ entry, folder, on, onPick, children }) {
  return html`
    <button class=${`as-edit${on ? " on" : ""}`} aria-pressed=${on} onClick=${onPick}>
      <span class="as-row-main">
        <span class="as-row-top"><b class="as-file">${entry.text}</b>${folder && html`<small>${folder}</small>`}</span>
        <span class="as-row-note">${children}</span>
      </span>
      <span class="as-row-side"><${Counts} add=${entry.add} del=${entry.del} /><${Blocks} add=${entry.add} del=${entry.del} /></span>
    </button>`;
}

function Files({ s, files, edits, picked, onPick, onBack, two }) {
  const [by, setBy] = hooks.useState(picked && !files.some((f) => f.diff === picked) ? "steps" : "files");
  const [git, setGit] = hooks.useState(undefined);
  hooks.useEffect(() => {
    let live = true;
    fetch(`/p/agents/git?${new URLSearchParams({ agent: s.agent, id: s.id })}`)
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null)
      .then((d) => live && setGit(d));
    return () => {
      live = false;
    };
  }, [files.map((f) => f.file).join("\n"), s.status]);
  const steps = by === "steps" && edits.length > 0;
  const rows = steps ? edits : files;
  const chosen = picked && (rows.find((e) => e.diff === picked) ?? [...edits, ...files].find((e) => e.diff === picked));
  const entry = chosen || (two ? rows[0] : null);
  return html`<${Split} open=${Boolean(entry)} list=${html`
    <div class="as-files-head">
      <p>${t(files.length > 1 ? "agents.n_files" : "agents.n_file", { n: files.length })} <${Counts} add=${files.reduce((n, f) => n + f.add, 0)} del=${files.reduce((n, f) => n + f.del, 0)} /></p>
      ${
        edits.length > 0 &&
        html`
        <div class="as-switch" role="group">
          <button aria-pressed=${!steps} onClick=${() => setBy("files")}>${t("agents.by_file")}</button>
          <button aria-pressed=${steps} onClick=${() => setBy("steps")}>${t("agents.steps")}</button>
        </div>`
      }
    </div>
    ${
      steps
        ? edits.map(
            (e) => html`
      <${FileRow} key=${e.diff} entry=${e} on=${e === entry} onPick=${() => onPick(e.diff)}>${[hour(e.t), e.by].filter(Boolean).join(" · ")}<//>`
          )
        : files.map((f) => {
            const g = git?.files?.[f.file];
            return html`
        <${FileRow} key=${f.file} entry=${f} folder=${folderOf(f.file, s.cwd)} on=${f === entry} onPick=${() => onPick(f.diff)}>
          ${[(f.net || f.n > 1) && t(f.net ? "agents.net_change" : "agents.n_changes", { n: f.n }), g && t(GIT_TEXT[g.state])].filter(Boolean).join(" · ")}
        <//>`;
          })
    }
    ${git?.shared && html`<p class="as-about as-outside">${t("agents.another_session_works_in_this_repository")}</p>`}
    ${
      git?.outside?.length > 0 &&
      html`
      <div class="as-about as-outside">
        <b>${t("agents.changed_outside_the_agent")}</b>
        <ul>${git.outside.map((p) => html`<li key=${p}>${p}</li>`)}</ul>
      </div>`
    }`}
    detail=${entry && html`<${DiffView} s=${s} entry=${entry} onBack=${two ? null : onBack} />`} />`;
}

const STEP_ICON = { done: "check", approval: "lock", waiting: "chat", error: "alert", sub: "bot", edit: "edit" };

function Steps({ log, onPick }) {
  return html`
    <section class="as-steps">
      <h3 class="as-h">${t("agents.latest_steps")}</h3>
      <ol class="as-log" aria-label=${t("agents.latest_steps")}>
        ${log.map((e, i) => {
          const text = e.head && e.status === "working" ? command(e.text.slice(e.head.length + 2)) : e.text;
          const body = html`
            <span class="as-glyph">${STEP_ICON[e.status] ? html`<${Icon} name=${STEP_ICON[e.status]} size=${16} />` : html`<span class="as-dot" />`}</span>
            <span class="as-row-main"><span class="as-step">${text}${e.diff && html` <${Counts} add=${e.add} del=${e.del} />`}</span>${e.by && html`<span class="as-row-note">${e.by}</span>`}</span>
            <span class="as-time">${hour(e.t)}</span>`;
          return e.diff
            ? html`<li key=${e.diff}><button onClick=${() => onPick(e.diff)}>${body}</button></li>`
            : html`<li key=${`${e.t}-${log.length - i}`} class=${e.status}>${body}</li>`;
        })}
      </ol>
    </section>`;
}

function Row({ icon, title, side, children, onClick, href }) {
  const body = html`
    <${Icon} name=${icon} size=${20} />
    <span class="as-row-main"><span class="as-row-top"><b>${title}</b></span>${children}</span>
    ${side && html`<span class="as-row-side">${side}</span>`}
    <${Icon} name=${href ? "external" : "chevron-right"} size=${20} />`;
  return href ? html`<a class="as-row" href=${href} target="_blank" rel="noopener noreferrer">${body}</a>` : html`<button class="as-row" onClick=${onClick}>${body}</button>`;
}

const IDLE_TEXT = { done: "agents.finished", idle: "agents.idle", ended: "agents.session_ended" };
const busyAgent = (s) =>
  agentsOf(s)
    .filter(([, x]) => x.status === "working")
    .sort((a, b) => liveCalls(b[1]).length - liveCalls(a[1]).length || byActivity(a, b))[0]?.[1];

function headline(s) {
  if (s.status !== "working") return s.status === "done" && s.turn?.took > 0 ? t("agents.finished_in", { time: took(s.turn.took) }) : t(IDLE_TEXT[s.status]);
  if (s.compacting) return t("agents.compacting");
  const busy = s.turn?.took != null && busyAgent(s);
  if (busy) return `${busy.name || busy.type}: ${agentLine(busy)}`;
  return command(liveCalls(s).at(-1)?.text || s.detail || t(DOING[s.doing] ?? "agents.working"));
}

function Now({ s }) {
  const calls = liveCalls(s)
    .slice(0, -1)
    .filter((c) => c.text);
  const tests = s.tests && s.status !== "ended" ? (s.tests.ok ? "pass" : "fail") : null;
  const hidden = Object.values(s.subagents ?? {}).filter((x) => !shown(x)).length;
  return html`
    <div class="as-doing">
      <h3>${headline(s)}</h3>
      ${s.status === "working" && html`<${Calls} calls=${calls} />`}
      <p class="as-row-note as-facts">
        ${tests && html`<span class=${`as-test ${tests}`}><${Icon} name=${tests === "pass" ? "check" : "alert"} size=${16} />${t(tests === "pass" ? "agents.tests_ok" : "agents.tests_failing")}</span>`}
        ${s.background > 0 && html`<span>${t("agents.background_running", { n: s.background })}</span>`}
        ${hidden > 0 && html`<span>${t("agents.n_background_tasks", { n: hidden })}</span>`}
        ${s.tokens && html`<span class="as-unrailed">${t("agents.context_pct", { pct: s.tokens.pct })}</span>`}
      </p>
    </div>`;
}

function lastWords(talk) {
  const messages = talk?.messages ?? [];
  const from = messages.map((m) => m.role).lastIndexOf("user");
  return {
    you: messages[from]?.text,
    last: messages
      .slice(from + 1)
      .filter((m) => m.role === "assistant")
      .at(-1),
  };
}

function Overview({ s, talk, files, log, asking, go }) {
  const flows = flowsOf(s, true);
  const subs = subsOf(s)
    .map(([, x]) => x)
    .filter((x) => x.status === "working");
  const reply = state.value.agents_approvals?.[s.approvals?.[0]]?.reply;
  const { you, last } = hooks.useMemo(() => lastWords(talk), [talk]);
  const said = last?.text;
  const words = hooks.useMemo(() => said && prose(said), [said]);
  return html`
    <div class=${`as-over${log.length ? "" : " alone"}`}>
      <div class="as-main">
        ${asking ? html`<${AskPane} s=${s} />` : html`<${Now} s=${s} />`}
        ${s.plan && html`<section class="as-progress"><h3 class="as-h">${t("agents.its_steps", { done: s.plan.done, n: s.plan.n })}</h3><${PlanList} plan=${s.plan} /></section>`}
        ${
          (flows.length > 0 || subs.length > 0 || files.length > 0 || s.pr) &&
          html`
          <div class="as-rows">
            ${flows.map(
              (flow) => html`
              <${Row} key=${flow.id} icon="layers" title=${flowName(flow)} onClick=${() => go("agents")}>
                <${FlowFacts} flow=${flow} /><${Phases} flow=${flow} />
              <//>`
            )}
            ${
              subs.length > 0 &&
              html`
              <${Row} icon="bot" title=${t(subs.length > 1 ? "agents.n_subagents_working" : "agents.n_subagent_working", { n: subs.length })} onClick=${() => go("agents")}>
                ${subs.slice(0, 3).map((x, i) => html`<span key=${i} class="as-row-note">${`${x.name || x.type}: ${agentLine(x)}`}</span>`)}
              <//>`
            }
            ${
              files.length > 0 &&
              html`
              <${Row} icon="edit" title=${t(files.length > 1 ? "agents.n_files" : "agents.n_file", { n: files.length })} onClick=${() => go("files")}
                side=${html`<${Counts} add=${files.reduce((n, f) => n + f.add, 0)} del=${files.reduce((n, f) => n + f.del, 0)} />`}>
                <span class="as-row-note">${files
                  .slice(0, 3)
                  .map((f) => f.name)
                  .join(", ")}</span>
              <//>`
            }
            ${s.pr && html`<${Row} icon="branch" title=${t("agents.pr_number", { n: s.pr.number })} href=${s.pr.url}>${s.branch && html`<span class="as-row-note">${s.branch}</span>`}<//>`}
          </div>`
        }
        ${
          (words || last?.pictures || you) &&
          !reply &&
          html`
          <section class="as-last">
            <button onClick=${() => go("talk")}><b>${t("agents.last_message")}</b><${Icon} name="chevron-right" size=${20} /></button>
            ${you && html`<p class="as-you">${you}</p>`}
            ${words && html`<div class="as-said">${words}</div>`}
            <${Pictures} list=${last?.pictures} from=${{ agent: s.agent, id: s.id }} />
          </section>`
        }
        ${s.ideas?.length > 0 && html`<section class="as-progress"><h3 class="as-h">${t("agents.suggestions")}</h3><${Ideas} s=${s} /></section>`}
        ${s.pictures?.length > 0 && !last?.pictures && html`<section class="as-progress"><h3 class="as-h">${t("agents.latest_pictures")}</h3><${Pictures} list=${s.pictures} from=${{ agent: s.agent, id: s.id }} /></section>`}
        ${!log.length && html`<${Details} s=${s} />`}
      </div>
      ${log.length > 0 && html`<${Steps} log=${log} onPick=${(diff) => go("files", diff)} />`}
    </div>`;
}

function Where({ s, full }) {
  const pony = full && s.ponytail;
  const rows = [
    (full || s.title) && ["folder", (full && s.cwd) || s.project],
    s.branch && ["branch", s.branch],
    s.pr && [
      "branch",
      full ? html`<a href=${s.pr.url} target="_blank" rel="noopener noreferrer">${t("agents.pr_number", { n: s.pr.number })}</a>` : t("agents.pr_number", { n: s.pr.number }),
    ],
    s.machine && ["computer", machineName(s.machine)],
    s.account && ["user", s.account],
    s.relay && ["bot", t("agents.started_by", { who: s.relay })],
    pony && [
      { pass: "check", fail: "alert" }[pony.tests.state] ?? "info",
      t(pony.tests.state === "pass" && !pony.tests.n ? "agents.tests_ok" : TESTS_TEXT[pony.tests.state], { n: pony.tests.n }),
    ],
    pony?.minutes > 0 && ["timer", t("agents.agent_time", { time: minutes(pony.minutes) })],
    pony?.tokens > 0 && ["coin", t("agents.tokens_used", { total: kilo(pony.tokens), out: kilo(pony.out) })],
    full && s.premium > 0 && ["star", t(s.premium > 1 ? "agents.n_premium_requests" : "agents.n_premium_request", { n: s.premium })],
  ].filter(Boolean);
  return html`<ul class="as-where">${rows.map(([icon, text], i) => html`<li key=${i}><${Icon} name=${icon} size=${16} /><span>${text}</span></li>`)}</ul>`;
}

function Context({ s, short }) {
  const { used, size, pct } = s.tokens;
  return html`<div class=${`as-context${pct >= 80 ? " high" : ""}`}>
    <span>${short ? t("agents.context_pct", { pct }) : t("agents.context_used", { used: kilo(used), size: kilo(size), pct })}</span>
    <span class="as-gauge" aria-hidden="true"><b style=${{ transform: `scaleX(${Math.min(100, pct) / 100})` }} /></span>
  </div>`;
}

const turnLive = (s) => s.turn && s.turn.took == null && ["working", "approval", "waiting"].includes(s.status);

function Details({ s }) {
  const u = s.usage;
  const rows = [
    ["agents.model", s.model],
    ["agents.effort", s.effort],
    s.turn && (s.turn.took != null ? ["agents.last_turn", took(s.turn.took)] : turnLive(s) ? ["agents.current_turn", html`<${Elapsed} since=${s.turn.at} />`] : null),
    ["agents.last_tool", s.tool],
    ["agents.tokens_in_out", u && (u.in || u.out) ? `${kilo(u.in || 0)} / ${kilo(u.out || 0)}` : null],
    ["agents.cache_read", u?.cache_read ? kilo(u.cache_read) : null],
    ["agents.cache_written", u?.cache_write ? kilo(u.cache_write) : null],
    ["agents.reasoning_tokens", u?.reasoning ? kilo(u.reasoning) : null],
    ["agents.cost", s.cost > 0 ? money(s.cost) : null],
  ].filter((row) => row && row[1]);
  return html`
    <div class="as-details" tabindex="0">
      ${s.title?.length > 60 && html`<h3>${s.title}</h3>`}
      <${Where} s=${s} full />
      ${s.tokens && html`<${Context} s=${s} />`}
      ${rows.length > 0 && html`<dl>${rows.map(([key, value]) => html`<div key=${key}><dt>${t(key)}</dt><dd>${value}</dd></div>`)}</dl>`}
    </div>`;
}

function Session({ agent, id, pick }) {
  const [view, setView] = hooks.useState(pick ? "agents" : "overview");
  const [open, setOpen] = hooks.useState(pick ? { agents: pick } : {});
  const from = hooks.useRef(null);
  const two = useMedia("(min-width: 900px)");
  const s = (state.value.agents?.sessions ?? []).find((x) => x.agent === agent && x.id === id);
  const request = s?.approvals?.[0];
  hooks.useEffect(() => {
    if (request) {
      setView("overview");
      setOpen({});
    }
  }, [request]);
  hooks.useEffect(() => {
    if (s) return;
    const timer = setTimeout(closeSheet, 1500);
    return () => clearTimeout(timer);
  }, [!s]);
  const talk = useTalk(s?.talk && !s.private && ["overview", "talk"].includes(view) ? `/p/agents/conversation?${new URLSearchParams({ agent, id })}` : null, s?.status);
  if (!s) return html`<div class="sheet-body"><${Empty} icon="check" title=${t("agents.this_session_has_ended")} /></div>`;
  const log = [...(s.log ?? [])].reverse();
  const files = Object.entries(s.files ?? {})
    .map(([file, f]) => ({ ...f, file, text: f.name }))
    .sort((a, b) => b.t - a.t);
  const agents = agentsOf(s).length,
    busy = running(s);
  const asking = Boolean(request) || ATTENTION.includes(s.status);
  const readable = !s.private && talk !== false;
  const views = [
    { id: "overview", icon: asking ? ASK_ICON[s.status] : "pulse", label: t(request && access.value !== "view" ? "hub.answer" : "agents.overview"), alert: asking },
    s.talk && readable && { id: "talk", icon: "chat", label: t("agents.conversation") },
    !s.private && { id: "agents", icon: "bot", label: t("agents.agents"), n: busy || agents, live: busy > 0 },
    files.length > 0 && { id: "files", icon: "edit", label: t("agents.files"), n: files.length },
    log.length > 0 && { id: "details", icon: "info", label: t("agents.show_details") },
  ].filter(Boolean);
  const current = views.some((v) => v.id === view) ? view : "overview";
  const show = (key, value) => {
    from.current = document.activeElement;
    setOpen({ ...open, [key]: value });
  };
  const back = () => {
    setOpen({ ...open, [current]: null });
    setTimeout(() => from.current?.focus({ preventScroll: true }));
  };
  const go = (next, value) => {
    if (value || next === current) setOpen({ ...open, [next]: value ?? null });
    setView(next);
  };
  const onTabKey = (e) => {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = views[(views.findIndex((v) => v.id === current) + step + views.length) % views.length].id;
    setView(next);
    e.currentTarget.querySelector(`[data-view="${next}"]`)?.focus();
  };
  const onKey = (e) => {
    if (e.key !== "Escape" || two || !open[current]) return;
    e.stopPropagation();
    back();
  };
  const since = s.status === "working" && (turnLive(s) ? s.turn.at : flowsOf(s, true)[0]?.since);
  return html`
    <div class=${`sheet-body as${two ? " two" : ""}`} data-noswipe onKeyDown=${onKey}>
      <header class="as-head">
        <p class=${asking ? "alert" : ""}><span class=${`as-dot ${s.status}`} /><span>${status(s)} ${since ? html`<${Elapsed} since=${since} />` : s.status !== "working" && !request && html`<${Ago} at=${s.since} />`}</span></p>
        <h2>${s.title || s.project}</h2>
      </header>
      <div class="as-nav" role="tablist" hidden=${views.length === 1} onKeyDown=${onTabKey}>
        ${views.map(
          (v) => html`
          <button key=${v.id} role="tab" data-view=${v.id} class=${v.alert ? "alert" : ""} aria-selected=${v.id === current} tabindex=${v.id === current ? 0 : -1} onClick=${() => go(v.id)}>
            <${Icon} name=${v.icon} size=${20} /><span class="as-nav-label">${v.label}</span>${v.n > 0 && html`<span class=${`as-nav-n${v.live ? " live" : ""}`}>${v.n}</span>`}
          </button>`
        )}
      </div>
      <div class="as-side"><${Where} s=${s} />${s.tokens && html`<${Context} s=${s} short />`}</div>
      <div class="as-view" role="tabpanel" aria-label=${views.find((v) => v.id === current).label}>
        ${
          current === "talk"
            ? html`<${Conversation} s=${s} talk=${talk} />`
            : current === "agents"
              ? html`<${Agents} s=${s} go=${go} two=${two} readable=${readable} open=${open.agents} onOpen=${(key) => show("agents", key)} onBack=${back} />`
              : current === "files"
                ? html`<${Files} s=${s} two=${two} files=${files} edits=${log.filter((e) => e.diff)} picked=${open.files} onPick=${(diff) => show("files", diff)} onBack=${back} />`
                : current === "details"
                  ? html`<${Details} s=${s} />`
                  : html`<${Overview} s=${s} talk=${talk || null} files=${files} log=${log} asking=${asking} go=${go} />`
        }
      </div>
    </div>`;
}

const SessionSheet = (p) => html`<${Session} key=${p.opened} ...${p} />`;
const openSession = (agent, id, pick) => openSheet(SessionSheet, { agent, id, pick, opened: Date.now() });

function Sessions({ w }) {
  const all = state.value.agents?.sessions ?? [];
  const sessions = w.only && w.only !== "all" ? all.filter((s) => s.agent === w.only) : all;
  if (!sessions.length) {
    return html`<${Empty} icon="bot" title=${t("agents.no_sessions_running")} hint=${t("agents.your_agent_sessions_will_show_up")} />`;
  }
  return html`<ul class="ag">${sessions.map((s) => html`<${SessionRow} key=${s.agent + s.id} s=${s} w=${w} />`)}</ul>`;
}

function dismiss(s) {
  return fetch("/p/agents/dismiss", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agent: s.agent, id: s.id }),
  }).catch(() => {});
}

function SessionRow({ s, w }) {
  const [leaving, setLeaving] = hooks.useState(false);
  const remove = () => {
    if (editing.value) return;
    setLeaving(true);
    setTimeout(() => dismiss(s), 200);
  };
  return html`
    <li class=${`${s.status}${leaving ? " leaving" : ""}`}>
      <button class=${`ag-item ${s.status}`} disabled=${w.expand === false}
        onClick=${() => !editing.value && openSession(s.agent, s.id)}>
        ${w.dashy ? html`<${Dashy} look=${leadLook(s.agent)} x=${s} W=${26} H=${24} />` : html`<span class="ag-dot" />`}
        <span class="ag-main">
          <span class="ag-project">${s.title || s.project}${running(s) > 0 && html`<span class="ag-subs"><${Icon} name="bot" size=${14} />${running(s)}</span>`}${s.tokens && html`<span class="ag-ctx" title=${t("agents.context_used", { used: kilo(s.tokens.used), size: kilo(s.tokens.size), pct: s.tokens.pct })}>${t("agents.context_pct", { pct: s.tokens.pct })}</span>`}${s.plan && s.status !== "ended" && html`<span class="ag-ctx" title=${stepLine(s.plan)}>${s.plan.done}/${s.plan.n}</span>`}<${Doing} s=${s} /></span>
          <span class="ag-status">${s.machine ? `${machineName(s.machine)} · ` : ""}${s.title ? `${s.project} · ` : ""}${status(s)}${s.detail ? `, ${s.detail}` : ""}</span>
        </span>
      </button>
      <button class="ag-x" aria-label=${t("agents.remove_project_from_the_list", { project: s.title || s.project })} onClick=${remove}>
        <${Icon} name="x" size=${18} />
      </button>
      ${s.approvals?.map((id) => html`<${Approval} key=${id} id=${id} />`)}
    </li>`;
}

const stepName = (plan, i) => plan.steps[i].text || t("agents.step_n", { n: i + 1 });
const stepNow = (plan) => plan.steps.findIndex((x) => x.status === "now");
function stepLine(plan) {
  const i = stepNow(plan);
  return i < 0 ? t("agents.steps_done", { done: plan.done, n: plan.n }) : `${i + 1}/${plan.n} ${stepName(plan, i)}`;
}

function Left({ x }) {
  useTick(5000);
  const left = leftOf(x, now());
  if (left === null) return null;
  const about = left < 90 ? Math.ceil(left / 10) * 10 : left;
  return left < -30 ? t("agents.longer_than_usual") : left < 10 ? t("agents.almost_done") : t("agents.about_left", { time: took(about) });
}

const isLate = (x) => x.status === "working" && (leftOf(x, now()) ?? 0) < -30;
const leadOf = (s) => ({ ...s, lead: true, began: s.status === "working" && turnLive(s) ? s.turn.at : undefined });

function sayOf(s, id, x) {
  if (stuck(x)) return t("agents.stuck_on", { what: x.fails.text || t("agents.command_hidden") });
  if (id !== LEAD) return agentLine(x);
  if (s.private || ATTENTION.includes(s.status)) return status(s);
  return s.status === "working" && s.act === "agent" ? t("agents.waits_for_its_agents") : headline(s);
}

function Timing({ id, x }) {
  useTick(15000);
  if (stuck(x)) return t("agents.stuck_for", { time: took(now() - x.fails.since) });
  if (x.status !== "working") return id !== LEAD && x.took > 0 ? t("agents.finished_in", { time: took(x.took) }) : id === LEAD ? "" : t(SUB_TEXT[x.status]);
  if (leftOf(x, now()) !== null) return html`<${Left} x=${x} />`;
  if (x.plan) return t("agents.step_of", { i: Math.min(x.plan.n, x.plan.done + 1), n: x.plan.n });
  return x.began ? t("agents.for_time", { time: took(now() - x.began) }) : t("agents.running");
}

function Ideas({ s }) {
  const [open, setOpen] = hooks.useState(null);
  const [note, setNote] = hooks.useState("");
  const [prompt, setPrompt] = hooks.useState("");
  const reply = state.value.agents_approvals?.[s.approvals?.[0]]?.reply;
  const asked = hooks.useRef("");
  const read = async (idea) => {
    asked.current = idea;
    const body = JSON.stringify({ agent: s.agent, id: s.id, idea, do: "read" });
    const answer = await fetch("/p/agents/idea", { method: "POST", headers: { "Content-Type": "application/json" }, body }).catch(() => null);
    if (!answer?.ok) return asked.current === idea && setNote(t("agents.didnt_work"));
    const found = await answer.json();
    if (asked.current === idea) setPrompt(found.prompt);
  };
  const act = async (idea, what) => {
    if (editing.value) return;
    const failed = await post("/p/agents/idea", { agent: s.agent, id: s.id, idea, do: what });
    setNote(failed || (what === "copy" ? t("agents.copied_on_the_pc") : ""));
  };
  return html`
    <ul class="ap-ideas">
      ${s.ideas.map(
        (x) => html`
        <li key=${x.id}>
          <button class="ap-idea" aria-expanded=${open === x.id} disabled=${access.value === "view"} onClick=${() => {
            setNote("");
            setPrompt("");
            setOpen(open === x.id ? null : x.id);
            if (open !== x.id) read(x.id);
          }}>
            <${Icon} name="star" size=${16} />
            <span class="ap-text">${x.text}</span>
          </button>
          ${
            open === x.id &&
            html`
            ${prompt && prompt !== x.text && html`<p class="ap-prompt">${prompt}</p>`}
            <div class="ap-do">
              ${reply && html`<button class="us-btn primary" onClick=${() => act(x.id, "send")}>${t("agents.send_to_who", { who: NAMES[s.agent] })}</button>`}
              <button class=${`us-btn${reply ? "" : " primary"}`} onClick=${() => act(x.id, "copy")}>${t("agents.copy_on_the_pc")}</button>
              <button class="us-btn" onClick=${() => act(x.id, "discard")}>${t("agents.discard")}</button>
            </div>
            ${note && html`<p class="us-note" role="status">${note}</p>`}`
          }
        </li>`
      )}
    </ul>`;
}

// Claude shows when he works alone, or next to the agents he left in the background.
function crewOf(s) {
  const since = s.turn?.at ?? s.since;
  const agents = [
    ...flowsOf(s, true).flatMap((flow) => Object.entries(flow.agents).filter(([, x]) => x.status === "working")),
    ...subsOf(s).filter(([, x]) => x.status === "working" || (x.status !== "unknown" && s.status === "working" && x.since >= since)),
  ].sort(byArrival);
  const busy = agents.some(([, x]) => x.status === "working");
  const alone = !busy || ATTENTION.includes(s.status) || (s.status === "working" && s.act && s.act !== "agent");
  return [...(alone ? [[LEAD, leadOf(s)]] : []), ...agents];
}

function End({ s, crew }) {
  useTick(15000);
  const at = (left) => hour(now() + left);
  const mine = s.status === "working" && s.plan ? leftOf(s, now()) : null;
  if (mine > 0) return html`<span>${t("agents.done_around", { time: at(mine) })}</span>`;
  const lefts = crew.filter(([id, x]) => id !== LEAD && x.status === "working").map(([, x]) => (stuck(x) ? null : leftOf(x, now())));
  const last = lefts.length && lefts.every((left) => left !== null) ? Math.max(...lefts) : 0;
  if (last > 0) return html`<span>${t("agents.agents_done_around", { time: at(last) })}</span>`;
  return s.status === "working" && turnLive(s) ? html`<span>${t("agents.for_time", { time: took(now() - s.turn.at) })}</span>` : null;
}

function useSize() {
  const box = hooks.useRef(null);
  const [size, setSize] = hooks.useState(null);
  hooks.useLayoutEffect(() => {
    const fit = () =>
      setSize((old) => (old?.w === box.current.clientWidth && old?.h === box.current.clientHeight ? old : { w: box.current.clientWidth, h: box.current.clientHeight }));
    const watch = new ResizeObserver(fit);
    watch.observe(box.current);
    fit();
    return () => watch.disconnect();
  }, []);
  return [box, size];
}

function Team({ s, crew, size, pick }) {
  const { shown, cols, side, say, k, bare } = fitTeam(size.w, size.h, crew.length);
  return html`
    <div class=${`tm-team${side ? " side" : ""}`} style=${{ gridTemplateColumns: `repeat(${Math.min(cols, shown)}, minmax(0, 1fr))` }}>
      ${crew.slice(0, shown).map(
        ([id, x]) => html`
        <button key=${id} class=${stuck(x) ? "stuck" : ""} aria-label=${nameOf(s, id, x)} onClick=${() => pick(id)}>
          <${Dashy} look=${lookFor(s, id)} x=${x} W=${bare ? 30 : 44} H=${bare ? 30 : 34} k=${k} late=${isLate(x)} />
          ${!bare && html`<span><b>${nameOf(s, id, x)}</b>${say && html`<p>${sayOf(s, id, x)}</p>`}<small><${Timing} id=${id} x=${x} /></small></span>`}
        </button>`
      )}
    </div>`;
}

function Race({ s, crew, size, pick }) {
  useTick(15000);
  const { shown, kind, k } = fitRace(size.w, size.h, crew.length);
  return html`
    <div class=${`tm-race ${kind}`}>
      ${crew.slice(0, shown).map(([id, x]) => {
        const share = shareOf(x, now());
        return html`
        <button key=${id} class=${stuck(x) ? "stuck" : x.status} aria-label=${nameOf(s, id, x)} onClick=${() => pick(id)}>
          ${kind !== "bare" && html`<span><b>${nameOf(s, id, x)}</b>${kind !== "slim" && html`<p>${sayOf(s, id, x)}</p>`}</span>`}
          <div class="tm-lane" style=${{ height: `${30 * k}px` }}>
            <i style=${{ transform: `scaleX(${share})` }} />
            <div style=${{ left: `${share * 100}%` }}><${Dashy} look=${lookFor(s, id)} x=${x} W=${30} H=${30} k=${k} run late=${isLate(x)} /></div>
          </div>
          ${["wide", "tall"].includes(kind) && html`<small><${Timing} id=${id} x=${x} /></small>`}
        </button>`;
      })}
    </div>`;
}

function Progress({ w }) {
  const [picked, setPicked] = hooks.useState(null);
  const kept = hooks.useRef(null);
  const [box, size] = useSize();
  const keyOf = (s) => `${s.agent} ${s.id}`;
  const all = (state.value.agents?.sessions ?? []).filter((s) => !w.only || w.only === "all" || s.agent === w.only);
  const busy = all.filter((s) => s.status === "working" || ATTENTION.includes(s.status));
  const list = busy.length ? busy : all.slice(0, 1);
  const find = (key) => list.find((s) => keyOf(s) === key);
  // Two sessions at work swap places in the list at each event, so the one on screen stays until it is done or another one asks.
  const s = find(picked) ?? list.find((x) => ATTENTION.includes(x.status)) ?? find(kept.current) ?? list[0];
  kept.current = s && keyOf(s);
  let crew = s ? crewOf(s) : [];
  const open = (id) => !editing.value && openSession(s.agent, s.id, s.private ? undefined : id);
  const Look = w.look === "race" ? Race : Team;
  const fit = size && (w.look === "race" ? fitRace : fitTeam)(size.w, size.h, crew.length);
  const rest = fit ? crew.length - fit.shown : 0;
  if (rest > 0) crew = [...crew].sort((a, b) => stuck(b[1]) - stuck(a[1]));
  return html`
    <div class="ap">
      ${
        s
          ? html`
        <header class="ap-head">
          <button onClick=${() => open()}><b>${s.title || s.project}</b><${End} s=${s} crew=${crew} /></button>
          ${list.length > 1 && html`<div class="ap-tabs">${list.slice(0, 5).map((x) => html`<button key=${keyOf(x)} class=${ATTENTION.includes(x.status) ? "alert" : ""} aria-pressed=${x === s} aria-label=${x.title || x.project} onClick=${() => setPicked(keyOf(x))}><i /></button>`)}</div>`}
        </header>
        ${s.approvals?.map((id) => html`<${Approval} key=${id} id=${id} />`)}`
          : html`<${Empty} icon="bot" title=${t("agents.no_sessions_running")} hint=${t("agents.your_agent_sessions_will_show_up")} />`
      }
      <div class="tm-box" ref=${box} hidden=${!s}>
        ${s && size && html`<${Look} s=${s} crew=${crew} size=${size} pick=${open} />`}
        ${rest > 0 && html`<button class="tm-rest" onClick=${() => open(crew[fit.shown][0])}>${size.w < 160 ? `+${rest}` : t("agents.and_n_more", { n: rest })}</button>`}
      </div>
    </div>`;
}

function when(resetsAt, now) {
  const minutes = Math.max(0, Math.round((resetsAt * 1000 - now) / 60000));
  if (minutes < 60) return t("agents.resets_in_n_min", { n: minutes });
  if (minutes < 48 * 60) return t("agents.resets_in_n_h", { n: Math.round(minutes / 60) });
  return t("agents.resets_in_n_d", { n: Math.round(minutes / 1440) });
}

// The server computes each window's pace (pace.py): the share of the window gone by, and whether the quota is
// spent faster than that (over, fast), about as fast (on) or slower (calm), with when it would run out.
const PACE_TEXT = { over: "agents.pace_over", fast: "agents.pace_fast", on: "agents.pace_on", calm: "agents.pace_calm" };
const fullAt = (w) => (w.pace?.full_at ? w.pace.full_at * 1000 : null);

function Track({ pct, pace, cls }) {
  return html`<span class=${`${cls}-track`}>
    <span class=${`${cls}-fill`} style=${{ width: `${Math.min(100, pct)}%` }} />
    ${pace && html`<i class=${`${cls}-tick`} style=${{ left: `${Math.min(100, pace.elapsed * 100)}%` }} title=${t("agents.time_gone_by")} />`}
  </span>`;
}

function fullIn(at, now) {
  const minutes = Math.max(1, Math.round((at - now) / 60000));
  if (minutes < 120) return t("agents.runs_out_in_n_min", { n: minutes });
  if (minutes < 48 * 60) return t("agents.runs_out_in_n_h", { n: Math.round(minutes / 60) });
  return t("agents.runs_out_in_n_d", { n: Math.round(minutes / 1440) });
}

function Usage({ w = {} }) {
  const a = state.value.agents ?? {};
  const [now, setNow] = hooks.useState(Date.now());
  hooks.useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 60000);
    return () => clearInterval(id);
  }, []);
  const rows = [];
  for (const agent of ["claude", "codex"]) {
    for (const [key, label] of [
      ["five_hour", t("agents.5_h")],
      ["seven_day", t("agents.7_d")],
    ]) {
      const w = a[agent]?.[key];
      if (w) rows.push({ label: `${NAMES[agent]}, ${label}`, pct: w.pct, note: when(w.resets_at, now), full: fullAt(w), pace: w.pace });
    }
  }
  for (const [, x] of windowsOf(a.claude).filter(([, x]) => x.label)) {
    rows.push({ label: `${NAMES.claude}, ${t("agents.7_d")} ${x.label}`, pct: x.pct, note: when(x.resets_at, now), full: fullAt(x), pace: x.pace });
  }
  const gemini = windowsOf(a.gemini).sort(([, x], [, y]) => y.pct - x.pct)[0];
  if (gemini) rows.push({ label: `Gemini, ${gemini[0]}`, pct: gemini[1].pct, note: when(gemini[1].resets_at, now) });
  for (const p of Object.values(a.providers ?? {})) {
    const top = windowsOf(p.windows).sort(([, x], [, y]) => y.pct - x.pct)[0];
    if (top) {
      const [key, w] = top;
      rows.push({ label: `${p.name}, ${windowLabel(key, w)}`, pct: Math.round(w.pct), note: w.resets_at ? when(w.resets_at, now) : "", full: fullAt(w), pace: w.pace });
    }
  }
  const top = rows.reduce((highest, row) => (!highest || row.pct > highest.pct ? row : highest), null);
  const stored = [...(a.codex?.resets ?? []).map((c) => ({ ...c, who: "Codex" })), ...(a.claude?.resets ?? []).map((c) => ({ ...c, who: "Claude" }))];
  const resets = stored.length;
  const soon = expiring(stored, now)[0];
  const open = () => !editing.value && openSheet(UsageSheet, { w });
  return html`
    <div class="au" role="button" tabIndex="0" aria-label=${t("agents.open_agent_usage")} onClick=${open}
      onKeyDown=${(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          open();
        }
      }}>
      ${
        top
          ? html`<span class=${`au-top${top.pct >= 80 ? " high" : ""}`} aria-hidden="true">
        <b data-fit>${top.pct}<small> %</small>${soon && html`<i class="au-alert" />`}</b><span>${top.label}</span>
      </span>`
          : html`<${Empty} icon="battery" title=${t("agents.usage_not_known_yet")} hint=${t("agents.it_will_show_up_after_your")} />`
      }
      ${rows.map(
        (r) => html`
        <div key=${r.label} class=${`au-row${r.pct >= 80 ? " high" : ""}`}>
          <span class="au-label">${r.label}</span>
          <span class="au-pct">${r.pct} %</span>
          <${Track} pct=${r.pct} pace=${r.pace} cls="au" />
          <span class=${`au-note${r.full ? " soon" : ""}`}>${r.full ? fullIn(r.full, now) : r.note}</span>
        </div>`
      )}
      ${
        soon
          ? html`
        <span class="au-resets soon" role="status"><${Icon} name="alert" size=${16} /><span class="long">${t("agents.a_reset_expires", { who: soon.who, when: within(soon.expires, now) })}</span><span class="short">${t("agents.expires_when", { when: within(soon.expires, now) })}</span></span>`
          : resets > 0 &&
            html`
        <span class="au-resets"><${Icon} name="repeat" size=${16} /><span class="long">${t(resets > 1 ? "agents.n_resets_stored" : "agents.n_reset_stored", { n: resets })}</span><span class="short">${t(resets > 1 ? "agents.n_resets" : "agents.n_reset", { n: resets })}</span></span>`
      }
      ${w.cost && a.cost && html`<span class="au-cost">${t("agents.cost_n_days", { days: a.cost.days, cost: money(a.cost.total, a.cost.currency) })}</span>`}
    </div>`;
}

const WINDOW_NAMES = {
  five_hour: "agents.5_hours",
  seven_day: "agents.7_days",
  seven_day_opus: "agents.7_days_opus",
  seven_day_sonnet: "agents.7_days_sonnet",
  spend_limit: "agents.extra_usage",
  session: "agents.session_window",
  week: "agents.weekly",
  month: "agents.monthly",
  credits: "agents.credits",
};
function windowLabel(key, w) {
  if (w.label) return key.startsWith("seven_day_") ? t("agents.7_days_model", { model: w.label }) : w.label;
  if (WINDOW_NAMES[key]) return t(WINDOW_NAMES[key]);
  if (w.span) return w.span < 2 * 86400 ? t("agents.n_hours", { n: Math.round(w.span / 3600) }) : t("agents.n_days", { n: Math.round(w.span / 86400) });
  return key.replace(/_/g, " ");
}
const windowsOf = (usage) =>
  Object.entries(usage ?? {})
    .filter(([, w]) => w && typeof w.pct === "number")
    .sort(([a], [b]) => (Object.keys(WINDOW_NAMES).indexOf(a) + 1 || 99) - (Object.keys(WINDOW_NAMES).indexOf(b) + 1 || 99));
const at = (resetsAt) =>
  new Date(resetsAt * 1000).toLocaleString(
    locale(),
    resetsAt * 1000 - Date.now() > 20 * 3600e3 ? { weekday: "short", hour: "2-digit", minute: "2-digit" } : { hour: "2-digit", minute: "2-digit" }
  );

const SOON = 3 * 86400e3;
const expiring = (resets, now) => (resets ?? []).filter((c) => c.expires && c.expires * 1000 - now < SOON).sort((a, b) => a.expires - b.expires);
function within(seconds, now) {
  const hours = (seconds * 1000 - now) / 3600e3;
  if (hours < 1) return t("agents.in_under_an_hour");
  if (hours < 36) return t("agents.in_n_hours", { n: Math.round(hours) });
  return t("agents.in_n_days", { n: Math.round(hours / 24) });
}
const day = (seconds) => new Date(seconds * 1000).toLocaleDateString(locale(), { day: "numeric", month: "long" });
const OUTCOMES = {
  nothingToReset: "agents.nothing_to_reset_right_now_you",
  noCredit: "agents.this_reset_isnt_available_anymore",
  alreadyRedeemed: "agents.this_reset_was_already_used",
};

function Resets({ resets, reading, failed, now }) {
  const [confirming, setConfirming] = hooks.useState(null);
  const [busy, setBusy] = hooks.useState(false);
  const [note, setNote] = hooks.useState("");
  async function use(credit) {
    setBusy(true);
    setNote("");
    try {
      const r = await fetch("/p/agents/codex-reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ credit }),
      });
      const body = await r.json().catch(() => ({}));
      if (body.outcome === "reset") return closeSheet();
      setNote(t(OUTCOMES[body.outcome] ?? "agents.codex_couldnt_use_this_reset_try"));
    } catch {
      setNote(t("agents.codex_couldnt_use_this_reset_try"));
    }
    setBusy(false);
    setConfirming(null);
  }
  return html`
    <div class="us-resets">
      <p class="us-resets-head">
        <${Icon} name="repeat" size=${18} /><span>${t("agents.stored_resets")}</span>
        ${resets && html`<b>${resets.length}</b>`}
      </p>
      ${
        !resets
          ? html`<p class="us-quiet">${failed ? t("agents.codex_didnt_answer_your_resets_will") : t("agents.checking_your_resets")}</p>`
          : !resets.length
            ? html`<p class="us-quiet">${t("agents.no_stored_resets_right_now")}</p>`
            : resets.map(
                (c) => html`
          <div key=${c.id} class=${`us-credit${confirming === c.id ? " on" : ""}${expiring([c], now).length ? " soon" : ""}`}>
            ${
              confirming === c.id
                ? html`
              <p class="us-confirm">${t("agents.use_this_reset_your_codex_5")}</p>
              <div class="us-actions">
                <button class="us-btn" disabled=${busy} onClick=${() => setConfirming(null)}>${t("agents.cancel")}</button>
                <button class="us-btn primary" disabled=${busy} onClick=${() => use(c.id)}>${busy ? t("agents.using_it") : t("agents.use")}</button>
              </div>`
                : html`
              <span class="us-credit-main">
                <span class="us-credit-title">${c.title || t("agents.full_reset")}</span>
                ${
                  c.expires &&
                  (expiring([c], now).length
                    ? html`<span class="us-soon"><${Icon} name="alert" size=${14} />${t("agents.expires_when_on_date", { when: within(c.expires, now), date: day(c.expires) })}</span>`
                    : html`<span class="us-quiet">${t("agents.expires_date", { date: day(c.expires) })}</span>`)
                }
              </span>
              <button class="us-btn" disabled=${reading} onClick=${() => {
                setNote("");
                setConfirming(c.id);
              }}>${t("agents.use")}</button>`
            }
          </div>`
              )
      }
      ${note && html`<p class="us-note" role="status">${note}</p>`}
    </div>`;
}

function UsageCard({ agent, usage, now, reading, failed }) {
  const name = usage.name || NAMES[agent];
  const credits = typeof usage.credits === "object" ? usage.credits : null;
  const extras = [
    usage.left_usd != null && [t("agents.included_left"), money(usage.left_usd)],
    usage.prepaid_usd != null && [t("agents.prepaid_balance"), money(usage.prepaid_usd)],
    usage.purchased_usd != null && [t("agents.purchased_balance"), money(usage.purchased_usd)],
    typeof usage.credits === "number" && [t("agents.credits"), usage.credits],
  ].filter(Boolean);
  return html`
    <section class="us-card" aria-label=${name}>
      <header class="us-head">
        <span class="us-name">${name}</span>
        ${usage.plan && html`<span class="us-plan">${usage.plan[0].toUpperCase() + usage.plan.slice(1)}</span>`}
      </header>
      ${usage.stale && html`<p class="us-quiet">${t("agents.usage_not_up_to_date", { who: name })}</p>`}
      <div class="us-windows">
        ${windowsOf(usage.windows ?? usage)
          .map(([key, w]) => [key, w, fullAt(w)])
          .map(
            ([key, w, full]) => html`
          <div key=${key} class=${`us-window${w.pct >= 80 || w.pace?.state === "over" ? " high" : ""}`}>
            <span class="us-label">${windowLabel(key, w)}</span>
            <span class="us-pct">${Math.round(w.pct)}<small> %</small></span>
            <${Track} pct=${w.pct} pace=${w.pace} cls="us" />
            ${w.resets_at > 0 && html`<span class="us-reset">${when(w.resets_at, now)}<span class="us-at">${t("agents.at_time", { time: at(w.resets_at) })}</span></span>`}
            ${w.pace && html`<span class=${`us-reset us-pace ${w.pace.state}`}>${t(PACE_TEXT[w.pace.state])}<span class="us-at">${t("agents.pct_of_the_window_gone", { pct: Math.round(w.pace.elapsed * 100) })}</span></span>`}
            ${full && html`<span class="us-reset us-full">${t("agents.at_this_pace")}<span class="us-at">${fullIn(full, now)}, ${t("agents.at_time", { time: at(full / 1000) })}</span></span>`}
          </div>`
          )}
      </div>
      ${credits && html`<p class="us-credits"><span>${t("agents.credits")}</span><b>${credits.unlimited ? t("agents.unlimited") : credits.balance}</b></p>`}
      ${extras.map(([label, value]) => html`<p key=${label} class="us-credits"><span>${label}</span><b>${value}</b></p>`)}
      ${usage.payg && html`<p class="us-quiet">${t("agents.pay_as_you_go_is_on")}</p>`}
      ${usage.source === "codexbar" && html`<p class="us-quiet">${t("agents.read_by_codexbar")}</p>`}
      ${
        agent === "claude" &&
        usage.resets?.length > 0 &&
        html`
        <div class="us-resets">
          <p class="us-resets-head"><${Icon} name="repeat" size=${18} /><span>${t("agents.stored_resets")}</span><b>${usage.resets.length}</b></p>
          ${usage.resets.map(
            (c) => html`
            <div key=${c.id} class=${`us-credit${expiring([c], now).length ? " soon" : ""}`}>
              <span class="us-credit-main">
                <span class="us-credit-title">${c.title || t("agents.full_reset")}</span>
                ${
                  c.expires &&
                  (expiring([c], now).length
                    ? html`<span class="us-soon"><${Icon} name="alert" size=${14} />${t("agents.expires_when_on_date", { when: within(c.expires, now), date: day(c.expires) })}</span>`
                    : html`<span class="us-quiet">${t("agents.expires_date", { date: day(c.expires) })}</span>`)
                }
              </span>
            </div>`
          )}
          <p class="us-quiet">${t("agents.use_it_on_claude_ai")}</p>
        </div>`
      }
      ${agent === "codex" && html`<${Resets} resets=${usage.resets ?? (reading || failed ? null : [])} reading=${reading} failed=${failed} now=${now} />`}
    </section>`;
}

function Cost({ cost }) {
  return html`
    <section class="us-card" aria-label=${t("agents.cost_n_days_title", { days: cost.days })}>
      <header class="us-head">
        <span class="us-name">${t("agents.cost_n_days_title", { days: cost.days })}</span>
        <span class="us-plan">${money(cost.total, cost.currency)}</span>
      </header>
      ${cost.providers.map(
        (p) => html`
        <p key=${p.name} class="us-credits"><span>${p.name}</span><b>${money(p.cost, cost.currency)} · ${kilo(p.tokens)}</b></p>`
      )}
      <p class="us-quiet">${t("agents.read_by_codexbar")}</p>
    </section>`;
}

function UsageSheet({ w }) {
  const a = state.value.agents ?? {};
  const [reading, setReading] = hooks.useState(true);
  const [failed, setFailed] = hooks.useState(false);
  const [refreshing, setRefreshing] = hooks.useState(false);
  const [now, setNow] = hooks.useState(Date.now());
  hooks.useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 30000);
    fetch("/p/agents/codex-limits")
      .then(
        (r) => setFailed(!r.ok),
        () => setFailed(true)
      )
      .finally(() => setReading(false));
    return () => clearInterval(id);
  }, []);
  const agents = ["claude", "codex", "gemini"].filter((agent) => windowsOf(a[agent]).length || a[agent]?.resets);
  const providers = Object.entries(a.providers ?? {});
  const refresh = async () => {
    setRefreshing(true);
    try {
      await run(w, "agents.refresh_usage");
    } finally {
      setRefreshing(false);
    }
  };
  return html`
    <div class="sheet-body us">
      <h2 class="sheet-title">${t("agents.agent_usage")}</h2>
      <p class="sheet-sub">${t("agents.quotas_go_back_to_zero_on")}</p>
      ${
        access.value !== "view" &&
        html`
        <button type="button" class="us-btn us-refresh" disabled=${refreshing} onClick=${refresh}>
          <${Icon} name="refresh" size=${16} />${t(refreshing ? "agents.checking_usage" : "agents.refresh_usage")}
        </button>`
      }
      ${
        agents.length || providers.length
          ? html`
        <div class="us-grid">
          ${agents.map((agent) => html`<${UsageCard} key=${agent} agent=${agent} usage=${a[agent]} now=${now} reading=${reading} failed=${failed} />`)}
          ${providers.map(([id, p]) => html`<${UsageCard} key=${id} agent=${id} usage=${p} now=${now} />`)}
          ${a.cost && html`<${Cost} cost=${a.cost} />`}
        </div>`
          : reading || refreshing
            ? html`<${Empty} icon="battery" title=${t("agents.checking_usage")} />`
            : html`<${Empty} icon="battery" title=${t("agents.usage_not_known_yet")} hint=${t("agents.it_will_show_up_after_your")} />`
      }
    </div>`;
}

registerWidget("agents.sessions", Sessions);
registerOpener("agents", ({ agent, id }) => openSession(agent, id));
registerWidget("agents.usage", Usage);
registerWidget("agents.progress", Progress);
