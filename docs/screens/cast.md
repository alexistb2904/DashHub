---
title: Nest Hub and Google Cast displays
description: Which Google Cast devices work, with or without touch, and what DashHub does when a cast stops.
order: 20
---

# Nest Hub and Google Cast displays

**Google Cast displays with touch.** DashHub casts the page with DashCast, and you use it with your fingers.

| Device                                                       | Status                                                                                |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| Google Nest Hub (1st gen)                                    | Tested every day with DashHub                                                         |
| Google Nest Hub (2nd gen)                                    | Tested with DashHub, works the same as the first one                                  |
| Google Nest Hub Max                                          | Shows web pages with touch, reported by others. Not tested here                       |
| Lenovo Smart Display 7 and 10                                | Touch works on cast pages, reported by Home Assistant users. Not tested here          |
| Lenovo Smart Display 8, JBL Link View, LG XBOOM AI ThinQ WK9 | Google Assistant displays built on the same platform. Nobody has reported a test yet. |

**Google Cast devices without touch.** The page shows, and you watch it: a clock, your music, notifications, agent sessions. Use the PC or another screen for the buttons. This covers the Chromecast with a screen attached, Chromecast with Google TV, Google TV Streamer, and TVs with Chromecast built in (Google TV and Android TV sets from Sony, TCL, Philips and others). Speakers such as the Nest Mini, Nest Audio and Google Home have no screen and can't show anything.

A Nest Hub sometimes drops a cast after a while. DashHub notices and puts the page back by itself, waiting a little longer after each failure (up to two minutes). **Settings → Devices** shows where it's stuck: the device doesn't answer, the cast was refused, or the page shows but hasn't connected. When something's wrong it also shows a QR code of the page address, to open it in a browser instead. The QR code holds only the address: the device still has to be allowed in **Settings → Devices**, and DashHub never opens access by itself. The Lenovo Smart Clock can't show cast web pages.

If your router gives a Nest Hub or another Cast device a new address, DashHub recognizes it by its Cast identifier, finds it again and keeps its settings. This can take a minute or two, and DashHub then searches again every ten minutes. It never casts to another device that took the old address, unless you choose **Cast again** and the first device is nowhere on the network.
