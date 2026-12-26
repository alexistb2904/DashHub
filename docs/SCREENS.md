# Screens

<img src="media/every-screen.webp" alt="A desk at night: a game on the PC monitor, and DashHub on a Nest Hub, a phone and a tablet around the keyboard" width="100%">

Your game stays on the monitor while the music, the voice channel and the mixer sit on the screens around it. Each screen can show its own profile.

<img src="media/screens.webp" alt="DashHub on a tablet, a Nest Hub and a phone at the same time" width="100%">

DashHub was designed on a first-generation Nest Hub: a 1024 × 600 touch screen. Any screen that can load a web page works too, and the grid stretches to fill it. Landscape works best.

**Google Cast displays with touch.** DashHub casts the page with DashCast, and you use it with your fingers.

| Device                                                       | Status                                                                                |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| Google Nest Hub (1st gen)                                    | Tested every day with DashHub                                                         |
| Google Nest Hub (2nd gen)                                    | Tested with DashHub, works the same as the first one                                  |
| Google Nest Hub Max                                          | Shows web pages with touch, reported by others. Not tested here                       |
| Lenovo Smart Display 7 and 10                                | Touch works on cast pages, reported by Home Assistant users. Not tested here          |
| Lenovo Smart Display 8, JBL Link View, LG XBOOM AI ThinQ WK9 | Google Assistant displays built on the same platform. Nobody has reported a test yet. |

**Google Cast devices without touch.** The page shows, and you watch it: a clock, your music, notifications, agent sessions. Use the PC or another screen for the buttons. This covers the Chromecast with a screen attached, Chromecast with Google TV, Google TV Streamer, and TVs with Chromecast built in (Google TV and Android TV sets from Sony, TCL, Philips and others). Speakers such as the Nest Mini, Nest Audio and Google Home have no screen and can't show anything.

**Any recent browser.** DashHub needs Chrome or Edge 95 or newer (late 2021), Firefox 121 or newer, or Safari 17 or newer. An older tablet that can't update its browser shows a message saying so after a few seconds. Open the address that DashHub shows (`http://<PC address>:<port>/`) in Chrome, Firefox, Safari or Edge on a tablet, a phone, an old laptop or a Raspberry Pi with a touch screen in kiosk mode. You pick which devices may do that, and whether they can only view or also control (see [Privacy and security](PRIVACY.md)).

**Android companion.** On an Android phone or tablet, the optional [DashHub Companion](ANDROID.md) adds full screen, display brightness and standby. Connect over Wi-Fi, or use ADB for a wired panel. A browser still works.

**Amazon Echo Show.** An Echo Show with the Amazon Silk browser opens the same page. Start DashHub on the PC, connect the Echo Show to the same local network, then open the address DashHub shows in Silk and allow the Echo Show in **Access**. You don't need Google Cast, an Alexa skill or Home Assistant, and nothing changes on the Echo. It works like any other browser: there's no native integration, and it hasn't been tested on every model. Silk can go back to the Echo's home screen after a while without use or after a restart, so you may have to open the page again.

A Nest Hub sometimes drops a cast after a while. DashHub notices and puts the page back by itself, waiting a little longer after each failure (up to two minutes). **Settings → Connection** shows where it's stuck: the device doesn't answer, the cast was refused, or the page shows but hasn't connected. When something's wrong it also shows a QR code of the page address, to open it in a browser instead. The QR code holds only the address: the device still has to be allowed in **Access**, and DashHub never opens access by itself. The Lenovo Smart Clock can't show cast web pages.

If your router gives a Nest Hub or another Cast device a new address, DashHub recognizes it by its Cast identifier, finds it again and keeps its settings. This can take a minute or two, and DashHub then searches again every ten minutes. It never casts to another device that took the old address, unless you choose **Cast again** and the first device is nowhere on the network.

When the PC sleeps or can't be reached, the screen switches to a dim clock. In **Settings → Appearance** you pick what goes with the time: the date, the weather and the next hours. While the PC is off, the screen gets the weather from Open-Meteo itself, so it stays current.

## The navigation bar

The bar switches pages. In **Settings → Appearance** you choose when it shows, on every kind of screen:

- **Automatic:** visible on a tablet or a PC, hidden on a phone.
- **Always visible.**
- **On a swipe:** the pages take the whole screen. Swipe from the edge, with a finger or the mouse, to bring the bar back.
- **With a button:** the pages take the whole screen and a small button at the edge brings the bar back, without any gesture.

You also choose its side (left, right, top or bottom), a full or a slim style, and dots that show which page is open. The dots sit with the bar, or on the edge you pick under **Dots position**.

**Change pages** sets the direction: swipe sideways, or up and down. When you choose one, dots without a position of their own move to the edge that matches it. On a phone, a long page or a list scrolls first, and the next swipe changes the page.

Tapping the dots brings a hidden bar back too, which helps on a device that keeps edge swipes for itself, such as a Nest Hub or an Android phone.

A theme can set all of this. A setting in **Appearance** goes before the theme, a profile's own setting goes before Appearance, and a screen's own setting goes before everything.

## Install as an app

On a phone or a tablet you can add DashHub to the home screen. It then gets the DashHub icon and the dark background while it loads, and opens on the profile or pages its address names (`?profile=` or `?pages=`).

- **iPhone and iPad (Safari):** Share, then **Add to Home Screen**. The icon opens DashHub without Safari's address bar, in landscape or portrait.
- **Android (Chrome):** menu, then **Add to home screen**. DashHub's address starts with `http://` and points at your local network, so Chrome counts the page as not secure and won't install it as a full app. Depending on the Chrome version, the icon opens DashHub full screen or in an ordinary Chrome tab.

Browsers keep two things for secure pages, served over HTTPS or from the PC itself (`localhost`), and `http://<PC address>` isn't one:

- **Keeping the screen on.** On a secure page DashHub asks the browser to keep the screen on while it shows, on a touch screen or when opened from its icon. Over `http://` the screen follows its own sleep timer. On Android, **Developer options → Stay awake** keeps it on while the device charges. On an iPad, set **Display & Brightness → Auto-Lock** to Never.
- **The offline page.** If you open DashHub from its icon while the PC is off, the browser shows its own error page. Open it again once the PC is on. A page that is already open handles it by itself: it shows **PC not reachable**, then the dim clock (see above). On a secure page, DashHub also has a page of its own for that case: the time, **PC not reachable**, and a new try every 10 seconds until the PC answers.

The icon, the manifest and the offline page follow the rule of the Hub page: a device that isn't allowed in **Access** gets none of them.

## Backup address for a screen

If the dashboard stays open while its host goes offline, it can switch to a second DashHub on the
same network. This also applies to the dashboard inside an active Cast session.

1. Open **Settings → Devices → Network settings** on both installations.
2. In **Backup display address**, enter the other installation's screen address (for example
   `http://192.168.1.20:8770`) and save. Use the actual IP, scheme and port the screen uses on each
   installation. Use two different addresses, and use the same scheme on both for compatibility.
3. Allow the same display on both installations. Keep the display paired to the active Cast sender;
   on the other installation, you can allow the Cast device's IP as a browser
   with the permissions you want without making both installations Cast senders.
4. Open the dashboard once before restarting or shutting down its host.

A reachable backup does not take over while the current dashboard is working. If neither host
responds, the screen stays in standby and retries with a delay. A switch opens the other
installation's dashboard; it does not copy layout, permissions or commands. Nothing is replayed.

The network setting is the default for all paired screens. To override it, open a browser, Cast,
or Wi-Fi Companion screen's settings and set **Backup address for this screen**. Clear that field
to use the default again. If both fields are empty, the screen has no backup. On the backup
installation, the same screen's effective address must point back to the original installation.

This needs an already loaded screen. It does not start a Cast session that has ended or open a
browser tab that has been closed. Browser and Cast security policies still apply: an HTTPS page
cannot probe an HTTP backup, and the endpoints need to be reachable from the screen itself.
This is separate from the server's fallback between linked PCs' pages.
