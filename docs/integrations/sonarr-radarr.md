---
title: Sonarr and Radarr
description: Follow your series and films, with what comes out soon, what downloads and what is missing.
order: 540
---

# Sonarr and Radarr

Follows your library of series (Sonarr) and films (Radarr): what comes out soon, what is on the way, what was just added and what is missing. You can connect both apps or only one.

1. In Sonarr, open **Settings → General** and copy the **API Key**. Anyone with this key can control the app, so keep it like a password.
2. In **Editor → Extensions → Sonarr and Radarr**, turn it on and pick the address in the list. The list shows the app if DashHub finds it on this PC or on the server you already entered for the other app. Otherwise, type the address you open in your browser, like `http://192.168.1.10:8989`, or `http://192.168.1.10/sonarr` if it has something after the port.
3. Paste the key in **Sonarr API key**. Do the same for Radarr, which usually answers on port 7878.
4. Add a widget:
    - **Coming up** shows the episodes of the next two weeks and the films of the next two months, as posters, a list or a week calendar. A check mark means it's already in your library.
    - **On the way** shows each download with its progress and time left. Stuck ones come first, with the reason. Tap the widget to check again, or to remove a stuck download and let the app look for another one.
    - **Recently added** shows the latest episodes and films in your library.
    - **Missing** counts what you follow and don't have yet. Tap it to search for one title or for everything.
    - **Library health** shows the warnings of both apps, and can refresh your library.

Turn on **Banner when something is added** to be told when an episode or a film reaches your library. Buttons and automations can also search for a missing title, search for everything missing or refresh the apps, and a value widget or an automation can use `arr.queue`, `arr.stuck`, `arr.missing`, `arr.warnings` or `arr.out_today`.

A few things to know:

- The app only looks at its downloads once a minute, so the progress moves in steps.
- DashHub reads the queue every 30 seconds and the other lists every 10 minutes, or as soon as something is added.
- Radarr counts films that aren't out yet as missing. They come last in the list, marked **Not out yet**.
- After you remove a stuck download, the app only searches for another one if **Redownload Failed** is on in its **Settings → Download Clients**.
- If your server uses a certificate you made yourself, turn on **Accept a self-signed certificate** under **Advanced options**.

DashHub only talks to your own Sonarr and Radarr, and the keys stay on this PC. Posters go through DashHub, so screens never see the address or the keys. View-only screens don't see the reasons and warnings, which can name folders.
