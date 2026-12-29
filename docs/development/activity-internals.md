---
title: Activity engineering notes
description: How Activity collects its data, and what was verified on each system.
order: 100
---

# Activity engineering notes

`System` provides one foreground stream to Activity and automatic profiles. `AppWatch` remains responsible for a different question (whether a configured process is running). Activity subscribes only when enabled and unpaused. No system collector is started solely for a disabled extension. Agent state arrives over a narrow in-process adapter, and SQLite uses DashHub's private worker. Report queries are bounded, cached and invalidated on writes. The renderer shares inflight requests across visible tiles. The SSE path restricts Activity automation data to loopback.

Design references: [ActivityWatch's event model](https://docs.activitywatch.net/en/latest/buckets-and-events.html), [WakaTime plug-in guide](https://wakatime.com/help/creating-plugin), and [Code Time for VS Code](https://github.com/swdotcom/swdc-vscode). Activity uses consolidated intervals like an event tracker but cannot get editor-level observations the WakaTime and Code Time editor hooks provide. Its implementation depends on DashHub's existing extension runtime, not on any of those trackers.

## What was verified

| Platform | Verification |
|---|---|
| Windows 10 / 11 | Native contracts tested with fixtures. Real foreground windows and last input verified. Real lock, sleep and physical controllers not verified. |
| Linux X11 | Native focus, title switch and idle reset ran on private Xvfb, full DashHub process, real browser and local test windows verified. |
| KDE Wayland | Contracts tested, actual desktop permissions/lifecycle not verified. |
| Sway / Hyprland | No real compositor session so far. |
| GNOME Wayland | No claim of support without Shell integration. No real session so far. |
| macOS Intel / Apple Silicon | Native contracts only, no physical Mac so far. |
