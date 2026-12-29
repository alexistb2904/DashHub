---
title: GitHub
description: Show your pull requests, reviews, issues, CI and notifications.
order: 370
---

# GitHub

Shows your open pull requests with their checks and reviews, the reviews asked of you, the issues assigned to you, the CI of your repositories, your unread notifications and your contributions. Buttons can also re-run a failed CI, start a workflow and mark notifications as read. DashHub changes nothing on GitHub until you press one of those buttons.

1. Turn on **GitHub** in **Editor → Extensions**.
2. Sign in one of three ways:
    - **With GitHub CLI** (simplest, everything works): install it from https://cli.github.com, open a terminal, type `gh auth login` and answer its questions. Leave the token field empty in DashHub: it uses that sign-in.
    - **With a classic token** (everything works): open https://github.com/settings/tokens/new, name it DashHub, tick **repo**, pick an expiry and click **Generate token**. Copy it and paste it in the **Personal access token** field.
    - **With a fine-grained token** (only the repositories you pick, no notifications): open https://github.com/settings/personal-access-tokens and click **Generate new token**. Name it DashHub and pick the repositories. Under **Permissions**, set **Metadata**, **Contents**, **Pull requests**, **Issues** and **Commit statuses** to **Read-only**, and **Actions** to **Read and write** if you want the re-run and workflow buttons. Click **Generate token**, copy it and paste it in DashHub. This kind of token can't see notifications, so that list and its count stay empty.
3. Add the widgets you want:
    - **GitHub pull requests**: yours, the ones waiting for your review and the issues assigned to you. At one button it shows the counts and opens the full list.
    - **GitHub CI**: the state of the main branch of your repositories with the latest pushes, or of up to 12 you pick. A red one gets a button that re-runs its failed jobs.
    - **GitHub notifications**: your unread threads. Mark one or all of them as read from the widget.
    - **GitHub contributions**: your year as a grid, with today, the week and your streak.
    - **GitHub repository**: pick a repository, then Actions and CI, commits, pull requests, issues or releases. A failed run gets a re-run button.
    - **GitHub stars**: pick a public repository.
4. For keys, pick these actions: **Open a GitHub page on the PC** (notifications, pull requests, reviews, issues or a repository), **Re-run failed CI** (a repository and a branch, the main one if you leave it empty), **Run a GitHub workflow** (a repository and one of its workflows) and **Mark all GitHub notifications as read**. A workflow can only be started this way when its file lists `workflow_dispatch` under `on:`.

A tap on a row opens it in the PC's browser. DashHub checks GitHub every 3 minutes (change it with **Seconds between two reads** under **Advanced options**) and star counts every 20 minutes. The token stays on this PC. For GitHub Enterprise, enter your server's address in **API address** under **Advanced options**, like `https://your-server/api/v3`. Banners for failing checks or a new review request can be turned off. Screens that can only view get no links.
