# AI agents

<img src="media/agents.webp" alt="The work page with agent sessions and a pending permission request, next to the agent usage sheet with Claude and Codex quotas and two stored Codex resets" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI, Gemini CLI, Cursor, Muse, Antigravity, OpenCode, Amp and Hermes Agent through their hooks. Each session shows its real name and what it's doing right now.

- Answer permission requests from the Hub: allow, deny, or allow for the rest of the session, without switching windows on the PC.
- Answer Claude Code's multiple-choice questions and review its plans from the Hub. You can approve a plan, refuse it, or send back what should change.
- Each session shows how much of its context window it has used. The usage tile shows Claude and Codex limits and when they reset, plus Gemini quotas when you turn on account reading. It warns you when a stored Codex reset expires within three days, and you can spend one from the usage sheet after a confirmation. If you're on pace to hit a limit before it resets, the tile says how long is left.
- Swipe a finished session away, or let it clear itself twelve hours after its last activity.
- Each request shows how long it has left. Once one screen answers, the others can't answer again. A request that times out, or whose agent went away, goes back to the agent's own dialog: it is never allowed by default.

<img src="media/sessions.webp" alt="A session sheet showing a live diff of the file the agent just edited, and a sub-agent conversation with its tool calls" width="100%">

Tap a session to open its log. Every file the agent touches shows up with a live diff, and the **By file** tab adds up the changes per file and checks with git whether each one is still modified or already committed. Sub-agents get their own cards with their last tool calls. When the agent supports it, you can open a sub-agent's conversation and read what it was asked, what it ran and what it found.

## Connect your agents

1. Open the **AI agents** step of the first run, or later **Editor → Extensions → AI agents**.
2. On each agent's card, click **Install hooks**. Hooks are small entries in the agent's settings that tell DashHub what the agent is doing. The card shows whether they're installed, and lets you update or remove them later. DashHub keeps a copy of the agent's settings before it changes them, and **Remove DashHub hooks** puts them back as they were.
3. Finish on the agent's side:
   - **Claude Code:** open a new session.
   - **Codex:** approve DashHub once, with `/hooks` in the terminal version or **Settings → Hooks** in the desktop app. Codex asks before it lets another app follow it.
   - **Hermes Agent:** run `hermes plugins enable dashhub` once in a terminal.
   - **The others:** restart the agent.

| Agent | Answer its requests from the screen |
| --- | --- |
| Claude Code, Codex, GitHub Copilot CLI, Muse Code, OpenCode | yes |
| Cursor | yes, with **Cursor approvals** on |
| Gemini CLI, Antigravity, Amp, Hermes Agent | no, you see what they do |

The banner, the **Notifications** widget and the **AI agent sessions** widget can all allow or deny a pending request. **Details and options** shows the full action and, for Claude, any suggested permission rules with their scope. **Answer in the agent** hands the request back to the agent's own dialog, as if it had timed out.

For Codex, DashHub reads what each task is doing and how much you've used from the files Codex keeps on the PC, and asks the Codex app for your stored resets. For Claude, turn on **Show Claude usage limits** on the Claude card: Claude Code then passes your limits to DashHub through its status line (the line under the prompt). It works when your plan shows those limits. If you already have your own status line, it looks the same as before, and removing the hooks puts it back as it was.

The **Read quotas from your agent accounts** option in the AI Agents settings is off by default. It reads Claude, Codex and Gemini quotas with the sign-in each agent saved on the PC, even when no session is open. These services don't officially allow this, so it may stop working one day. DashHub never signs in for you: when a sign-in expires, the quota waits until you use the agent again.

## Reply when Claude Code finishes

Turn on **Reply when Claude finishes** to answer Claude Code from the Hub at the end of a turn. The card shows Claude's last message. Type a reply and tap **Send**, and Claude carries on with it. Tap **Done** to let the turn end. If you type at the PC, the card closes.

## Cursor commands

Turn on **Cursor approvals** to allow or deny Cursor's shell and MCP commands from the Hub. When it's off, Cursor asks you itself, as before.

## When the Hub asks

- **Confirm risky actions** (on by default): allowing a file write, a shell command or an MCP tool takes a second tap. Risky requests can't be made into lasting rules from the Hub.
- **Only when I'm away**: if you used the PC in the last minute, requests stay in the agent's own prompt.
- **Only with a screen on** (on by default): if no Hub screen is connected, requests stay in the agent's own prompt.

## Session details and pace

The session sheet shows the model, tokens in and out, cache use, the last turn's length and the last tool. Session rows show when an agent is reading, searching or running tests, and whether the last test run passed.

Each usage bar has a thin mark at the time already elapsed in the window. The card says whether you are calm, on pace, fast or over, and when you would run out at the current rate.

Open the usage tile and select **Refresh usage** to check configured accounts. DashHub waits at least a minute between manual checks and honors provider rate limits.

## More quotas

With **Read quotas from your agent accounts** on, the Hub also reads:

- Grok, from the sign-in in `~/.grok/auth.json` (or `$GROK_HOME`)
- Mistral Vibe, with `MISTRAL_API_KEY` or `~/.vibe/.env`
- Z.ai, with `ZAI_API_KEY`
- Ollama, with `OLLAMA_API_KEY`

Each is read every 3 minutes, and less often after errors. Keys stay on the PC. If CodexBar is installed, the Hub uses its readings for any provider it can't read itself. Turn on **Cost** in the Usage widget to see the last 30 days of spend.
