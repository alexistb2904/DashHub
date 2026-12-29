---
title: Pi-hole and AdGuard Home
description: See what your ad blocker blocks and pause it for a few minutes.
order: 620
---

# Pi-hole and AdGuard Home

Shows how many DNS queries your ad blocker handled and blocked, and pauses blocking for a few minutes when a site breaks.

1. Turn on **Pi-hole and AdGuard Home** in **Editor → Extensions** and pick your **Ad blocker**.
2. Enter the address you open its web page at, like `http://192.168.1.2` or `http://pi.hole`.
3. Enter the password:
    - **Pi-hole** (version 6 or later): in Pi-hole, open **Settings → Web interface / API**, make an **app password** and paste it. Your own password then stays yours, and you can revoke the app password alone. Leave it empty if your Pi-hole has no password.
    - **AdGuard Home:** the user name and password you sign in with.
4. Add the **Ad blocking** widget. Its button pauses blocking for 5 minutes (change it in the widget's settings), and resumes it if it's already paused. The **Pause ad blocking** action does the same from any button or automation.

The counts cover the period your blocker shows on its own dashboard, usually the last 24 hours. The password stays on this PC and only goes to your blocker. For a blocker outside your home, use an address that starts with `https`, so the password can't be read on the way. Pi-hole 5 and older aren't supported, since their API is gone in version 6.
