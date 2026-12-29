---
title: Trello
description: Show your Trello cards by due date.
order: 420
---

# Trello

Shows your Trello cards by due date (overdue, today, this week, later). It only reads.

1. Open https://trello.com/power-ups/admin and click **New**. Give it any name, pick your workspace, fill in the contact fields it asks for, leave **Iframe connector URL** empty and click **Create**. Trello only hands out keys this way, even if you never use it as a Power-Up.
2. Open **API key** and click **Generate a new API key**. In DashHub, turn on **Trello** in **Editor → Extensions** and paste the **API key** (not the secret) there.
3. The Trello card now shows a link. Open it, click **Allow**, and paste the code Trello shows in the **Token** field.
4. If you like, change **Boards**, **Only cards assigned to me** (on at first) and **Days ahead** (14 at first). Then add the **Trello cards** widget. Tapping a card opens it on the PC.

DashHub checks your boards every 5 minutes. The key and the token stay on this PC. Screens that can only view get no card links.
