---
title: Grafana
description: Show Grafana dashboards, panels and alerts on your screens.
order: 610
---

# Grafana

Shows your Grafana dashboards on your screens: a whole dashboard, a single panel, or the alerts that are firing.

1. In Grafana, open **Administration → Users and access → Service accounts** and click **Add service account**. Name it `dashhub` and give it the **Viewer** role, which can read dashboards but not change them.
2. On the page of that account, click **Add service account token**, then **Generate token**, and copy it. Grafana shows it only once. If your Grafana opens without signing in, you can skip these two steps.
3. In **Editor → Extensions → Grafana**, turn it on, enter the address you open Grafana at (like `http://192.168.1.20:3000`) and paste the token.
4. Add a widget:
    - **Grafana dashboard** shows all the panels of a dashboard, laid out as in Grafana. Scroll through them, and tap one to enlarge it.
    - **Grafana panel** shows one panel. Pick the dashboard, then the panel.
    - **Grafana value** shows one number from a panel, such as a temperature or the space left on a disk. It fits a small tile. Tap it to open the whole panel.
    - **Grafana alerts** lists the alerts that are firing.
    - **Grafana alert rules** shows the state of each alert rule, even when all is well. Pick the ones to follow, or leave the list empty to see them all.
5. If the dashboard has lists at the top in Grafana, such as a server, **Variables** sets them for this widget. You can place the same panel twice, once for each server.

## Change the look

The panels keep the colors and the shape they have in Grafana. To change them on your screens, click the widget in the editor. Your dashboard in Grafana stays as it is.

- **Show as** draws the data of a panel another way: a chart over time, numbers, a gauge, bars, a pie chart, a table or a timeline of states.
- **Palette** changes all the colors, and **Colors by name** gives one server or one disk its own color.
- **Line**, **Thickness**, **Fill under the line** and **Legend** change the charts.
- **Look**, on a Grafana value, shows the number with its curve, on its own, in a gauge or with a bar. **Color** replaces the color Grafana gives it.

## On your screens

To show several dashboards in turn, put them in a stack and set it to rotate. The value, alerts and alert rules widgets also work on a Stream Deck, where a new value can take 30 seconds to show.

In full screen, the buttons at the top change the time range. On a chart, slide your finger to read the values.

Turn on **Show a banner when an alert fires** in the extension's settings to see new alerts on any page. The number of alerts is also a variable, `{grafana.firing}`, for a button or an automation.

**In your automations.** Under **Automations and APIs**, an automation can watch these values, and a button or a label can show them:

- `grafana.firing` is the number of alerts firing, and `grafana.alerts.0.name` is the name of the latest one. The **Grafana alert** template is ready to use.
- `grafana.rule` holds the state of each alert rule: `firing`, `pending`, `ok`, `nodata`, `error` or `paused`. For example, `grafana.rule.disk_almost_full` is equal to `firing`.
- To watch a number from a panel, open the extension's settings, pick the dashboard under **Value for automations**, then the panel and the value, and give it a name. A value named `CPU` becomes `grafana.values.cpu`. You can add up to 8.

Automations and buttons can also **check Grafana now**, **add a note to a Grafana dashboard** and **silence a Grafana alert**. The last two write to Grafana, so they need a service account with the **Editor** role instead of Viewer.

DashHub draws the panels itself, so a few differ from Grafana. Maps, canvases and node graphs don't show, and a note in full screen names the data changes DashHub left out. If a panel says that its data can't be read, open it in Grafana to see whether it works there.

The token stays on this PC and only goes to your Grafana. A view-only screen can only read the panels that are on your pages. For a Grafana outside your home, use an address that starts with `https`.
