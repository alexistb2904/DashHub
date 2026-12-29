---
title: Todoist
description: Show your Todoist tasks, tick them off and add new ones.
order: 430
---

# Todoist

Your Todoist tasks on your screens. Tick them off with a tap, add new ones in plain words, and see what comes next.

1. Open Todoist in a browser or on your computer. Click your picture, then **Settings → Integrations → Developer**, and click **Copy API token**. The phone app doesn't show the token.
2. In DashHub, under **Editor → Extensions → Todoist**, turn it on and paste the token in **API token**.
3. Add the **Todoist tasks** widget to a page. Choose what it shows: today and overdue, the next 7 days, one project, or a filter. The projects and the filters you saved in Todoist are in the lists. You can also type a filter yourself, like `p1 & today`.
4. For one big key, add **Next Todoist task**. For a number, add the value tiles: today, overdue, done today.

What you can do:

- **Tap a task** to tick it. You have 5 seconds to tap it again and undo. Todoist only hears about it after that, so an undo never breaks a repeating task. A repeating task moves on to its next date.
- **Hold a task** to move it to today, tomorrow or next week, or to open it on the PC. Its time and its repeat stay the same.
- **Tap +** and write as you would in Todoist: `Call the dentist tomorrow at 10`, `Water the plants every Monday #Home`. Use the language of your Todoist account. The buttons set the day and the priority without typing.
- **Add a task** is also an action for a button, handy for something you write down often.

The circles use the Todoist colors: red for priority 1, orange for 2, blue for 3. When a task with a time is due, a banner shows up, as long as a Todoist widget is on one of your pages. Tap the banner to tick the task.

DashHub asks Todoist once a minute for what changed, and only while a screen uses it. A list shows 50 tasks at most. In today and the next 7 days, tasks given to someone else in a shared project are left out. The token stays on this PC, but it opens your whole Todoist account, so don't share it. **Issue a new API token** in Todoist cancels the old one, and also signs you out of Todoist everywhere. This extension is not created by, affiliated with, or supported by Todoist.
