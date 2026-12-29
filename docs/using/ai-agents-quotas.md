---
title: AI agent quotas
description: See how much of your AI plans is left, which accounts DashHub reads, and where it finds the sign-in.
order: 100
---

# AI agent quotas

The usage tile shows how much of each plan you have used and when it resets. It warns you when you are on pace to hit a limit.

Two sources fill it: the agents themselves, for Claude and Codex, and **Read quotas from your agent accounts** in the advanced settings of the AI Agents extension. That option is on by default. It reads quotas with the sign-in each agent saved on the PC, even when no session is open. These services don't officially allow this, so it may stop working one day. Turn it off if you don't want it.

## Claude and Codex

- **Codex:** DashHub reads how much you've used from the files Codex keeps on the PC, along with what each task is doing, and asks the Codex app for your stored resets.
- **Claude:** turn on **Show Claude usage limits** on the Claude card. Claude Code then passes your limits to DashHub through its status line (the line under the prompt). It works when your plan shows those limits. If you already have your own status line, it looks the same as before, and removing the hooks puts it back as it was.

## The other agents

With **Read quotas from your agent accounts** on, the Hub also reads:

- Gemini CLI, from the sign-in in `~/.gemini/oauth_creds.json` (or `$GEMINI_CLI_HOME`)
- Grok, from the sign-in in `~/.grok/auth.json` (or `$GROK_HOME`)
- Mistral Vibe, with `MISTRAL_API_KEY` or `~/.vibe/.env`
- Z.ai, with `ZAI_API_KEY`
- Ollama Cloud, with `OLLAMA_API_KEY`
- GitHub Copilot premium requests, with the sign-in of the Copilot editor plugins or the GitHub CLI
- Kimi Code, with `KIMI_CODE_API_KEY` or the sign-in in `~/.kimi-code/credentials`
- MiniMax, with a plan key in `MINIMAX_CODING_API_KEY` or `MINIMAX_API_KEY`
- OpenCode Go, with `OPENCODE_GO_API_KEY` or the key OpenCode saved
- Cline, with `CLINE_API_KEY` or the sign-in in `~/.cline/data/settings/providers.json`
- Kiro credits, with the sign-in of the Kiro IDE or of kiro-cli
- Antigravity, by running its own `agy usage --json`

Each is read every 3 minutes (every 10 for GitHub Copilot and Kiro, every 15 for Antigravity), and less often after errors. Keys stay on the PC. If CodexBar is installed, the Hub uses its readings for any provider it can't read itself. With CodexBar installed, turn on **Show the 30-day cost** in the settings of the **AI agent usage** widget to see the last 30 days of spend.

## Claude's sign-in on a Mac

On a Mac, Claude Code usually keeps its sign-in in the keychain. Turn on **Read Claude's sign-in from the Mac keychain**, in the same settings, to read quotas from there too. macOS may ask once.

## When a quota is missing

- **The sign-in expired.** DashHub never signs in for you: the quota waits until you use the agent again.
- **The reading is old.** Open the usage tile and select **Refresh usage**. DashHub waits at least a minute between manual checks and honors provider rate limits.
- **The agent isn't in the list above.** DashHub has no way to read its quota.
