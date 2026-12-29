---
title: Uninstall DashHub
description: Remove DashHub from Windows, Linux or macOS, with or without your settings.
order: 70
---

# Uninstall DashHub

On Windows, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/alexistb2904/DashHub/main/uninstall.ps1 | iex
```

On Linux or macOS, in a terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/alexistb2904/DashHub/main/uninstall.sh | bash
```

It asks before removing DashHub, then whether to delete your data too (settings, pages, uploads). Your data stays unless you answer yes. On Linux, it also asks before it removes the udev rule it installed. The [options](install.md#options) `--yes`, `--purge` and `--dry-run` (`-Yes`, `-Purge`, `-DryRun` on Windows) go in the same place as for the install script, for example `| bash -s -- --purge`.

Uninstalling leaves the hooks DashHub added to your AI agents' settings (`~/.claude`, `~/.codex` and the others). Remove them first in **Editor → Extensions → AI Agents**, with **Remove DashHub hooks** on each agent's card.

To uninstall DashHub by hand on macOS, first turn off **Start DashHub when you sign in** in **Settings → General**, so it stops opening at login. Quit it from its menu bar icon, then drag it from Applications to the Trash. Your settings stay in `~/Library/Application Support/com.dashhub.desktop` until you delete that folder. Two smaller folders stay too: `~/Library/Caches/com.dashhub.desktop` and `~/Library/WebKit/com.dashhub.desktop`.
