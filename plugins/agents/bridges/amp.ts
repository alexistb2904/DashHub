import { spawn } from "node:child_process";

const RELAY: string[] = {RELAY};

function send(hook_event_name: string, fields: Record<string, unknown>): void {
  try {
    const child = spawn(RELAY[0], RELAY.slice(1), { stdio: ["pipe", "ignore", "ignore"], windowsHide: true });
    child.on("error", () => {});
    child.stdin?.on("error", () => {});
    child.stdin?.end(JSON.stringify({ hook_event_name, ...fields }));
    child.unref();
  } catch {}
}

export default function (amp: any): void {
  const session = (e: any) => ({ session_id: e?.thread?.id ?? "" });
  amp.on("session.start", (e: any) => send("SessionStart", session(e)));
  amp.on("agent.start", (e: any) => send("UserPromptSubmit", session(e)));
  amp.on("tool.result", (e: any) => send(["error", "cancelled"].includes(e?.status) ? "PostToolUseFailure" : "PostToolUse", { ...session(e), tool_name: String(e?.tool ?? ""), tool_input: e?.input ?? {}, tool_use_id: String(e?.toolUseID ?? "") }));
  amp.on("agent.end", (e: any) => send("Stop", { ...session(e), status: e?.status ?? "" }));
}
