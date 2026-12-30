---
title: Charts and statistics
description: Pick a chart, choose its colors, keep the past of a value, and fill a chart from an automation.
order: 45
---

# Charts and statistics

The charts are in the library, under **Essentials**. Each one shows a value of your PC, of an extension or of your automations.

## Pick a chart

- **Graph** follows one or several values over time, such as the processor and the memory.
- **Gauge** shows one value against a maximum, as a bar, a dial, blocks or a tank. **Key figure** writes it in large, with its change.
- **State timeline** shows when something was on or off, or which app was open.
- **Line chart**, **Bar chart**, **Pie chart**, **Ranking** and **Funnel** draw a list, such as your most played games. A line or bar chart can show several values of the list, stacked or side by side.
- **Table** and **Status grid** show every entry of a list, with a color that depends on its value.

## Choose the colors

Click the chart in the editor, then set the colors on the right:

- **Palette** colors the whole chart. **My colors** lets you pick them one by one.
- **Colors by name** gives one entry its own color. Minecraft stays green, whatever its place in the ranking.
- **Colors by value** changes the color from a value on: green, then orange from 60, then red from 85.
- **Accent color** sets the lines and highlights of that tile. Every widget has it.

With nothing set, a chart follows your theme.

## Keep the past of a value

A graph starts empty and shows the last two minutes. To go further back, choose a **Period**, from the last hour to the last 30 days. **Key figure** has the same choice under **Trend over**.

The PC then keeps that value, even with no screen open, as long as DashHub runs. The chart fills up as time goes by, and a gap in the line means that DashHub or the PC was off. DashHub only keeps the values of the charts on your pages. Everything stays on your PC, and goes after 30 days.

The lowest, average and highest values of the last hour and of the last 24 hours are also variables, for a button or an automation. For the processor, they are `history.system_cpu.avg_hour` and `history.system_cpu.max_day`.

## Fill a chart from an automation

The action **Add to a list** adds an entry to a list each time it runs. A chart then draws that list.

1. In **Editor → Automations and APIs**, create an automation and choose what starts it, such as a new song or a shortcut.
2. Add the action **Add to a list** and give the variable a name, such as `artists`.
3. Under **One entry per**, choose what an entry is:
    - **Run, with its time** adds a new entry each time, to draw a temperature or a price.
    - **Day, added up** keeps one entry per day, to count coffees or matches.
    - **Name, added up** keeps one entry per name, to count the songs of each artist.
4. Add a chart to a page and pick `vars.artists` as its list.

The templates **Count the artists I play** and **Count something every day** are ready to use. Numbers can also come from a website with an API request, or from another program with a [webhook](webhooks.md).

To show the panels of a Grafana server, see [Grafana](../integrations/grafana.md).
