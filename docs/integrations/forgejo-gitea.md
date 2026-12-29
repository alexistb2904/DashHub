---
title: Forgejo and Gitea
description: Show the CI, pull requests, notifications and issues of your Forgejo or Gitea server.
order: 390
---

# Forgejo and Gitea

Shows the CI of your repositories with the job that failed, the pull requests waiting for your review, your own ones, your notifications and the issues assigned to you. It works with your own Forgejo or Gitea server and with Codeberg.

1. On your server, click your picture, then **Settings → Applications**. On Forgejo 17, also click **New access token**.
2. Type a name, like DashHub. If the page asks which repositories the token can reach, pick **All**.
3. Under the permissions, set **issue**, **notification**, **repository** and **user** to **Read**. If you want the buttons that re-run or cancel CI, start a workflow and mark notifications as read, set **repository** and **notification** to **Read and write**.
4. Click **Generate token** and copy it. Your server shows it only once.
5. In **Editor → Extensions → Forgejo / Gitea**, turn it on, enter the address of your server, like `https://git.example.com`, and paste the token.
6. Add a widget:
    - **Repository CI** shows the last commit on the main branch of each repository: a dot for each check, and the job to look at when one fails. Pick up to 12 repositories, or leave the list empty to follow your 8 most recently active ones. Woodpecker, Drone and any other CI that reports to your server show up too.
    - **Pull requests** lists the ones you still have to review, then yours, with their CI and whether they can be merged.
    - **Notifications** lists what you haven't read. A check mark removes a line.
    - **Assigned issues** lists yours, the ones with a due date first.
7. For keys, pick these actions: **Open a Forgejo / Gitea page on the PC**, **Re-run failed CI (Forgejo / Gitea)**, **Cancel a running CI (Forgejo / Gitea)**, **Run a Forgejo / Gitea workflow** and **Mark all Forgejo / Gitea notifications as read**. A workflow can only be started this way when its file lists `workflow_dispatch` under `on:`.

Tap a line to open it in the PC's browser. On the smallest tile, each widget shows one number or one state, and a tap opens the list.

A banner tells you when CI fails on the main branch of a repository or on one of your pull requests, and when someone asks you for a review. You can turn banners off in the settings.

DashHub checks your server every 2 minutes, every 30 seconds for the repositories whose CI is running, and every 5 minutes when only the banners need it. A repository without CI is checked every 10 minutes.

**In your automations.** `forgejo.red` is the number of repositories whose CI failed, `forgejo.running` the number where it's running, `forgejo.to_review` the reviews you owe, `forgejo.unread` your unread notifications and `forgejo.failing` your pull requests with a failed CI.

**If something is missing**

- The re-run button needs Forgejo 17 or Gitea 1.26, and the cancel button Forgejo 16 or Gitea 28. Both only work on runs of Actions. With Woodpecker or Drone, tap the line to open the page of the commit.
- A mirror is left out of the automatic list. Pick it in the widget if you want it.
- "The certificate of this server isn't trusted": if it's your own server, turn on **Accept a self-signed certificate** under **Advanced options**.
- An address in plain `http` only works on your own network.

The token stays in DashHub and only goes to your server.
