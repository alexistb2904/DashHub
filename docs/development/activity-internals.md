---
title: Activity engineering notes
description: How Activity collects its data, and what was verified on each system.
order: 100
---

# Activity engineering notes

`System` provides one foreground stream to Activity and automatic profiles. `AppWatch` remains responsible for a different question (whether a configured process is running). Activity subscribes only when enabled and unpaused. No system collector is started solely for a disabled extension. Agent state arrives over a narrow in-process adapter, and SQLite uses DashHub's private worker. Report queries are bounded, cached and invalidated on writes. The renderer shares inflight requests across visible tiles. The SSE path restricts Activity automation data to loopback.

Design references: [ActivityWatch's event model](https://docs.activitywatch.net/en/latest/buckets-and-events.html), [WakaTime plug-in guide](https://wakatime.com/help/creating-plugin), and [Code Time for VS Code](https://github.com/swdotcom/swdc-vscode). Activity uses consolidated intervals like an event tracker but cannot get editor-level observations the WakaTime and Code Time editor hooks provide. Its implementation depends on DashHub's existing extension runtime, not on any of those trackers.
