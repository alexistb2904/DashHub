import { spawn } from "node:child_process";

const RELAY: string[] = {RELAY};

function send(hook_event_name: string, fields: Record<string, unknown>, done = () => {}): void {
  try {
    const child = spawn(RELAY[0], RELAY.slice(1), { stdio: ["pipe", "ignore", "ignore"], windowsHide: true });
    child.on("error", done);
    child.on("exit", done);
    child.stdin?.on("error", () => {});
    child.stdin?.end(JSON.stringify({ hook_event_name, ...fields }));
    child.unref();
  } catch { done(); }
}

export default function (pi: any): void {
  const who = (ctx: any) => {
    let session_id = "";
    try { session_id = String(ctx?.sessionManager?.getSessionId?.() ?? ""); } catch {}
    return { session_id, cwd: String(ctx?.cwd ?? "") };
  };
  pi.on("session_start", (_e: any, ctx: any) => send("SessionStart", who(ctx)));
  pi.on("session_shutdown", (_e: any, ctx: any) => send("SessionEnd", who(ctx)));
  pi.on("input", (e: any, ctx: any) => { if (e?.source !== "extension") send("UserPromptSubmit", who(ctx)); });
  pi.on("tool_call", (e: any, ctx: any) => new Promise<void>((resolve) => {
    // DashHub reads the file before the tool changes it.
    const writes = /write|edit|patch|bash|shell/i.test(String(e?.toolName ?? ""));
    const cap = setTimeout(resolve, writes ? 1000 : 0);
    send("PreToolUse", {
      ...who(ctx), tool_name: String(e?.toolName ?? ""), tool_input: e?.input ?? {}, tool_use_id: String(e?.toolCallId ?? ""),
    }, () => { clearTimeout(cap); resolve(); });
  }));
  pi.on("tool_result", (e: any, ctx: any) => send(e?.isError ? "PostToolUseFailure" : "PostToolUse", {
    ...who(ctx), tool_name: String(e?.toolName ?? ""), tool_input: e?.input ?? {}, tool_use_id: String(e?.toolCallId ?? ""),
  }));
  pi.on("agent_end", (_e: any, ctx: any) => send("Stop", who(ctx)));
}
