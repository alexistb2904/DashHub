---
title: Nest Hub and Google Cast displays
description: Cast DashHub to a Nest Hub or a Chromecast, which devices work, and what happens when a cast stops.
order: 20
---

# Nest Hub and Google Cast displays

## Start a cast

1. On the PC, open **Settings → Devices** and go to **Nest Hub or Chromecast**.
2. Click **Search the network** and pick your device, or type its address under **Cast device address** and click **Add**. The Google Home app shows the address under **Device information**. The cast starts by itself.
3. In the window that opens, choose what the device shows (**Automatic profile**, **A profile** or **Some pages**). If you changed something, click **Save**.

To stop the cast and start it again later, use **Stop casting** and **Start casting** under **Your screens**.

A Cast screen paired to a PC can always press buttons.

## Which devices work

**With touch.** DashHub casts the page with DashCast, and you use it with your fingers.

| Device | Status |
| --- | --- |
| Google Nest Hub (1st gen) | Tested every day with DashHub |
| Google Nest Hub (2nd gen) | Tested with DashHub, works the same as the first one |
| Google Nest Hub Max | Shows web pages with touch, reported by others. Not tested here |
| Lenovo Smart Display 7 and 10 | Touch works on cast pages, reported by Home Assistant users. Not tested here |
| Lenovo Smart Display 8, JBL Link View, LG XBOOM AI ThinQ WK9 | Google Assistant displays built on the same platform. Nobody has reported a test yet. |

**Without touch.** The page shows, and you watch it: a clock, your music, notifications, agent sessions. Use the PC or another screen for the buttons. This covers:

- the Chromecast with a screen attached, Chromecast with Google TV and Google TV Streamer
- TVs with Chromecast built in (Google TV and Android TV sets from Sony, TCL, Philips and others)

**Not supported.** Speakers such as the Nest Mini, Nest Audio and Google Home have no screen. The Lenovo Smart Clock can't show cast web pages.

## When the cast stops

- **When the PC is off, DashHub doesn't end the cast.** The page stays on the device with [what you chose for that moment](overview.md#when-the-pc-is-off), and your pages come back when the PC does.
- **The page asks the device to keep it.** A Nest Hub leaves a page that plays nothing after about 10 minutes. DashHub shows it an invisible picture every 9 minutes, like Home Assistant does, so phones and the Google Home app can list **DashHub** as playing. The device downloads Google's Cast library for this, so it needs internet access when the page opens.
- **A dropped cast comes back by itself.** If the device still leaves the page, DashHub notices and puts it back, waiting a little longer after each failure (up to two minutes). Nothing can put it back while the PC is off.
- **A page that no longer answers is started again.** The screen goes back to its own home for a few seconds while DashHub does it.
- **A new address is found again.** If your router gives the device a new address, DashHub recognizes it by its Cast identifier and keeps its settings. This can take a minute or two, and DashHub then searches again every ten minutes. A fixed address for the device in your router avoids the wait.
- **Another device never gets the cast by mistake.** If one took the old address, DashHub doesn't cast to it, unless you choose **Show DashHub** and the first device is nowhere on the network.
- **If it stays stuck,** see [The Nest Hub or Cast screen](connection-problems.md#the-nest-hub-or-cast-screen).
