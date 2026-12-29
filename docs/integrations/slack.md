---
title: Slack
description: Show your unread Slack mentions and direct messages.
order: 70
---

# Slack

Shows your unread Slack mentions and direct messages, through a small Slack app you create in your own workspace. It only reads, it's free and it takes about three minutes.

1. Open https://api.slack.com/apps and click **Create New App**, then **From a manifest**. Pick your workspace and choose **JSON**.
2. In DashHub, under **Editor → Extensions → Slack**, copy the text shown under **User OAuth Token** and paste it in Slack. This text tells Slack which permissions the app needs, all read-only, so you don't have to tick them one by one. Click **Next**, then **Create**.
3. Click **Install to Workspace**, then **Allow**. Some workspaces need an admin to approve the app first.
4. Copy the **User OAuth Token**, the one that starts with `xoxp-` (not the bot token that starts with `xoxb-`), and paste it in DashHub. If Slack is still off there, turn it on.
5. Add the **Slack mentions** widget. Tapping a message opens it on the PC.

DashHub checks Slack every minute while a page uses it. The token stays on this PC. Screens that can only view see who wrote and where, never the text or links, and banners never show message text. The token can read every message you can see, so delete the app in Slack when you stop using it.
