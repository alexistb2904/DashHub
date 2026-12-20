const { html, hooks, state, editing, access, run, registerWidget, registerOpener, Icon, openSheet, closeSheet, Approval, Markdown, TextField, t, locale, Empty } = window.DashHub;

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
  claude: "Claude", codex: "Codex", copilot: "Copilot", gemini: "Gemini", cursor: "Cursor",
  muse: "Muse", antigravity: "Antigravity", opencode: "OpenCode", amp: "Amp", hermes: "Hermes",
  grok: "Grok", qwen: "Qwen", workbuddy: "WorkBuddy", zcode: "ZCode", kiro: "Kiro", kimi: "Kimi",
  vibe: "Vibe", cline: "Cline", commandcode: "Command Code", droid: "Droid", auggie: "Auggie", pi: "Pi",
};
const machineName = (m) => (m.startsWith("wsl:") ? t("agents.wsl_name", { name: m.slice(4) }) : m);
const ATTENTION = ["approval", "waiting", "error"];
const hour = (t) => new Date(t * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit", second: "2-digit" });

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
  let oldN = 0, newN = 0;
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

function DiffView({ entry }) {
  const [diff, setDiff] = hooks.useState(undefined);
  hooks.useEffect(() => {
    let live = true;
    setDiff(cache.get(entry.diff));
    loadDiff(entry.diff).then((d) => live && setDiff(d)).catch(() => live && setDiff(null));
    return () => { live = false; };
  }, [entry.diff]);
  const lines = diff ? numbered(diff.diff) : [];
  const parts = entry.file.replace(/\\/g, "/").split("/");
  return html`
    <section class="as-diff" aria-label=${t("agents.change_to_file", { file: entry.text })}>
      <header class="as-diff-head">
        <span class="as-diff-name">${entry.text}</span>
        <span class="as-diff-path">${parts.slice(0, -1).join("/")}</span>
        <${Counts} add=${entry.add} del=${entry.del} />
      </header>
      ${entry.n > 1 && !entry.net && html`<p class="as-diff-note">${t("agents.showing_the_last_of_n_changes", { n: entry.n })}</p>`}
      ${diff === undefined ? html`<p class="as-diff-note">${t("agents.loading")}</p>`
        : diff === null ? html`<p class="as-diff-note">${t("agents.this_change_is_no_longer_available")}</p>`
        : html`<div class="as-code">
            ${lines.slice(0, MAX_SHOWN).map((l, i) => html`
              <div key=${i} class=${`as-line ${l.kind}`}><span class="as-n">${l.n}</span><span class="as-src">${l.text || " "}</span></div>`)}
            ${(lines.length > MAX_SHOWN || diff.truncated) && html`<p class="as-diff-note">${t("agents.the_rest_is_too_long_to")}</p>`}
          </div>`}
    </section>`;
}

const askTitle = (s) => s.approvals?.length || s.status === "approval" ? "agents.permission_requested"
  : s.status === "waiting" ? "agents.an_answer_is_needed" : "agents.the_session_stopped";
const askIcon = (s) => s.status === "error" ? "alert" : s.status === "waiting" ? "chat" : "lock";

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
        method: "POST", headers: { "Content-Type": "application/json" },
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
      <${TextField} multiline rows=${3} value=${text} disabled=${busy} label=${t("agents.your_reply")}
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
  const reply = first && state.value.agents_approvals?.[first]?.reply ? state.value.agents_approvals[first] : null;
  return html`
    <section class="as-pane as-ask">
      <header class="as-ask-head">
        <${Icon} name=${reply ? "chat" : askIcon(s)} size=${22} />
        <span class="as-ask-title">${reply ? reply.tool : t(askTitle(s))}</span>
        ${others.length > 0 && html`<span class="as-ask-more">${t("agents.n_more", { n: others.length })}</span>`}
      </header>
      ${reply ? html`<${ReplyPane} key=${first} id=${first} />` : first ? html`<${Approval} key=${first} id=${first} expanded />` : html`
        <div class="as-ask-body">
          ${s.choices ? html`<p class="as-ask-question">${s.detail}</p>` : s.detail && html`<code class="as-ask-detail">${s.detail}</code>`}
          ${s.choices?.length > 0 && html`
            <section class="as-ask-choices" aria-label=${t("agents.choices_offered")}>
              <span class="as-ask-label">${t("agents.choices_offered")}</span>
              <ul>${s.choices.map((c, i) => html`<li key=${i}>${c}</li>`)}</ul>
            </section>`}
          <p class="as-ask-how"><${Icon} name="monitor" size=${18} /><span>${t("agents.answer_in_who_on_the_pc", { who: NAMES[s.agent] })}</span></p>
        </div>`}
    </section>`;
}

function EmptyPane({ s }) {
  const who = NAMES[s.agent];
  return html`
    <section class="as-pane as-empty">
      ${s.status === "working"
        ? html`<${Empty} icon="branch" title=${t("agents.no_files_changed_yet")}
            hint=${t("agents.each_file_who_changes_shows_up", { who })} />`
        : html`<${Empty} icon="folder" title=${t("agents.no_files_changed")}
            hint=${t(s.status === "ended" ? "agents.who_didnt_change_any_files_in"
              : "agents.who_hasnt_changed_anything_in_this", { who })} />`}
    </section>`;
}

const kilo = (n) => n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : `${n}`;
const minutes = (m) => (m >= 60 ? `${Math.floor(m / 60)} h ${String(Math.round(m % 60)).padStart(2, "0")}` : `${Math.round(m)} min`);
const TESTS_TEXT = { pass: "agents.tests_passed", fail: "agents.tests_failed", stale: "agents.tests_out_of_date", none: "agents.tests_not_run" };
const money = (n, currency = "USD") => new Intl.NumberFormat(locale(), { style: "currency", currency }).format(n);
const took = (sec) => (sec < 60 ? t("agents.n_sec", { n: Math.max(0, Math.round(sec)) }) : minutes(sec / 60));

function useNow(live) {
  const [now, setNow] = hooks.useState(Date.now());
  hooks.useEffect(() => {
    if (!live) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [live]);
  return now;
}

function Facts({ s }) {
  const running = s.turn && s.turn.took == null && ["working", "approval", "waiting"].includes(s.status);
  const now = useNow(running);
  const u = s.usage;
  const rows = [
    ["agents.model", s.model],
    ["agents.effort", s.effort],
    s.turn && (s.turn.took != null ? ["agents.last_turn", took(s.turn.took)] : running ? ["agents.current_turn", took(now / 1000 - s.turn.at)] : null),
    ["agents.tokens_in_out", u && (u.in || u.out) ? `${kilo(u.in || 0)} / ${kilo(u.out || 0)}` : null],
    ["agents.cache_read", u?.cache_read ? kilo(u.cache_read) : null],
    ["agents.cache_written", u?.cache_write ? kilo(u.cache_write) : null],
    ["agents.reasoning_tokens", u?.reasoning ? kilo(u.reasoning) : null],
    ["agents.last_tool", s.tool],
  ].filter((row) => row && row[1]);
  if (!rows.length) return null;
  return html`<dl class="as-facts">${rows.map(([key, value]) => html`<div key=${key}><dt>${t(key)}</dt><dd>${value}</dd></div>`)}</dl>`;
}

const DOING = { reading: "agents.doing_reading", searching: "agents.doing_searching", testing: "agents.doing_testing" };

function Doing({ s }) {
  if (s.tests && s.status !== "ended") {
    return html`<span class=${`ag-doing ${s.tests.ok ? "ok" : "fail"}`}>${t(s.tests.ok ? "agents.tests_ok" : "agents.tests_failing")}</span>`;
  }
  return s.doing && s.status === "working" ? html`<span class="ag-doing">${t(DOING[s.doing])}</span>` : null;
}
const GIT_TEXT = { modified: "agents.still_changed", clean: "agents.committed_or_undone" };

function FileList({ s, files, shown, onPick }) {
  const [git, setGit] = hooks.useState(undefined);
  const names = files.map((f) => f.file).join("\n");
  hooks.useEffect(() => {
    let live = true;
    fetch(`/p/agents/git?${new URLSearchParams({ agent: s.agent, id: s.id })}`)
      .then((r) => (r.ok ? r.json() : null)).catch(() => null).then((d) => live && setGit(d));
    return () => { live = false; };
  }, [names]);
  return html`
    <div class="as-log as-files">
      <ol aria-label=${t("agents.files_changed")}>
        ${files.map((f) => {
          const g = git?.files?.[f.file];
          return html`<li key=${f.file} class="edit">
            <button class=${`as-edit${f === shown ? " on" : ""}`} aria-pressed=${f === shown} onClick=${() => onPick(f.diff)}>
              <span class="as-edit-main">
                <span class="as-edit-name">${f.name}</span>
                ${g && html`<span class=${`as-git ${g.state}`}>${t(GIT_TEXT[g.state])}</span>`}
                <span class="as-time">${t(f.net ? "agents.net_change" : f.n > 1 ? "agents.n_changes" : "agents.n_change", { n: f.n })}</span>
              </span>
              <${Counts} add=${f.add} del=${f.del} />
              <${Blocks} add=${f.add} del=${f.del} />
            </button>
          </li>`;
        })}
      </ol>
      ${git?.shared && html`<p class="as-git-note">${t("agents.another_session_works_in_this_repository")}</p>`}
      ${git?.outside?.length > 0 && html`
        <div class="as-git-note">
          <b>${t("agents.changed_outside_the_agent")}</b>
          <ul>${git.outside.map((p) => html`<li key=${p}>${p}</li>`)}</ul>
        </div>`}
    </div>`;
}

const DETAILS_KEY = "dashhub.agents.details";
const savedDetails = () => { try { return localStorage.getItem(DETAILS_KEY) !== "hidden"; } catch { return true; } };

function SessionSheet({ agent, id }) {
  const [picked, setPicked] = hooks.useState(null);
  const [talk, setTalk] = hooks.useState(null);
  const [view, setView] = hooks.useState("steps");
  const [details, setDetails] = hooks.useState(savedDetails);
  const toggleDetails = () => {
    const next = !details;
    setDetails(next);
    if (!next) setTalk(null);
    try { localStorage.setItem(DETAILS_KEY, next ? "shown" : "hidden"); } catch { /* private mode: kept until the sheet closes */ }
  };
  const s = (state.value.agents?.sessions ?? []).find((x) => x.agent === agent && x.id === id);
  const request = s?.approvals?.[0];
  hooks.useEffect(() => { if (request) { setPicked(null); setTalk(null); } }, [request]);
  hooks.useEffect(() => {
    if (s) return;
    const timer = setTimeout(closeSheet, 1500);
    return () => clearTimeout(timer);
  }, [!s]);
  if (!s) return html`<div class="sheet-body"><${Empty} icon="check" title=${t("agents.this_session_has_ended")} /></div>`;
  const log = [...(s.log ?? [])].reverse();
  const changes = log.filter((e) => e.diff);
  const files = Object.entries(s.files ?? {}).map(([file, f]) => ({ ...f, file, text: f.name })).sort((a, b) => b.t - a.t);
  const asking = Boolean(request) || ATTENTION.includes(s.status);
  const shown = (picked && (changes.find((e) => e.diff === picked) ?? files.find((f) => f.diff === picked)))
    || (asking ? null : view === "files" ? files[0] : changes[0] ?? files[0]);
  const added = files.reduce((n, e) => n + e.add, 0), removed = files.reduce((n, e) => n + e.del, 0);
  const pick = (diff) => { setPicked(diff); setTalk(null); };
  const foldable = Boolean(s.model || s.effort || s.turn || s.usage || s.tool || Object.keys(s.subagents ?? {}).length);
  return html`
    <div class="sheet-body as">
      <header class="as-head">
        <h2 class="sheet-title">${s.title || s.project}</h2>
        <p class="as-sub">
          <span class=${`as-dot ${s.status}`} />${status(s)}
          ${s.title && html`<span class="as-project"><${Icon} name="folder" size=${14} />${s.project}</span>`}
          ${s.branch && html`<span class="as-project"><${Icon} name="branch" size=${14} />${s.branch}</span>`}
          ${s.machine && html`<span class="as-project"><${Icon} name="computer" size=${14} />${machineName(s.machine)}</span>`}
          ${s.account && html`<span class="as-project"><${Icon} name="user" size=${14} />${s.account}</span>`}
          ${s.pr && html`<a class="as-project" href=${s.pr.url} target="_blank" rel="noopener noreferrer"><${Icon} name="branch" size=${14} />${t("agents.pr_number", { n: s.pr.number })}</a>`}
          ${s.background > 0 && html`<span class="as-ctx">${t("agents.background_running", { n: s.background })}</span>`}
          ${s.relay && html`<span class="as-project"><${Icon} name="bot" size=${14} />${t("agents.started_by", { who: s.relay })}</span>`}
          ${s.tokens && html`<span class="as-ctx">${t("agents.context_used", { used: kilo(s.tokens.used), size: kilo(s.tokens.size), pct: s.tokens.pct })}</span>`}
          ${s.cost > 0 && html`<span class="as-ctx">${money(s.cost)}</span>`}
          ${s.ponytail && html`
            <span class=${`as-ctx as-tests ${s.ponytail.tests.state}`}>${t(s.ponytail.tests.state === "pass" && !s.ponytail.tests.n ? "agents.tests_ok" : TESTS_TEXT[s.ponytail.tests.state], { n: s.ponytail.tests.n })}</span>
            ${s.ponytail.minutes > 0 && html`<span class="as-ctx">${t("agents.agent_time", { time: minutes(s.ponytail.minutes) })}</span>`}
            ${s.ponytail.tokens > 0 && html`<span class="as-ctx">${t("agents.tokens_used", { total: kilo(s.ponytail.tokens), out: kilo(s.ponytail.out) })}</span>`}`}
          ${s.premium > 0 && html`<span class="as-ctx">${t(s.premium > 1 ? "agents.n_premium_requests" : "agents.n_premium_request", { n: s.premium })}</span>`}
          ${files.length > 0 && html`<span class="as-total">${t(files.length > 1 ? "agents.n_files" : "agents.n_file", { n: files.length })} <${Counts} add=${added} del=${removed} /></span>`}
          ${foldable && html`
            <button class="as-more" aria-expanded=${details} onClick=${toggleDetails}>
              <${Icon} name=${details ? "chevron-up" : "chevron-down"} size=${18} /><span>${t(details ? "agents.hide_details" : "agents.show_details")}</span>
            </button>`}
        </p>
        ${details && html`<${Facts} s=${s} />`}
      </header>
      ${details && html`<${SubAgents} subs=${s.subagents} open=${talk} onOpen=${(sub) => setTalk(talk === sub ? null : sub)} />`}
      ${(files.length > 0 || s.talk) && html`
        <div class="as-tabs" role="tablist">
          <button role="tab" aria-selected=${view === "steps"} onClick=${() => setView("steps")}>${t("agents.steps")}</button>
          ${files.length > 0 && html`<button role="tab" aria-selected=${view === "files"} onClick=${() => setView("files")}>${t("agents.by_file")}</button>`}
          ${s.talk && html`<button role="tab" aria-selected=${view === "talk"} onClick=${() => setView("talk")}>${t("agents.conversation")}</button>`}
        </div>`}
      ${view === "talk" && s.talk ? html`<div class="as-body one"><${Conversation} s=${s} /></div>` : html`
      <div class="as-body">
        <div class="as-left">
        ${view === "files" && files.length ? html`<${FileList} s=${s} files=${files} shown=${!talk && shown} onPick=${pick} />` : html`
        <ol class="as-log" aria-label=${t("agents.latest_steps")}>
          ${log.length ? log.map((e, i) => e.diff ? html`
            <li key=${e.diff} class="edit">
              <button class=${`as-edit${e === shown && !talk ? " on" : ""}`} aria-pressed=${e === shown && !talk} onClick=${() => { setPicked(e.diff); setTalk(null); }}>
                <span class="as-edit-main">
                  <span class="as-edit-name">${e.text}</span>
                  ${e.by && html`<span class="as-by">${e.by}</span>`}
                  <span class="as-time">${hour(e.t)}</span>
                </span>
                <${Counts} add=${e.add} del=${e.del} />
                <${Blocks} add=${e.add} del=${e.del} />
              </button>
            </li>` : html`
            <li key=${e.t + "-" + i} class=${`step ${e.status}`}>
              <span class="as-time">${hour(e.t)}</span><span class="as-text">${e.text}</span>
            </li>`)
            : html`<li class="as-log-empty">${t("agents.no_steps_recorded_for_this_session")}</li>`}
        </ol>`}
        </div>
        <div class="as-side">
          ${asking && (shown || talk) && html`
            <button class="as-back" onClick=${() => { setPicked(null); setTalk(null); }}>
              <${Icon} name=${askIcon(s)} size=${20} /><span>${t(askTitle(s))}</span><span class="as-back-go">${t("agents.view")}</span>
            </button>`}
          ${talk && s.subagents?.[talk] ? html`<${SubTalk} key=${talk} s=${s} sub=${talk} onClose=${() => setTalk(null)} />`
            : shown ? html`<${DiffView} entry=${shown} />` : asking ? html`<${AskPane} s=${s} />` : html`<${EmptyPane} s=${s} />`}
        </div>
      </div>`}
    </div>`;
}

function SubTalk({ s, sub, onClose }) {
  const x = s.subagents[sub];
  const [talk, setTalk] = hooks.useState(undefined);
  hooks.useEffect(() => {
    let live = true;
    const load = () => fetch(`/p/agents/subagent?${new URLSearchParams({ agent: s.agent, id: s.id, sub })}`)
      .then((r) => (r.ok ? r.json() : null)).catch(() => null).then((d) => live && setTalk(d));
    load();
    const timer = x.status === "working" ? setInterval(load, 3000) : null;
    return () => { live = false; if (timer) clearInterval(timer); };
  }, [sub, x.status]);
  return html`
    <section class="as-talk" aria-label=${t("agents.conversation_of_name", { name: x.name || x.type })}>
      <header class="as-diff-head">
        <span class=${`as-dot ${x.status}`} />
        <span class="as-diff-name">${x.name || x.type}</span>
        ${x.name && html`<span class="as-diff-path">${x.type}</span>`}
        <button class="as-talk-x" aria-label=${t("agents.close_the_conversation")} onClick=${onClose}><${Icon} name="x" size=${18} /></button>
      </header>
      ${talk === undefined ? html`<p class="as-diff-note">${t("agents.loading")}</p>`
        : !talk?.messages?.length ? html`<p class="as-diff-note">${t("agents.nothing_to_read_in_this_conversation")}</p>`
        : html`<${Messages} talk=${talk} />`}
    </section>`;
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
            <ul>${q.options.map((o) => html`
              <li key=${o.label} class=${given(m, q, o) ? "on" : ""}><span>${o.label}</span>${o.description && html`<small>${o.description}</small>`}</li>`)}</ul>
            <p class="ask-answer">${m.answers === null ? t("agents.waiting_for_your_answer_here")
              : a === null || a === undefined ? t("agents.not_answered")
              : known ? "" : t("agents.you_answered", { answer: a })}</p>
          </div>`;
      })}
    </li>`;
}

const prose = (text) => Markdown ? html`<${Markdown} text=${text || ""} links />` : text;

function Messages({ talk }) {
  const list = hooks.useRef(null);
  const follow = hooks.useRef(true);
  hooks.useLayoutEffect(() => {
    if (follow.current) list.current.scrollTop = list.current.scrollHeight;
  }, [talk]);
  const onScroll = (e) => {
    const el = e.currentTarget;
    follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  };
  return html`
    <ol class="as-talk-list" ref=${list} tabindex="0" aria-label=${t("agents.conversation")} onScroll=${onScroll}>
      ${talk.cut && html`<li class="as-talk-cut">${t("agents.the_start_of_this_conversation_is")}</li>`}
      ${talk.messages.map((m, i) => m.role === "tool" ? html`
        <li key=${i} class=${`tool ${m.state || "done"}`}>
          <details>
            <summary>
              <span class=${`as-dot ${CALL_DOT[m.state] || "done"}`} aria-label=${t(CALL_TEXT[m.state] || CALL_TEXT.done)} />
              ${m.icon && html`<${Icon} name=${m.icon} size=${14} />`}
              <span class="as-talk-tool">${m.text}</span>
              ${m.sub && html`<span class="as-talk-arg">${m.sub}</span>`}
            </summary>
            <p class="as-talk-out">${m.result || (m.state === "running" ? t("agents.running") : t("agents.no_output"))}</p>
          </details>
        </li>`
        : m.role === "result" ? html`<li key=${i} class=${`result${m.error ? " error" : ""}`}>${m.text || t("agents.no_output")}</li>`
        : m.role === "thinking" ? html`
          <li key=${i} class="thinking"><details><summary>${t("agents.thinking")}</summary>${prose(m.text)}</details></li>`
        : m.role === "actions" ? html`
          <li key=${i} class=${`actions${m.failed ? " error" : ""}`}>
            <details>
              <summary>${t(m.n > 1 ? "agents.n_actions" : "agents.n_action", { n: m.n })}${m.failed > 0 && html` · ${t("agents.n_failed", { n: m.failed })}`}</summary>
              <ul>${m.items.map((x, j) => html`<li key=${j}>${x.icon && html`<${Icon} name=${x.icon} size=${14} />`}<span>${x.text}</span>${x.sub && html`<small>${x.sub}</small>`}</li>`)}
                ${m.n > m.items.length && html`<li class="more">${t("agents.and_n_more", { n: m.n - m.items.length })}</li>`}</ul>
            </details>
          </li>`
        : m.role === "compact" ? html`
          <li key=${i} class="compact"><span>${t(m.trigger === "manual" ? "agents.compacted_manual" : "agents.compacted_auto", { before: kilo(m.before), after: kilo(m.after) })}</span></li>`
        : m.role === "ask" ? html`<${Ask} key=${i} m=${m} />`
        : m.role === "plan" ? html`
          <li key=${i} class="plan"><details open=${i === talk.messages.length - 1}><summary>${t("agents.plan")}</summary>${prose(m.text)}</details></li>`
        : html`<li key=${i} class=${`${m.role}${m.role === "assistant" ? (m.final ? " as-talk-final" : " as-talk-note") : ""}`}>
            ${m.relay && html`<span class="relay"><${Icon} name="bot" size=${13} />${t("agents.started_by", { who: m.relay })}</span>`}${prose(m.text)}</li>`)}
    </ol>`;
}

function Conversation({ s }) {
  const [talk, setTalk] = hooks.useState(undefined);
  hooks.useEffect(() => {
    let live = true;
    const load = () => fetch(`/p/agents/conversation?${new URLSearchParams({ agent: s.agent, id: s.id })}`)
      .then((r) => (r.ok ? r.json() : null)).catch(() => null).then((d) => live && setTalk(d));
    load();
    const timer = s.status === "working" ? setInterval(load, 3000) : null;
    return () => { live = false; if (timer) clearInterval(timer); };
  }, [s.agent, s.id, s.status]);
  return html`
    <section class="as-talk as-convo" aria-label=${t("agents.conversation")}>
      ${talk === undefined ? html`<p class="as-diff-note">${t("agents.loading")}</p>`
        : !talk?.messages?.length ? html`<p class="as-diff-note">${t("agents.nothing_to_read_in_this_conversation")}</p>`
        : html`<${Messages} talk=${talk} />`}
      ${s.compacting && html`<p class="as-compacting" role="status"><span class="as-dot working" />${t(s.compacting.trigger === "manual" ? "agents.compacting_manual" : "agents.compacting_auto")}</p>`}
    </section>`;
}

const shown = (x) => Boolean(x.name || x.conv || x.calls?.length);
const running = (s) => Object.values(s.subagents ?? {}).filter((x) => x.status === "working" && shown(x)).length;
const CALL_DOT = { running: "working", done: "done", error: "error" };
const CALL_TEXT = { running: "agents.running", done: "agents.done", error: "agents.failed" };

function Calls({ calls }) {
  if (!calls?.length) return null;
  return html`<ul class="as-calls">
    ${calls.map((c, i) => html`<li key=${i} class=${c.state}>
      <span class=${`as-dot ${CALL_DOT[c.state]}`} aria-label=${t(CALL_TEXT[c.state])} /><span>${c.text || t("agents.command_hidden")}</span>
    </li>`)}
  </ul>`;
}

function SubAgents({ subs, open, onOpen }) {
  const all = Object.entries(subs ?? {});
  const hidden = all.filter(([, x]) => !shown(x)).length;
  const list = all.filter(([, x]) => shown(x))
    .sort(([, a], [, b]) => (a.status === "working" ? 0 : 1) - (b.status === "working" ? 0 : 1) || b.since - a.since);
  if (!list.length) return hidden ? html`<p class="as-subs-head as-sub-info"><${Icon} name="bot" size=${16} /><span>${t("agents.n_background_tasks", { n: hidden })}</span></p>` : null;
  const busy = list.filter(([, x]) => x.status === "working").length;
  return html`
    <section class="as-subs" aria-label=${t("agents.subagents")}>
      <p class="as-subs-head">
        <${Icon} name="bot" size=${16} />
        <span>${busy ? t(busy > 1 ? "agents.n_subagents_working" : "agents.n_subagent_working", { n: busy }) : t("agents.subagents_done")}</span>
      </p>
      <ul class="as-subs-list" data-noswipe>
        ${list.map(([id, x]) => html`
          <li key=${id}>
            <button class=${`as-sub-card ${x.status}${open === id ? " on" : ""}`} disabled=${!x.conv} aria-pressed=${open === id}
              onClick=${() => onOpen(id)}>
              <span class="as-sub-top">
                <span class=${`as-dot ${x.status}`} /><span class="as-sub-name">${x.name || x.type}</span>
                ${x.conv && html`<span class="as-sub-go"><${Icon} name="chat" size=${14} /></span>`}
              </span>
              ${x.name && x.type !== "Agent" && html`<span class="as-sub-info">${x.type}</span>`}
              ${x.prompt && html`<span class="as-sub-prompt" title=${x.prompt}>${x.prompt}</span>`}
              <${Calls} calls=${(x.calls ?? []).slice(-3)} />
              ${!(x.status === "working" && x.calls?.length) && html`<span class=${`as-sub-info${x.status === "done" ? " as-sub-result" : ""}`}>
                ${x.status === "unknown" ? t("agents.status_unknown") : x.status === "working" ? t("agents.starting") : x.detail || t("agents.done")}</span>`}
            </button>
          </li>`)}
      </ul>
      ${hidden > 0 && html`<p class="as-sub-info">${t("agents.n_background_tasks", { n: hidden })}</p>`}
    </section>`;
}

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
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ agent: s.agent, id: s.id }),
  }).catch(() => {});
}

function SessionRow({ s, w }) {
  const [dx, setDx] = hooks.useState(0);
  const [leaving, setLeaving] = hooks.useState(0);
  const drag = hooks.useRef(null);
  const remove = (side) => {
    if (editing.value) return;
    setLeaving(side);
    setTimeout(() => dismiss(s), 200);
  };
  const down = (e) => { if (!editing.value) drag.current = { x: e.clientX, y: e.clientY, on: false, dx: 0 }; };
  const move = (e) => {
    const d = drag.current;
    if (!d) return;
    const x = e.clientX - d.x, y = e.clientY - d.y;
    if (!d.on) {
      if (Math.abs(y) > 12 && Math.abs(y) > Math.abs(x)) drag.current = null;
      if (Math.abs(x) < 10 || Math.abs(x) < Math.abs(y) * 1.5) return;
      d.on = true;
      try { e.currentTarget.setPointerCapture(e.pointerId); } catch {}
    }
    e.stopPropagation();
    d.dx = x;
    setDx(x);
  };
  const up = () => {
    const d = drag.current;
    drag.current = null;
    if (!d?.on) return;
    if (Math.abs(d.dx) > 90) remove(Math.sign(d.dx));
    setDx(0);
  };
  return html`
    <li class=${`${s.status}${leaving ? " leaving" : dx ? " dragging" : ""}`} data-noswipe
      style=${leaving ? { transform: `translateX(${leaving * 100}%)` } : dx ? { transform: `translateX(${dx}px)` } : undefined}
      onPointerDown=${down} onPointerMove=${move} onPointerUp=${up} onPointerCancel=${() => { drag.current = null; setDx(0); }}>
      <button class=${`ag-item ${s.status}`} disabled=${w.expand === false}
        onClick=${() => !editing.value && !dx && openSheet(SessionSheet, { agent: s.agent, id: s.id })}>
        <span class="ag-dot" />
        <span class="ag-main">
          <span class="ag-project">${s.title || s.project}${running(s) > 0 && html`<span class="ag-subs"><${Icon} name="bot" size=${14} />${running(s)}</span>`}${s.tokens && html`<span class="ag-ctx" title=${t("agents.context_used", { used: kilo(s.tokens.used), size: kilo(s.tokens.size), pct: s.tokens.pct })}>${t("agents.context_pct", { pct: s.tokens.pct })}</span>`}<${Doing} s=${s} /></span>
          <span class="ag-status">${s.machine ? `${machineName(s.machine)} · ` : ""}${s.title ? `${s.project} · ` : ""}${status(s)}${s.detail ? `, ${s.detail}` : ""}</span>
        </span>
      </button>
      <button class="ag-x" aria-label=${t("agents.remove_project_from_the_list", { project: s.title || s.project })} onClick=${() => remove(-1)}>
        <${Icon} name="x" size=${18} />
      </button>
      ${s.approvals?.map((id) => html`<${Approval} key=${id} id=${id} />`)}
    </li>`;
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
    for (const [key, label] of [["five_hour", t("agents.5_h")], ["seven_day", t("agents.7_d")]]) {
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
      onKeyDown=${(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }}>
      ${top ? html`<span class=${`au-top${top.pct >= 80 ? " high" : ""}`} aria-hidden="true">
        <b data-fit>${top.pct}<small> %</small>${soon && html`<i class="au-alert" />`}</b><span>${top.label}</span>
      </span>` : html`<${Empty} icon="battery" title=${t("agents.usage_not_known_yet")} hint=${t("agents.it_will_show_up_after_your")} />`}
      ${rows.map((r) => html`
        <div key=${r.label} class=${`au-row${r.pct >= 80 ? " high" : ""}`}>
          <span class="au-label">${r.label}</span>
          <span class="au-pct">${r.pct} %</span>
          <${Track} pct=${r.pct} pace=${r.pace} cls="au" />
          <span class=${`au-note${r.full ? " soon" : ""}`}>${r.full ? fullIn(r.full, now) : r.note}</span>
        </div>`)}
      ${soon ? html`
        <span class="au-resets soon" role="status"><${Icon} name="alert" size=${16} /><span class="long">${t("agents.a_reset_expires", { who: soon.who, when: within(soon.expires, now) })}</span><span class="short">${t("agents.expires_when", { when: within(soon.expires, now) })}</span></span>`
      : resets > 0 && html`
        <span class="au-resets"><${Icon} name="repeat" size=${16} /><span class="long">${t(resets > 1 ? "agents.n_resets_stored" : "agents.n_reset_stored", { n: resets })}</span><span class="short">${t(resets > 1 ? "agents.n_resets" : "agents.n_reset", { n: resets })}</span></span>`}
      ${w.cost && a.cost && html`<span class="au-cost">${t("agents.cost_n_days", { days: a.cost.days, cost: money(a.cost.total, a.cost.currency) })}</span>`}
    </div>`;
}

const WINDOW_NAMES = {
  five_hour: "agents.5_hours", seven_day: "agents.7_days", seven_day_opus: "agents.7_days_opus", seven_day_sonnet: "agents.7_days_sonnet",
  spend_limit: "agents.extra_usage", session: "agents.session_window", week: "agents.weekly", month: "agents.monthly", credits: "agents.credits",
};
function windowLabel(key, w) {
  if (w.label) return key.startsWith("seven_day_") ? t("agents.7_days_model", { model: w.label }) : w.label;
  if (WINDOW_NAMES[key]) return t(WINDOW_NAMES[key]);
  if (w.span) return w.span < 2 * 86400 ? t("agents.n_hours", { n: Math.round(w.span / 3600) }) : t("agents.n_days", { n: Math.round(w.span / 86400) });
  return key.replace(/_/g, " ");
}
const windowsOf = (usage) => Object.entries(usage ?? {})
  .filter(([, w]) => w && typeof w.pct === "number")
  .sort(([a], [b]) => (Object.keys(WINDOW_NAMES).indexOf(a) + 1 || 99) - (Object.keys(WINDOW_NAMES).indexOf(b) + 1 || 99));
const at = (resetsAt) => new Date(resetsAt * 1000).toLocaleString(locale(), resetsAt * 1000 - Date.now() > 20 * 3600e3
  ? { weekday: "short", hour: "2-digit", minute: "2-digit" } : { hour: "2-digit", minute: "2-digit" });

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
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ credit }),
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
      ${!resets ? html`<p class="us-quiet">${failed ? t("agents.codex_didnt_answer_your_resets_will") : t("agents.checking_your_resets")}</p>`
        : !resets.length ? html`<p class="us-quiet">${t("agents.no_stored_resets_right_now")}</p>`
        : resets.map((c) => html`
          <div key=${c.id} class=${`us-credit${confirming === c.id ? " on" : ""}${expiring([c], now).length ? " soon" : ""}`}>
            ${confirming === c.id ? html`
              <p class="us-confirm">${t("agents.use_this_reset_your_codex_5")}</p>
              <div class="us-actions">
                <button class="us-btn" disabled=${busy} onClick=${() => setConfirming(null)}>${t("agents.cancel")}</button>
                <button class="us-btn primary" disabled=${busy} onClick=${() => use(c.id)}>${busy ? t("agents.using_it") : t("agents.use")}</button>
              </div>` : html`
              <span class="us-credit-main">
                <span class="us-credit-title">${c.title || t("agents.full_reset")}</span>
                ${c.expires && (expiring([c], now).length
                  ? html`<span class="us-soon"><${Icon} name="alert" size=${14} />${t("agents.expires_when_on_date", { when: within(c.expires, now), date: day(c.expires) })}</span>`
                  : html`<span class="us-quiet">${t("agents.expires_date", { date: day(c.expires) })}</span>`)}
              </span>
              <button class="us-btn" disabled=${reading} onClick=${() => { setNote(""); setConfirming(c.id); }}>${t("agents.use")}</button>`}
          </div>`)}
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
        ${windowsOf(usage.windows ?? usage).map(([key, w]) => [key, w, fullAt(w)]).map(([key, w, full]) => html`
          <div key=${key} class=${`us-window${w.pct >= 80 || w.pace?.state === "over" ? " high" : ""}`}>
            <span class="us-label">${windowLabel(key, w)}</span>
            <span class="us-pct">${Math.round(w.pct)}<small> %</small></span>
            <${Track} pct=${w.pct} pace=${w.pace} cls="us" />
            ${w.resets_at > 0 && html`<span class="us-reset">${when(w.resets_at, now)}<span class="us-at">${t("agents.at_time", { time: at(w.resets_at) })}</span></span>`}
            ${w.pace && html`<span class=${`us-reset us-pace ${w.pace.state}`}>${t(PACE_TEXT[w.pace.state])}<span class="us-at">${t("agents.pct_of_the_window_gone", { pct: Math.round(w.pace.elapsed * 100) })}</span></span>`}
            ${full && html`<span class="us-reset us-full">${t("agents.at_this_pace")}<span class="us-at">${fullIn(full, now)}, ${t("agents.at_time", { time: at(full / 1000) })}</span></span>`}
          </div>`)}
      </div>
      ${credits && html`<p class="us-credits"><span>${t("agents.credits")}</span><b>${credits.unlimited ? t("agents.unlimited") : credits.balance}</b></p>`}
      ${extras.map(([label, value]) => html`<p key=${label} class="us-credits"><span>${label}</span><b>${value}</b></p>`)}
      ${usage.payg && html`<p class="us-quiet">${t("agents.pay_as_you_go_is_on")}</p>`}
      ${usage.source === "codexbar" && html`<p class="us-quiet">${t("agents.read_by_codexbar")}</p>`}
      ${agent === "claude" && usage.resets?.length > 0 && html`
        <div class="us-resets">
          <p class="us-resets-head"><${Icon} name="repeat" size=${18} /><span>${t("agents.stored_resets")}</span><b>${usage.resets.length}</b></p>
          ${usage.resets.map((c) => html`
            <div key=${c.id} class=${`us-credit${expiring([c], now).length ? " soon" : ""}`}>
              <span class="us-credit-main">
                <span class="us-credit-title">${c.title || t("agents.full_reset")}</span>
                ${c.expires && (expiring([c], now).length
                  ? html`<span class="us-soon"><${Icon} name="alert" size=${14} />${t("agents.expires_when_on_date", { when: within(c.expires, now), date: day(c.expires) })}</span>`
                  : html`<span class="us-quiet">${t("agents.expires_date", { date: day(c.expires) })}</span>`)}
              </span>
            </div>`)}
          <p class="us-quiet">${t("agents.use_it_on_claude_ai")}</p>
        </div>`}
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
      ${cost.providers.map((p) => html`
        <p key=${p.name} class="us-credits"><span>${p.name}</span><b>${money(p.cost, cost.currency)} · ${kilo(p.tokens)}</b></p>`)}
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
    fetch("/p/agents/codex-limits").then((r) => setFailed(!r.ok), () => setFailed(true)).finally(() => setReading(false));
    return () => clearInterval(id);
  }, []);
  const agents = ["claude", "codex", "gemini"].filter((agent) => windowsOf(a[agent]).length || a[agent]?.resets);
  const providers = Object.entries(a.providers ?? {});
  const refresh = async () => {
    setRefreshing(true);
    try { await run(w, "agents.refresh_usage"); }
    finally { setRefreshing(false); }
  };
  return html`
    <div class="sheet-body us">
      <h2 class="sheet-title">${t("agents.agent_usage")}</h2>
      <p class="sheet-sub">${t("agents.quotas_go_back_to_zero_on")}</p>
      ${access.value !== "view" && html`
        <button type="button" class="us-btn us-refresh" disabled=${refreshing} onClick=${refresh}>
          <${Icon} name="refresh" size=${16} />${t(refreshing ? "agents.checking_usage" : "agents.refresh_usage")}
        </button>`}
      ${agents.length || providers.length ? html`
        <div class="us-grid">
          ${agents.map((agent) => html`<${UsageCard} key=${agent} agent=${agent} usage=${a[agent]} now=${now} reading=${reading} failed=${failed} />`)}
          ${providers.map(([id, p]) => html`<${UsageCard} key=${id} agent=${id} usage=${p} now=${now} />`)}
          ${a.cost && html`<${Cost} cost=${a.cost} />`}
        </div>`
        : reading || refreshing ? html`<${Empty} icon="battery" title=${t("agents.checking_usage")} />`
        : html`<${Empty} icon="battery" title=${t("agents.usage_not_known_yet")} hint=${t("agents.it_will_show_up_after_your")} />`}
    </div>`;
}

registerWidget("agents.sessions", Sessions);
registerOpener("agents", ({ agent, id }) => openSheet(SessionSheet, { agent, id }));
registerWidget("agents.usage", Usage);
