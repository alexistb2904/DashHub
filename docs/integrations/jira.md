---
title: Jira
description: Show your Jira issues or your team's sprint and change a status from the screen.
order: 400
---

# Jira

Shows your open Jira issues, a saved filter or your team's sprint, and lets you change an issue's status from the screen. Works with Jira Cloud and with a company server (Data Center 8.14 or later).

For Jira Cloud (your address ends in `atlassian.net`):

1. Open https://id.atlassian.com/manage-profile/security/api-tokens and click **Create API token**. Give it a name and an end date (a year at most), then copy it.
2. In **Editor → Extensions → Jira**, enter your Jira address (`mycompany.atlassian.net`), the email you sign in with, and the token. Then turn it on.
3. Add the **Jira issues** or **Jira sprint or board** widget.

For a company server:

1. In Jira, click your picture, open **Profile**, then **Personal access tokens**, and click **Create token**.
2. In **Editor → Extensions → Jira**, set **Where your Jira runs** to **A company server**, enter its address and the token. Then turn it on.
3. If DashHub says it doesn't know the server's certificate, turn on **Accept a self-signed certificate**, only if the server is your company's.

**Jira issues** shows one list: your open issues, what is due within 7 days, what you reported, watch or finished this week, or one of your saved filters. You can also type a JQL search. **Jira sprint or board** shows how much is done, the days left and the issues. The small upright mark on the bar is today: if it's ahead of the filled part, the sprint is running late. A Kanban board shows its issues without days.

Tap an issue to move it to another status, assign it to yourself or open it on the PC. Only the statuses Jira allows at that moment are listed. When Jira wants more details for a move, the button has an arrow and opens the issue on the PC.

You can also add a **Move my current issue** button, which moves the issue you're working on (your first issue in progress) to a status you choose, and tiles for the number of open, late and in progress issues.

A banner shows up when an issue is assigned to you. In the settings, choose whether that works only while Jira is on one of your pages, always, or never. It needs a connected screen.

DashHub reads your issues every 2 minutes and a sprint every 5 minutes, and nothing while no page uses Jira, unless the banner is set to work always. A list shows its first 40 issues and counts up to 100, a sprint counts up to 1,000. When a board has several sprints running, the first one is shown. The token stays on this PC and is only sent to your Jira, or to Atlassian's own address if you made a token with scopes. Screens that can only view see the titles but can't change anything.
