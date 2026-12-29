---
title: Connect your AI agents
description: Install the hooks of each coding agent, also in WSL, on another PC or with several accounts.
order: 90
---

# Connect your AI agents

1. Open **Editor → Extensions → AI Agents**. During the first run, it is in the **Settings** step.
2. On each agent's card, click **Install hooks**. **Install all** does it for every agent found on this PC, and the ones it did not find are under **Other agents**. Hooks are small entries in the agent's settings that tell DashHub what the agent is doing. The card shows whether they're installed, and lets you update or remove them later. DashHub keeps a copy of the agent's settings before it changes them. **Remove DashHub hooks** takes out only what DashHub added.
3. Finish on the agent's side:
    - **Claude Code:** open a new session.
    - **Codex:** approve DashHub once, and again after an update that adds a hook, with `/hooks` in the terminal version or **Settings → Hooks** in the desktop app. Codex asks before it lets another app follow it.
    - **Hermes Agent:** run `hermes plugins enable dashhub` once in a terminal, then restart Hermes.
    - **Cline:** turn on hooks in **Settings → Features**, then switch on each DashHub hook in the **Hooks** tab.
    - **Pi:** run `/reload`, or start Pi again.
    - **The others:** restart the agent.

| Agent | Allow or deny from the screen | Answer its questions from the screen |
| --- | --- | --- |
| Claude Code, OpenCode, Qwen Code, WorkBuddy, ZCode, Kiro | yes | yes |
| Codex, GitHub Copilot CLI, Muse Code | yes | yes, held |
| Cursor | with **Answer Cursor's commands from the screen** on | yes, held |
| Antigravity | its terminal commands, with **Answer Antigravity's commands from the screen** on | yes, held |
| Grok, Hermes Agent, Kimi Code, Mistral Vibe, Command Code, Factory Droid, Auggie, Pi | no | yes, held |
| Gemini CLI, Cline, Amp | no | no, you answer in the agent |

**Held** means the agent waits for the screen before it asks on the PC: up to 45 seconds, or 10 minutes when you're away. Tap **Answer in the agent** to get the question on the PC at once. Forms from MCP servers in Claude Code work the same way. Hermes waits 25 seconds at most, unless you raise `plugins.hook_callback_timeout` in its settings. For Pi, this covers questions from the usual question extensions. If you'd rather always answer on the PC, turn off **Answer every agent's questions here** in the advanced settings of the extension.

These agents have no setting to receive an answer from outside. DashHub stops their question and gives your answer to the model instead, so the agent may show the question as blocked. For OpenCode, **Allow for this session** stops it asking again for the same action until the session ends.

The banner, the **Notifications** widget and the **AI agent sessions** widget can all allow or deny a pending request. **Details and options** shows the full action and, for Claude, any suggested permission rules with their scope. **Answer in the agent** hands the request back to the agent's own dialog, as if it had timed out.

To see how much of your plans is left, see [AI agent quotas](ai-agents-quotas.md).

## WSL

On Windows, Claude Code and Codex running in WSL show up too. Open **Editor → Extensions → AI Agents → Agents in WSL** while the distribution is running, and install the hooks there. They start DashHub on Windows to send each event, so they work whatever the WSL network mode. Sessions from WSL carry the name of their distribution.

## Claude Code on another PC

In **Editor → Extensions → AI Agents**, open **Claude Code on another PC**, name the PC and select **Add the PC**. Paste the settings it shows into `~/.claude/settings.json` on that PC, next to the hooks you already have, then start a new session there. Its sessions appear with the PC's name, and you can answer its permission requests and questions from the Hub.

The settings use Claude Code's HTTP hooks with a key of their own. The key is shown once, works only from your local network or Tailscale, and travels unencrypted on it. Remove the PC to turn its key off. DashHub never reads files on the other PC, so its sessions show no conversation or git state.

## Several accounts

Folders named `.claude-<name>` or `.codex-<name>` in your home folder count as more accounts: Claude Code started with `CLAUDE_CONFIG_DIR` pointing at one of them gets the same hooks, its sessions show the account's name, and the usage sheet has a card for each account. Add other folders in **Other account folders**.
