---
title: Uptime Kuma
description: Show the monitors of one Uptime Kuma status page.
order: 600
---

# Uptime Kuma

Shows the monitors of one Uptime Kuma status page: which are up, how fast they answer, their last checks and their uptime over 24 hours.

1. In Uptime Kuma, open **Status Pages**, create a page and add the monitors you want to see.
2. Turn on **Uptime Kuma** in **Editor → Extensions**, enter the address you open Uptime Kuma at (like `http://192.168.1.10:3001`) and the end of the status page's address (`home` for `http://192.168.1.10:3001/status/home`).
3. Add the **Uptime Kuma monitors** widget, or **Uptime Kuma alert**, which only appears while a monitor is down or DashHub can't read the status page.

DashHub reads the status page once a minute, the same public page anyone with its address can open, so it needs no password.
