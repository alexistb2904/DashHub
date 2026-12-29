---
title: Calendar
description: Show your agenda from your Mac, Google Calendar, iCloud, Outlook, Notion or an .ics file.
order: 310
---

# Calendar

Shows your agenda from your Mac, Google Calendar, iCloud, Outlook, Notion or an .ics file. DashHub only reads your calendars, it never changes them.

## Connect an account or add a file

In **Editor → Extensions → Calendar**, turn it on and click **Connect a calendar**. A page opens with one block per service. Once connected, tick the calendars you want to see, and untick the others at any time. Then add the **Agenda**, **Next up**, **Current event** or **Month** widget from the library.

- **Calendars on this Mac:** when DashHub runs on a Mac, click **Use this Mac's calendars** and allow it when macOS asks. Every calendar of the Calendar app is there, iCloud, Google and Exchange included, with no password to type. DashHub reads them again every minute. If you said no, allow it in **System Settings → Privacy & Security → Calendars**, with full access.
- **Google Calendar:** the page walks you through a small free Google project of your own, about three minutes, then you sign in. The private link below is quicker to set up. Signing in only works on the PC that runs DashHub, so a DashHub Server uses the private link.
- **iCloud:** create an app-specific password on Apple's page and paste it with your Apple email. Your usual Apple password doesn't work here. The same block takes Nextcloud, Fastmail and other CalDAV servers: replace the server's address.
- **Notion:** create a token on Notion's page and paste it. DashHub lists the databases that have a date, and you tick the ones to show. The Notion Calendar app can't be read: connect the Google or iCloud account it shows instead.
- **Calendar file:** pick an .ics file. DashHub keeps a copy, so add it again when the file changes.

You know it worked when the calendar appears under **Your calendars**, at the top of the page. To disconnect an account, click **Remove** there.

## See the details of an event

Tap an event in a widget or in the agenda to see its place, notes and guests. If it has a link, a button opens it on the PC: **Join on the PC** for a Meet, Zoom, Teams, Webex or FaceTime call. This works with every kind of calendar, as long as it shares those details. A calendar published with the busy times only has none. Screens that can only view don't get the places, notes, guests or links.

**Current event** shows all of this on the page, for the event under way, or the next one when you're free.

## Use a private link

A link needs no account, and it's the way to go for Outlook.

1. Copy the calendar's private link:
    - **Google Calendar:** Settings, click the calendar on the left, then **Integrate calendar**, and copy **Secret address in iCal format**.
    - **Outlook:** Settings, Calendar, **Shared calendars**, **Publish a calendar**, then copy the **ICS** link.
    - **iCloud:** share the calendar as a **Public Calendar** and copy its link.
2. In **Editor → Extensions → Calendar**, turn it on and add one row per calendar: a name if you like, and the link.
3. Add the **Agenda**, **Next up**, **Current event** or **Month** widget from the library.

DashHub checks each calendar every 15 minutes (change it with **Download every (minutes)** under **Advanced options**). Anyone with one of these links can read that calendar, so keep them to yourself. If one leaks, make a new one in the calendar's settings. The links stay on the PC and never reach the screens. A banner shows 10 minutes before an event (set 0 to turn it off). `calendar.now`, `calendar.minutes_to_next` and `calendar.today_count` can drive buttons and automations.
