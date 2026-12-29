---
title: Activity storage and platform support
description: What Activity saves, for how long, who can see it, and what each system can measure.
order: 130
---

# Activity storage and platform support

## Storage and privacy

**What is saved:** times, and the names of apps, games, categories, projects, languages and Git branches. File names are saved only if you turn that on. These names can be personal, so treat an exported history as private.

**What is never saved:**

- window titles, full paths, file contents and screenshots
- the keys you press. DashHub reads when the last input happened, never which key it was
- prompts, commands and replies of your AI agents. To count the lines a command changed, the AI Agents extension compares the files before and after in memory, and keeps only the two numbers
- the name of anything you put in **Don't count**

**Who sees it:**

- The history stays on your PC, in the extension's own file.
- By default, the screens you paired (the Nest Hub, or a device you added in **Settings → Devices**) see what their Activity widgets show. They never get exports or deletion controls. **What your screens see** can limit them to anonymous totals, or to nothing.
- A device you never added gets no history.
- The values automations read stay on the PC. Don't copy them into shared variables or notifications if you want to keep them private.
- Exported profiles and layouts contain no history, and shared profiles lose their Activity filters and custom labels.

**How long it is kept:**

- in detail for 90 days, or for the number you set in **Keep detailed history (days)**
- then by day, for about 400 days
- then by month

The file never goes over 10 MB: when it gets full, DashHub drops fine detail and old days first. The timeline and the views by hour or by session need the detailed history.

**How to erase it:** open the Activity page in **Extensions**, then **Export or erase history**. This does not erase your backups, the exports you already downloaded or snapshots of the disk.

## Platform support

| System | What works |
| --- | --- |
| Windows 10 / 11 | The app in front, fullscreen, time away, the lock screen, the screen saver, account switching, films and calls, and controllers. |
| Linux, X11 | The app in front and time away. Lock and sleep when the system reports them. |
| Linux, KDE Plasma on Wayland | The app in front, with details that vary by app. Time away when the desktop reports it. |
| Linux, Sway and Hyprland | The app in front. Time away when the desktop reports it. It may not see you leave during a game. |
| Linux, GNOME on Wayland | The app in front needs a compatible Focused Window extension. Time away is best effort. |
| macOS, Intel and Apple Silicon | The app in front and time away. Window details and fullscreen need the Accessibility permission, which you give yourself. |

If the system only gives an app name, Activity shows just that. If it can't tell when you are away, the time at the PC is unknown and the recent apps show what was in front.

How each system is read, and what was tested on it, is in the [engineering notes](../development/activity-internals.md).
