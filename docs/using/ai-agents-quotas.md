---
title: AI agent quotas
description: Which agent accounts DashHub can read quotas from, and where it finds the sign-in.
order: 100
---

# AI agent quotas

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
