---
title: Plex
description: Show and control what plays on your Plex Media Server.
order: 520
---

# Plex

Shows what plays on your Plex Media Server, with its artwork, a progress bar and play/pause, next, previous and seek for the players that allow it.

1. Find your Plex token: in Plex Web, open any movie or song, pick **Get Info**, then **View XML**. The address of the page that opens ends with `X-Plex-Token=`, followed by the token.
2. In **Editor → Extensions → Plex**, turn it on, enter the server address (like `http://192.168.1.10:32400`) and the token, then save.
3. Add the **Plex player** widget. Leave its player empty to follow whatever plays, or pick one.

The buttons go through your server to the player, so they only work on players that turn on **Advertise as player** in their Plex settings and are on the same network as the server, like Plexamp or Plex for Android TV. Players that don't, such as Plex Web, still show what they play. The token stays on this PC and only goes to your server, and screens never see it.
