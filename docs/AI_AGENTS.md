# AI agents

<img src="media/agents.webp" alt="The work page with agent sessions and a pending permission request, next to the agent usage sheet with Claude and Codex quotas and two stored Codex resets" width="100%">

DashHub follows Claude Code, Codex, GitHub Copilot CLI, Gemini CLI, Cursor, Muse, Antigravity, OpenCode, Amp, Hermes Agent, Grok, Qwen Code, WorkBuddy, ZCode, Kiro, Kimi Code, Mistral Vibe, Cline, Command Code, Factory Droid, Auggie and Pi through their hooks. Each session shows its real name and what it's doing right now, on this PC, in WSL or on another PC of your network.

- Answer permission requests from the Hub: allow, deny, or allow for the rest of the session, without switching windows on the PC.
- Answer Claude Code's multiple-choice questions and review its plans from the Hub. You can approve a plan, refuse it, or send back what should change.
- Each session shows how much of its context window it has used. The usage tile shows Claude and Codex limits and when they reset, plus Gemini quotas when you turn on account reading. It warns you when a stored Codex reset expires within three days, and you can spend one from the usage sheet after a confirmation. If you're on pace to hit a limit before it resets, the tile says how long is left.
- Swipe a finished session away, or let it clear itself twelve hours after its last activity.
- Each request shows how long it has left. Once one screen answers, the others can't answer again. A request that times out, or whose agent went away, goes back to the agent's own dialog: it is never allowed by default.

<img src="media/sessions.webp" alt="A session sheet showing a live diff of the file the agent just edited, and a sub-agent conversation with its tool calls" width="100%">

Tap a session to open it. If the agent is waiting for you, its request comes up first. The rest is split into views, and a view only shows when it has something in it:

- **Overview:** what the agent is doing now, its running workflows and sub-agents, the files it changed, the last message and the latest steps.
- **Conversation:** the whole exchange, updated while the agent works.
- **Agents:** workflows and sub-agents with their last tool calls. When the agent supports it, tap one to read what it was asked, what it ran and what it found.
- **Files:** every change with its live diff, by step or by file. DashHub checks with git whether each file is still modified or already committed.
- **Details:** model, tokens, cache use, cost and context.

For a Claude Code workflow, you see how many agents are done and how far each phase is. Tap a phase to see its agents. The session stays marked as working until the workflow ends, and the workflow then keeps its duration and token count. DashHub reads workflows from files on this PC, so they don't show for sessions on another one.

## Connect your agents

1. Open the **AI agents** step of the first run, or later **Editor → Extensions → AI agents**.
2. On each agent's card, click **Install hooks**. Hooks are small entries in the agent's settings that tell DashHub what the agent is doing. The card shows whether they're installed, and lets you update or remove them later. DashHub keeps a copy of the agent's settings before it changes them, and **Remove DashHub hooks** puts them back as they were.
3. Finish on the agent's side:
   - **Claude Code:** open a new session.
   - **Codex:** approve DashHub once, with `/hooks` in the terminal version or **Settings → Hooks** in the desktop app. Codex asks before it lets another app follow it.
   - **Hermes Agent:** run `hermes plugins enable dashhub` once in a terminal.
   - **Cline:** turn on hooks in **Settings → Features**, then switch on each DashHub hook in the **Hooks** tab.
   - **Pi:** run `/reload`, or start Pi again.
   - **The others:** restart the agent.

| Agent | Answer its requests from the screen |
| --- | --- |
| Claude Code, Codex, GitHub Copilot CLI, Muse Code, OpenCode, Qwen Code, WorkBuddy, ZCode, Kiro | yes |
| Cursor | yes, with **Cursor approvals** on |
| Antigravity | its terminal commands, with **Antigravity approvals** on |
| Gemini CLI, Amp, Hermes Agent, Grok, Kimi Code, Mistral Vibe, Cline, Command Code, Factory Droid, Auggie, Pi | no, you see what they do |

Claude Code, OpenCode, Qwen Code, WorkBuddy, ZCode and Kiro also send their multiple-choice questions to the Hub. When Codex or Mistral Vibe asks you something, the session shows the question and its choices, and you answer in the agent. For OpenCode, **Allow for this session** stops it asking again for the same action until the session ends.

The banner, the **Notifications** widget and the **AI agent sessions** widget can all allow or deny a pending request. **Details and options** shows the full action and, for Claude, any suggested permission rules with their scope. **Answer in the agent** hands the request back to the agent's own dialog, as if it had timed out.

For Codex, DashHub reads what each task is doing and how much you've used from the files Codex keeps on the PC, and asks the Codex app for your stored resets. For Claude, turn on **Show Claude usage limits** on the Claude card: Claude Code then passes your limits to DashHub through its status line (the line under the prompt). It works when your plan shows those limits. If you already have your own status line, it looks the same as before, and removing the hooks puts it back as it was.

The **Read quotas from your agent accounts** option in the AI Agents settings is off by default. It reads Claude, Codex and Gemini quotas with the sign-in each agent saved on the PC, even when no session is open. These services don't officially allow this, so it may stop working one day. DashHub never signs in for you: when a sign-in expires, the quota waits until you use the agent again.

## WSL

On Windows, Claude Code and Codex running in WSL show up too. Open **Editor → Extensions → AI agents → Agents in WSL** while the distribution is running, and install the hooks there. They start DashHub on Windows to send each event, so they work whatever the WSL network mode. Sessions from WSL carry the name of their distribution.

## Claude Code on another PC

Open **Claude Code on another PC**, name the PC and select **Add the PC**. Paste the settings it shows into `~/.claude/settings.json` on that PC, next to the hooks you already have, then start a new session there. Its sessions appear with the PC's name, and you can answer its permission requests and questions from the Hub.

The settings use Claude Code's HTTP hooks with a key of their own. The key is shown once, works only from your local network or Tailscale, and travels unencrypted on it. Remove the PC to turn its key off. DashHub never reads files on the other PC, so its sessions show no conversation or git state.

## Several accounts

Folders named `.claude-<name>` or `.codex-<name>` in your home folder count as more accounts: Claude Code started with `CLAUDE_CONFIG_DIR` pointing at one of them gets the same hooks, its sessions show the account's name, and the usage sheet has a card for each account. Add other folders in **Other account folders**.

## Reply when Claude Code finishes

Turn on **Reply when Claude finishes** to answer Claude Code from the Hub at the end of a turn. The card shows Claude's last message. Type a reply and tap **Send**, and Claude carries on with it. Tap **Done** to let the turn end. If you type at the PC, the card closes.

## Actions blocked by auto mode

When auto mode blocks an action, Claude Code finishes its turn and then asks you about it on the PC. You can answer from the Hub instead. The card shows the action and why it was blocked.

- **Allow** sends Claude back to run that exact action again, once and from the same folder, without auto mode checking it. Claude may still prefer to hear it from you: it then says so, and you can confirm in a message. An unused Allow ends when Claude does something else, stops or gets your next message, and after 5 minutes at most.
- **Deny** tells Claude to leave it.
- **Answer in the agent** brings up Claude Code's own question on the PC. It also appears if you don't answer within 45 seconds, or 5 minutes when you're away.

This works for Claude Code on this PC, but not in plan mode, in WSL, on another PC or for an action of a sub-agent. DashHub adds a hook to Claude Code when you allow an action, and removes it once that action has run. To answer only on the PC, turn off **Allow what auto mode blocked** in the advanced settings of the extension.

## Cursor commands

Turn on **Cursor approvals** to allow or deny Cursor's shell and MCP commands from the Hub. When it's off, Cursor asks you itself, as before.

## When the Hub asks

- **Hide "always allow" for risky actions** (on by default): file writes, shell commands and MCP tools can only be allowed once at a time from the Hub. Make lasting rules on the PC.
- **Only when I'm away**: if you used the PC in the last minute, requests stay in the agent's own prompt.
- **Only with a screen on** (on by default): if no Hub screen is connected, requests stay in the agent's own prompt.

On a Mac, Claude Code usually keeps its sign-in in the keychain. Turn on **Read Claude's sign-in from the Mac keychain** to read quotas from there too. macOS may ask once.

## Pictures in a conversation

For Claude Code and Codex, the conversation shows the pictures the agent read, the ones you sent it, and the ones on this PC that its answers name. Tap one to see it in full, then tap it again for its real size. DashHub doesn't load pictures from the web. In WSL, only the pictures saved in the conversation show.

## Session details and pace

The **Details** view of a session shows the model, tokens in and out, cache use, the last turn's length and the last tool. Session rows show when an agent is reading, searching or running tests, and whether the last test run passed.

Each usage bar has a thin mark at the time already elapsed in the window. The card says whether you are calm, on pace, fast or over, and when you would run out at the current rate.

Open the usage tile and select **Refresh usage** to check configured accounts. DashHub waits at least a minute between manual checks and honors provider rate limits.

## More quotas

With **Read quotas from your agent accounts** on, the Hub also reads:

- Grok, from the sign-in in `~/.grok/auth.json` (or `$GROK_HOME`)
- Mistral Vibe, with `MISTRAL_API_KEY` or `~/.vibe/.env`
- Z.ai, with `ZAI_API_KEY`
- Ollama, with `OLLAMA_API_KEY`
- GitHub Copilot premium requests, with the sign-in of the Copilot editor plugins or the GitHub CLI
- Kimi Code, with `KIMI_CODE_API_KEY` or the sign-in in `~/.kimi-code/credentials`
- MiniMax, with a plan key in `MINIMAX_CODING_API_KEY` or `MINIMAX_API_KEY`
- OpenCode Go, with `OPENCODE_GO_API_KEY` or the key OpenCode saved
- Cline, with `CLINE_API_KEY` or the sign-in in `~/.cline/data/settings/providers.json`
- Kiro credits, with the sign-in of the Kiro IDE or of kiro-cli
- Antigravity, by running its own `agy usage --json` every 15 minutes

Each is read every 3 minutes, and less often after errors. Keys stay on the PC. If CodexBar is installed, the Hub uses its readings for any provider it can't read itself. Turn on **Cost** in the Usage widget to see the last 30 days of spend.
