---
title: Browsers, tablets and Echo Show
description: Open DashHub in a browser on a tablet, a phone, a Raspberry Pi or an Echo Show, and add it to the home screen.
order: 30
---

# Browsers, tablets and Echo Show

**Any recent browser.** DashHub needs Chrome or Edge 95 or newer (late 2021), Firefox 121 or newer, or Safari 15.4 or newer. An older tablet that can't update its browser shows a message saying so after a few seconds. Open the address that DashHub shows (`http://<PC address>:<port>/`) in Chrome, Firefox, Safari or Edge on a tablet, a phone, an old laptop or a Raspberry Pi with a touch screen in kiosk mode. You pick which devices may do that, and whether they can only view or also control (see [Privacy and security](../using/privacy.md)).

**Amazon Echo Show.** An Echo Show with the Amazon Silk browser opens the same page. Start DashHub on the PC, connect the Echo Show to the same local network, then open the address DashHub shows in Silk and allow the Echo Show in **Settings → Devices**. You don't need Google Cast, an Alexa skill or Home Assistant, and nothing changes on the Echo. It works like any other browser: there's no native integration, and it hasn't been tested on every model. Silk can go back to the Echo's home screen after a while without use or after a restart, so you may have to open the page again.

## Install as an app

On a phone or a tablet you can add DashHub to the home screen. It then gets the DashHub icon and the dark background while it loads, and opens on the profile or pages its address names (`?profile=` or `?pages=`).

- **iPhone and iPad (Safari):** Share, then **Add to Home Screen**. The icon opens DashHub without Safari's address bar, in landscape or portrait.
- **Android (Chrome):** menu, then **Add to home screen**. DashHub's address starts with `http://` and points at your local network, so Chrome counts the page as not secure and won't install it as a full app. Depending on the Chrome version, the icon opens DashHub full screen or in an ordinary Chrome tab.

Browsers keep two things for secure pages, served over HTTPS or from the PC itself (`localhost`), and `http://<PC address>` isn't one:

- **Keeping the screen on.** On a secure page DashHub asks the browser to keep the screen on while it shows, on a touch screen or when opened from its icon. Over `http://` the screen follows its own sleep timer. On Android, **Developer options → Stay awake** keeps it on while the device charges. On an iPad, set **Display & Brightness → Auto-Lock** to Never.
- **The offline page.** If you open DashHub from its icon while the PC is off, the browser shows its own error page. Open it again once the PC is on. A page that is already open handles it by itself: it shows **PC not reachable**, then the [dim clock](overview.md#when-the-pc-is-off). On a secure page, DashHub also has a page of its own for that case: the time, **PC not reachable**, and a new try every 10 seconds until the PC answers.

The icon, the manifest and the offline page follow the rule of the Hub page: a device that isn't allowed in **Settings → Devices** gets none of them.
