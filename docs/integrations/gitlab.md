---
title: GitLab
description: Show your pipelines, merge requests, to-dos and issues, on GitLab.com or your own server.
order: 380
---

# GitLab

Shows the pipelines of your projects with the stage and the job that failed, the merge requests waiting for your review, your own ones, your to-dos and the issues assigned to you. It works with GitLab.com and with your own GitLab server.

1. Create a token. Open https://gitlab.com/-/user_settings/personal_access_tokens?name=DashHub&scopes=read_api. The name and the **read_api** box are already filled in. With your own server, replace `gitlab.com` with its address.
    - If GitLab asks which kind of token you want, pick **Legacy token**.
    - **read_api** is enough to see everything, and DashHub can't change anything with it.
    - Tick **api** instead if you want the buttons that retry, cancel or run a pipeline and mark to-dos as done.
2. Click **Generate token** and copy it. GitLab shows it only once.
3. In **Editor → Extensions → GitLab**, turn it on and paste the token. For your own server, also enter its address, like `https://gitlab.example.com`.
4. Add a widget:
    - **GitLab pipelines** shows the latest pipeline on the main branch of each project: a dot for each stage, and the job to look at when one fails. Pick up to 12 projects, or leave the list empty to follow your 8 most recently active ones. **My pipelines** shows the ones you started instead, on any branch.
    - **Merge requests** lists the ones you still have to review, then yours, with what holds each one back: a conflict, open threads, a missing approval.
    - **To-dos** is your GitLab to-do list. A check mark removes a line.
    - **Assigned issues** lists yours, with their due date.
5. For keys, pick these actions: **Open a GitLab page on the PC**, **Run a GitLab pipeline** (a project, a branch and variables if it needs some), **Retry a failed GitLab pipeline**, **Cancel a GitLab pipeline** and **Mark all GitLab to-dos as done**.

Tap a line to open it in the PC's browser. On the smallest tile, each widget shows one number or one state, and a tap opens the list. A narrow tile leaves out the retry, cancel and check buttons.

A banner tells you when a pipeline fails on the main branch of a project, when the pipeline of one of your merge requests fails, and when someone asks you for a review. You can turn banners off in the settings.

DashHub checks GitLab every 2 minutes, every 30 seconds while a pipeline runs, and every 5 minutes when only the banners need it. A project whose main branch has no pipeline is checked every 10 minutes.

**In your automations.** `gitlab.red` is the number of projects whose pipeline failed, `gitlab.running` the number of pipelines running, `gitlab.to_review` the reviews you owe, `gitlab.todos` your to-dos and `gitlab.failing` your merge requests with a failed pipeline.

**If something is missing**

- GitLab tokens expire, after a year at most by default. The extension warns you two weeks before.
- "The certificate of this server isn't trusted": if it's your own server, turn on **Accept a self-signed certificate** under **Advanced options**.
- An address in plain `http` only works on your own network.
- GitLab 17.6 or newer is best. Before that, reviews you have already done stay in the list. Before GitLab 16, the extension may not work.

The token stays in DashHub and only goes to your GitLab.
