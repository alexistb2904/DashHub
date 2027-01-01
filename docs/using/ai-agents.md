---
title: AI coding agents
description: Follow Claude Code, Codex and other coding agents, and answer their requests from a screen.
order: 80
---

# AI coding agents

<img src="../media/agents.webp" alt="The work page with agent sessions and a pending permission request, next to the agent usage sheet with Claude and Codex quotas and two stored Codex resets" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI, Gemini CLI, Cursor, Muse, Antigravity, OpenCode, Amp, Hermes Agent, Grok, Qwen Code, WorkBuddy, ZCode, Kiro, Kimi Code, Mistral Vibe, Cline, Command Code, Factory Droid, Auggie and Pi through their hooks. Each session shows its real name and what it's doing right now, on this PC, in WSL or on another PC of your network.

To start, [connect your AI agents](ai-agents-connect.md).

- Answer permission requests from the Hub: allow, deny, or allow for the rest of the session, without switching windows on the PC.
- Answer Claude Code's multiple-choice questions, including the one the desktop app shows at the end of a turn, and review its plans from the Hub. You can approve a plan, refuse it, or send back what should change.
- Each session shows how much of its context window it has used. The usage tile shows Claude and Codex limits and when they reset, plus the [quotas of other agents](ai-agents-quotas.md) while **Read quotas from your agent accounts** is on. It warns you when a stored Codex or Claude reset expires within three days. You can spend a Codex reset from the usage sheet, after a confirmation. If you're on pace to hit a limit before it resets, the tile says how long is left.
- Remove a finished session with its cross, or let it clear itself twelve hours after its last activity.
- Each request shows how long it has left. Claude Code on this PC waits up to an hour for your answer. Once one screen answers, the others can't answer again. A request that times out, or whose agent went away, goes back to the agent's own dialog: it is never allowed by default.

<img src="../media/sessions.webp" alt="A session sheet showing a live diff of the file the agent just edited, and a sub-agent conversation with its tool calls" width="100%">

Tap a session to open it. If the agent is waiting for you, its request comes up first. The rest is split into views, and a view only shows when it has something in it:

- **Overview:** what the agent is doing now, its running workflows and sub-agents, the files it changed, the last message and the latest steps.
- **Conversation:** the whole exchange, updated while the agent works.
- **Agents:** workflows and sub-agents with their last tool calls. When the agent supports it, tap one to read what it was asked, what it ran and what it found.
- **Files:** every change with its live diff, by step or by file. DashHub checks with git whether each file is still modified or already committed.
- **Details:** model, tokens, cache use, cost and context.

For a Claude Code workflow, you see how many agents are done and how far each phase is. Tap a phase to see its agents. The session stays marked as working until the workflow ends, and the workflow then keeps its duration and token count. DashHub reads workflows from files on this PC, so they don't show for sessions on another one.

## Follow the progress of a task

The **Agent progress** widget shows what each agent is doing, with one Dashy per sub-agent. He types, reads, searches, runs the tests, or raises a question mark when he is stuck. When a session works alone, Dashy shows the main agent. When several sessions are open, tap the dots at the top to switch.

Choose the **Look** in the settings of the widget:

- **The team:** the Dashys side by side, each at work.
- **The race:** one lane per agent, to see at a glance who is furthest along.

Tap a Dashy to open his page: what he is doing, about how long is left, what blocks him, his steps, his mission and the files he changed. **Details** opens his full conversation. Each action takes one line there. Tap it to see the command and its result.

A gray, sleeping Dashy means that the agent has stopped, or that it finished more than 5 minutes ago. To see him in the list of sessions too, turn on **Show Dashy** in the settings of the **AI agent sessions** widget.

- **Steps:** the Claude desktop app and Codex keep a plan, and DashHub shows it. Claude Code in VS Code or in a terminal often keeps none. To follow its steps too, turn on **Follow the steps of each task** at the top of the settings of the AI Agents extension, then start a new session. This adds a short prompt (about 80 tokens) to each new session and to its agents. When it is off, DashHub follows the work from the files and commands it sees.
- **Time left** is an estimate. It uses the time the finished steps took, or how long agents of the same type usually need. It stays hidden until there is something to compare with.

The **Overview** of a session also shows the latest pictures, and the **suggestions** your agents leave for later. Tap a suggestion to read it in full, copy it on the PC (with the Clipboard extension on) or discard it. If Claude Code is waiting for your reply, you can also send it straight to Claude.

## Reply when Claude Code finishes

Turn on **Reply to Claude Code when it stops**, in the advanced settings of the AI Agents extension, to answer Claude Code from the Hub at the end of a turn. The card shows Claude's last message. Type a reply and tap **Send**, and Claude carries on with it. Tap **Done**, or wait 5 minutes, to let the turn end. If you type at the PC, the card closes.

## Actions blocked by auto mode

When auto mode blocks an action, Claude Code finishes its turn and then asks you about it on the PC. You can answer from the Hub instead. The card shows the action and why it was blocked.

- **Allow** sends Claude back to run that exact action again, once and from the same folder, without auto mode checking it. Claude may still prefer to hear it from you: it then says so, and you can confirm in a message. An unused Allow ends when Claude does something else, stops or gets your next message, and after 5 minutes at most.
- **Deny** tells Claude to leave it.
- **Answer in the agent** brings up Claude Code's own question on the PC. It also appears if you don't answer within 45 seconds, or 5 minutes when you're away.

This works for Claude Code on this PC, but not in plan mode, in WSL, on another PC or for an action of a sub-agent. DashHub adds a hook to Claude Code when you allow an action, and removes it once that action has run. To answer only on the PC, turn off **Allow what auto mode blocked** in the advanced settings of the extension.

## Cursor commands

Turn on **Answer Cursor's commands from the screen**, in the advanced settings of the extension, to allow or deny Cursor's shell and MCP commands from the Hub. When it's off, Cursor asks you itself, as before.

## When the Hub asks

These settings of the extension decide which requests reach your screens:

- **Hide "always allow" for risky actions** (on by default): file writes, shell commands and MCP tools can only be allowed once at a time from the Hub. Make lasting rules on the PC.
- **Send requests to the screen only when I'm away**: if you used the PC in the last minute, requests stay in the agent's own prompt.
- **Only when a screen is open** (on by default): if no Hub screen is connected, requests stay in the agent's own prompt.

## Pictures in a conversation

For Claude Code and Codex, the conversation shows the pictures the agent read, the ones you sent it, and the ones on this PC that its answers name. Tap one to see it in full, then tap it again for its real size. DashHub doesn't load pictures from the web. In WSL, only the pictures saved in the conversation show.

## Session details and pace

The **Details** view of a session shows the model, tokens in and out, cache use, the last turn's length and the last tool. Session rows show when an agent is reading, searching or running tests, and whether the last test run passed.

Each usage bar has a thin mark at the time already elapsed in the window. The card says whether you are calm, on pace, fast or over, and when you would run out at the current rate.

Open the usage tile and select **Refresh usage** to check configured accounts. DashHub waits at least a minute between manual checks and honors provider rate limits.
