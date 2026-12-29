---
title: Lines and time spent with AI
description: How Activity counts the lines your AI agents changed and the time you spent with them.
order: 120
---

# Lines and time spent with AI

## Lines changed by AI

These are the lines that your AI agents added and removed in files, edit by edit. If an agent writes a line and then rewrites it, that is two lines added and one removed. The total is the work done, so it is usually higher than what `git diff` shows at the end of the day.

Counted:

- Edits made with the agent's own tools: new files, changes, deleted files and notebooks.
- Files changed by a command the agent ran, such as a formatter, when DashHub can tell which files changed.
- Edits by background agents, sub-agents and agents on another PC that sends its agents to this one.

Not counted:

- Lines you type yourself, and suggestions you accept while typing.
- Edits that failed or that you refused.
- Files that git moves around: checkout, pull, merge, stash and similar commands.
- Lock files, minified files, installed packages and files that are not text.
- Changes to line endings only.
- Edits made while DashHub was closed or Activity was paused. They are not added later.

When DashHub knows that an agent changed something but not how much, it does not guess. The report shows how many edits were **not measured**, and their lines are not in the total. This happens mostly with commands that end with an error or write files DashHub could not identify, with files over 1 MB, and with agents that say nothing about their edits.

A command that does not show that it writes files, such as a script of your own, can be missed without appearing as not measured. Claude Code reports what most of its commands changed, so this mainly concerns the other agents.

| Agent | Lines |
| --- | --- |
| Claude Code, Codex, Copilot CLI, OpenCode, Gemini CLI | Counted from what the agent reports, or from the files it names. |
| Amp | Edits and new files are counted. A file written over in one go is not measured, and on Linux neither is a new file. |
| Cursor, Cline, Pi, Hermes and other agents connected through hooks | Counted when the agent names the file. Otherwise the edit is not measured. |
| Codex commands that write files | Not measured. Codex does not say which files changed. |

## AI time

**AI activity** is the time at least one agent was working. Two agents working for the same minute count as one minute. A second report adds up the time of each agent. Time spent waiting for your answer or your permission is not work. When an agent goes silent, its time stops after two minutes, and the gap is filled in if it speaks again within ten minutes, for example after a long build.

**AI assistance** is the share of your coding time during which an agent was working. It is not the share of code written by AI.

Activity reads what the AI Agents extension already knows, so it needs that extension to be on. Tokens and costs are not shown here.
