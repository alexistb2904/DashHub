---
title: Reminders and notes
description: Set local reminders and alarms, and keep notes on your screens.
order: 320
---

# Reminders and notes

## Reminders

Local reminders and alarms. Nothing leaves the PC, except the Apple reminders you tick on a Mac, which iCloud keeps in sync.

Add one from the **Reminders** widget (+, then a quick time), with an **Add a reminder** button or automation step (in N minutes, or at a time such as 18:30, repeating daily, on weekdays, weekly or monthly), or list daily ones as `08:30 Take my pills` under **Every day** in the settings. In **Editor → Extensions**, **Reminders** is inside the **Calendar** entry. When a reminder is due, a banner stays on the screens until you tap it, which marks the reminder done. In the widget, tap a reminder to mark it done and hold it to snooze it. `reminders.due_count` counts the reminders waiting.

### Apple Reminders, on a Mac

When DashHub runs on a Mac, the settings of **Reminders** have **Lists from Apple Reminders**. Allow DashHub when macOS asks, then pick the lists to show, and remove one to hide it. Their reminders show up in the **Reminders** widget with yours, and DashHub reads them again every 30 seconds. Tap one to mark it done, on your iPhone too. One with a time also shows a banner when it's due. To snooze or change one, or to add one to an Apple list, use the Reminders app.

## Notes

Notes and checklists kept on the PC. Nothing leaves it.

Add the **Checklist** widget, under **Notes** in the library, and pick a list, or type a new name to start one. Tap + to add an item and tap an item to tick it, then the bin in the corner clears what's done. Set **Show** to **The note** to show free text instead, and a tap opens it to edit. The **Add an item**, **Tick or untick an item**, **Clear done items** and **Write the note** actions work from buttons and automations too. `notes.left` counts the items left on every list, and `notes.lists.shopping_list.left` on a list named Shopping list.

### Apple Notes, on a Mac

When DashHub runs on a Mac, set **Show** to **A note from Apple Notes** and pick the note. macOS asks once whether DashHub may control Notes. The widget shows the text of the note, without its pictures or ticks, and a tap opens all of it. DashHub reads it again every minute while the Notes app is open, and keeps the last copy when it's closed. Locked notes aren't listed, you can't edit a note from a screen, and view-only screens don't get the text.
