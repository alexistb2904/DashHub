import { spawn } from "node:child_process";

const RELAY = {RELAY};
const EVENTS = {
  "session.created": "SessionStart",
  "session.idle": "Stop",
  "session.error": "StopFailure",
  "session.deleted": "SessionEnd",
  "session.execution.started": "UserPromptSubmit",
  "session.execution.succeeded": "Stop",
  "session.execution.failed": "StopFailure",
  "session.compacted": "PostCompact",
  "permission.replied": "PermissionReplied",
  "question.replied": "PermissionReplied",
  "question.rejected": "PermissionReplied",
};
const EVENTS_2 = {
  "session.created": "SessionStart",
  "session.execution.started": "UserPromptSubmit",
  "session.execution.succeeded": "Stop",
  "session.execution.failed": "StopFailure",
  "session.execution.interrupted": "Interrupt",
  "session.deleted": "SessionEnd",
  "session.compaction.started": "PreCompact",
  "session.compaction.ended": "PostCompact",
  "session.compaction.failed": "PostCompact",
  "permission.replied": "PermissionReplied",
  "form.replied": "PermissionReplied",
  "form.cancelled": "PermissionReplied",
};
const PERMISSION_WAIT = 55000;
const QUESTION_WAIT = 600000;

function run(payload, wait) {
  return new Promise((resolve) => {
    let out = "";
    const finish = () => resolve(out);
    try {
      const child = spawn(RELAY[0], RELAY.slice(1), { stdio: ["pipe", wait ? "pipe" : "ignore", "ignore"], windowsHide: true });
      child.on("error", finish);
      child.stdin.on("error", () => {});
      child.stdout?.on("data", (chunk) => { out += chunk; });
      child.on("exit", finish);
      child.stdin.end(JSON.stringify(payload));
      if (!wait) { child.unref(); finish(); }
    } catch { finish(); }
  });
}

function ask(payload, ms) {
  return Promise.race([run(payload, true), new Promise((resolve) => setTimeout(() => resolve(""), ms))]);
}

function answer(out) {
  try { return JSON.parse(out)?.hookSpecificOutput?.decision ?? null; } catch { return null; }
}

function decision(out) {
  const behavior = answer(out)?.behavior;
  return behavior === "allow" || behavior === "deny" ? behavior : "ask";
}

const WRITES = /write|edit|patch|bash|shell/i;
const calls = new Map();
const parents = new Map();
const asked = new Set();

// Subagent sessions report under their parent session, as Claude Code subagents do.
const who = (sessionID) => parents.has(sessionID)
  ? { session_id: parents.get(sessionID), agent_id: sessionID, agent_type: "subagent" }
  : { session_id: sessionID || "" };

function started(id, parentID, title, cwd) {
  parents.set(id, parentID);
  run({ hook_event_name: "SubagentStart", session_id: parentID, agent_id: id, agent_type: "subagent", agent_name: String(title || ""), cwd });
}

function before(payload) {
  // DashHub reads the file before the tool changes it.
  if (WRITES.test(payload.tool_name)) return ask(payload, 1000);
  run(payload);
}

async function permission(id, sessionID, cwd, tool_name, tool_input, reply) {
  asked.add(id);
  const out = await ask({ hook_event_name: "PermissionRequest", ...who(sessionID), cwd, request_id: id, tool_name, tool_input }, PERMISSION_WAIT);
  const said = decision(out);
  if (said !== "ask") await reply(said === "allow" ? (answer(out)?.remember === "session" ? "always" : "once") : "reject");
}

async function question(id, sessionID, cwd, questions, reply, reject) {
  asked.add(id);
  const said = answer(await ask({ hook_event_name: "PermissionRequest", ...who(sessionID), cwd, request_id: id,
    tool_name: "AskUserQuestion", tool_input: { questions } }, QUESTION_WAIT));
  if (said?.behavior === "allow" && Array.isArray(said.lists)) await reply(said.lists);
  else if (said?.behavior === "deny") await reject();
}

const choices = (options) => (options ?? []).map((o) => ({ label: String(o.label ?? ""), description: String(o.description ?? "") }));

// OpenCode 1
export const DashHubPlugin = async ({ directory = "", serverUrl } = {}) => {
  const base = serverUrl ? String(serverUrl).replace(/\/$/, "") : "";
  const post = (path, body) =>
    fetch(base + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).catch(() => {});
  const tool = (input, extra = {}) => ({ ...who(input?.sessionID), cwd: directory, tool_name: String(input?.tool || ""), ...extra });

  async function allowed(p) {
    // Older versions also call the permission.ask hook for the same request: give it the first turn.
    await new Promise((resolve) => setTimeout(resolve, 500));
    if (!p?.id || asked.has(p.id) || !base) return;
    await permission(p.id, p.sessionID, directory, String(p.permission || p.type || ""), { ...(p.metadata ?? {}), patterns: p.patterns },
      (reply) => post(`/permission/${p.id}/reply`, { reply }));
  }

  async function wondered(q) {
    if (!q?.id || asked.has(q.id) || !base) return;
    const questions = (q.questions ?? []).map((x) => ({
      question: String(x.question ?? ""), header: String(x.header ?? ""), multiSelect: Boolean(x.multiple), options: choices(x.options),
    }));
    await question(q.id, q.sessionID, directory, questions, (answers) => post(`/question/${q.id}/reply`, { answers }),
      () => post(`/question/${q.id}/reject`, {}));
  }

  async function diff(sessionID) {
    if (!base || !sessionID) return;
    try {
      const r = await fetch(`${base}/session/${sessionID}/diff`);
      const list = r.ok ? await r.json() : [];
      const files = (Array.isArray(list) ? list : []).map((d) => ({
        file: String(d.file ?? d.path ?? ""), additions: d.additions, deletions: d.deletions,
        unifiedDiff: d.unifiedDiff ?? d.diff ?? d.patch ?? "",
      })).filter((d) => d.file);
      if (files.length) run({ hook_event_name: "SessionDiff", ...who(sessionID), cwd: directory, files });
    } catch {}
  }

  return {
    event: async ({ event }) => {
      const props = event?.properties || {};
      const info = props.info || {};
      const type = event?.type;
      if (type === "session.created" && info.parentID) {
        started(info.id, info.parentID, info.title, directory);
        return;
      }
      const sid = props.sessionID || info.sessionID || info.id || "";
      if (parents.has(sid) && (type === "session.idle" || type === "session.error")) {
        run({ hook_event_name: "SubagentStop", session_id: parents.get(sid), agent_id: sid, cwd: directory });
        return;
      }
      if (type === "permission.asked" || type === "permission.updated") { void allowed(props.id ? props : info); return; }
      if (type === "question.asked") { void wondered(props.id ? props : info); return; }
      if (type === "session.updated" && info.title && !parents.has(info.id)) {
        run({ hook_event_name: "SessionUpdate", session_id: info.id, cwd: directory, title: String(info.title) });
        return;
      }
      if (type === "message.updated" && info.role === "assistant" && info.tokens && !parents.has(info.sessionID)) {
        run({ hook_event_name: "SessionUpdate", session_id: info.sessionID, cwd: directory, tokens: info.tokens, cost: info.cost,
              model: String(info.modelID || "") });
        return;
      }
      const name = EVENTS[type];
      const request_id = props.requestID ?? props.permissionID;
      // Answered in OpenCode before DashHub was asked: no card is needed any more.
      if (name === "PermissionReplied" && request_id) asked.add(request_id);
      if (name) run({ hook_event_name: name, ...who(sid), cwd: directory, request_id });
      if (type === "session.idle") void diff(sid);
    },
    "tool.execute.before": async (input, output) => {
      if (input?.callID) calls.set(input.callID, output?.args ?? {});
      await before({ hook_event_name: "PreToolUse", ...tool(input, { tool_input: output?.args ?? {}, tool_use_id: input?.callID }) });
    },
    "tool.execute.after": async (input, output) => {
      const args = calls.get(input?.callID) ?? {};
      calls.delete(input?.callID);
      const { files, filediff, diff, exists } = output?.metadata ?? {};
      run({ hook_event_name: "PostToolUse", ...tool(input, { tool_input: args, tool_use_id: input?.callID,
        tool_response: { metadata: { files, filediff, diff, exists } } }) });
    },
    "experimental.session.compacting": async (input) => {
      run({ hook_event_name: "PreCompact", ...who(input?.sessionID), cwd: directory, trigger: "auto" });
    },
    "permission.ask": async (permission, output) => {
      if (permission?.id) asked.add(permission.id);
      const out = await ask({ hook_event_name: "PermissionRequest", ...who(permission?.sessionID), cwd: directory, request_id: permission?.id,
        tool_name: String(permission?.type || permission?.permission || ""), tool_input: permission?.metadata ?? {} }, PERMISSION_WAIT);
      output.status = decision(out);
    },
  };
};

// The questions of a form, or nothing when a field needs more than a choice or a text: OpenCode then asks alone.
function asks(fields) {
  const simple = (f) => !f.when && !f.hidden && !f.pattern && !f.format && f.minLength == null && f.maxLength == null && f.minItems == null
    && f.maxItems == null && (f.options?.length ? f.custom === true : f.type === "string");
  if (!fields?.length || !fields.every((f) => (f.type === "string" || f.type === "multiselect") && simple(f))) return null;
  return fields.map((f) => ({ question: String(f.description || f.title || f.key), header: String(f.title ?? ""),
    multiSelect: f.type === "multiselect", options: choices(f.options) }));
}

// OpenCode 2
function setup(ctx) {
  const directory = ctx.location?.directory ?? "";
  const mine = new Set();
  const models = new Map();
  const say = (name, sessionID, extra = {}) => run({ hook_event_name: name, ...who(sessionID), cwd: directory, ...extra });

  async function form({ id, sessionID, title, fields }) {
    if (asked.has(id)) return;
    const questions = asks(fields);
    if (!questions) {
      say("Notification", sessionID, { notification_type: "question_asked", message: String(title ?? "") });
      return;
    }
    const value = (f, picked) => picked.map((label) => f.options?.find((o) => o.label === label)?.value ?? label);
    await question(id, sessionID, directory, questions, (lists) => ctx.session.form.reply({ sessionID, formID: id,
      answer: Object.fromEntries(lists.map((picked, i) => [fields[i].key, fields[i].type === "multiselect" ? value(fields[i], picked) : value(fields[i], picked)[0]])) }),
    () => ctx.session.form.cancel({ sessionID, formID: id }));
  }

  function heard({ type, data = {}, location }) {
    const sid = data.sessionID ?? data.form?.sessionID;
    // Every folder has its own copy of this plugin and may hear of the sessions of the others.
    if (!sid || (location ? location.directory !== directory : !mine.has(sid))) return;
    mine.add(sid);
    if (type === "session.created" && data.parentID) return started(sid, data.parentID, data.title, directory);
    if (type === "permission.asked") {
      const args = calls.get(data.source?.id) ?? {};
      return permission(data.id, sid, directory, String(data.action ?? ""), { ...args, ...(data.metadata ?? {}), patterns: data.resources },
        (decision) => ctx.permission.reply({ sessionID: sid, requestID: data.id, decision }));
    }
    if (type === "form.created") return form(data.form);
    if (type === "session.step.started") return void models.set(sid, String(data.model?.id ?? ""));
    const request_id = type === "permission.replied" ? data.requestID : type.startsWith("form.") ? data.id : undefined;
    if (request_id) asked.add(request_id);
    if (parents.has(sid) && !request_id) {
      if (/^session\.execution\.(succeeded|failed|interrupted)$/.test(type)) {
        run({ hook_event_name: "SubagentStop", session_id: parents.get(sid), agent_id: sid, cwd: directory });
      }
      return;
    }
    if (type === "session.renamed") say("SessionUpdate", sid, { title: String(data.title ?? "") });
    else if (type === "session.step.ended") say("SessionUpdate", sid, { tokens: data.tokens, model: models.get(sid) });
    else if (type === "session.usage.updated") say("SessionUpdate", sid, { cost: data.cost });
    else if (EVENTS_2[type]) say(EVENTS_2[type], sid, { request_id, trigger: data.reason });
  }

  const events = ctx.event.subscribe()[Symbol.asyncIterator]();
  void (async () => {
    for (let next = await events.next(); !next.done; next = await events.next()) {
      void (async () => heard(next.value))().catch(() => {});
    }
  })().catch(() => {});
  const used = (e, name, extra) => ({ hook_event_name: name, ...who(e.sessionID), cwd: directory, tool_name: String(e.tool ?? ""),
    tool_input: e.input ?? {}, tool_use_id: e.id, ...extra });
  return Promise.all([
    ctx.tool.hook("execute.before", async (e) => {
      calls.set(e.id, e.input ?? {});
      await before(used(e, "PreToolUse"));
    }),
    ctx.tool.hook("execute.after", (e) => {
      calls.delete(e.id);
      run(used(e, e.status === "error" ? "PostToolUseFailure" : "PostToolUse", { tool_response: { metadata: { files: e.result?.metadata?.files } } }));
    }),
  ]).then(() => () => { void events.return?.(); });
}

// OpenCode 2 only takes an object here, and OpenCode 1.2 calls every export as a function.
export default process.env.OPENCODE_PID === String(process.pid) ? DashHubPlugin : { id: "dashhub", server: DashHubPlugin, setup };
