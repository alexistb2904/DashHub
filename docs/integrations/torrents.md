---
title: qBittorrent and Transmission
description: Follow and control the downloads of qBittorrent or Transmission.
order: 550
---

# qBittorrent and Transmission

Shows what your download client is doing, on your PC or NAS: total speed, time left, the progress of each download, what just finished and the free disk space. Pause everything or one torrent, slow it all down during a call or a game, add a magnet link, and get a banner when a download ends.

1. Turn on remote access in your client:
    - **qBittorrent**: open **Tools → Options → WebUI** and tick **Web User Interface (Remote control)**. Note the port (8080 unless you changed it) and set a user name and password. With qBittorrent 5.2 or later, you can also click **Generate API key** under **Authentication** and copy the key.
    - **Transmission**: open **Preferences → Remote** and tick **Allow remote access**. The port is 9091 unless you changed it. If you set a user name and password there, note them. From another PC, also allow the address of the PC DashHub runs on.
2. In **Editor → Extensions → Downloads (qBittorrent and Transmission)**, turn it on and pick your **Download client**.
3. Open the **Address** list. A client running on the same computer as DashHub is already in it. For a NAS or another PC, type the address you open its web page at, like `http://192.168.1.20:8080`.
4. Paste the **API key**, or enter the **User name** and **Password**. Leave them all empty if the web page opens without asking.
5. Add the **Downloads** widget. On a large tile, each download is a bar that fills up, with **Pause all** and **Slow mode** below. On a small tile, the whole tile fills up. Tap it for the full list, where you can pause or remove one torrent and paste a magnet link.

There are also four actions for buttons and automations:

- **Pause or resume downloads**, for all of them or the torrent you pick. Finished torrents keep sharing.
- **Slow mode** turns on the alternative speed limits set in your client. Transmission calls this turtle mode.
- **Add a magnet link**.
- **Remove a torrent** keeps the files on the disk, unless you turn on **Also delete the files**.

By default, the banner at the end of a download appears while a page or an automation uses the extension. Set **Tell me when a download ends** to **Always** to get it without a widget. A banner needs a screen that is connected.

qBittorrent and Transmission can lock out a computer that sends too many wrong passwords. DashHub tries a refused password once, then waits until you change the password or another setting. If qBittorrent says you are banned, wait an hour or restart it.

The password and the key stay on this PC and only go to your client. Names of downloads are hidden on view-only screens. If your client is outside your home, use an address that starts with `https`. If your own client has a certificate that browsers warn about, turn on **Accept a self-signed certificate** under **Advanced options**. DashHub shows up to 40 downloads and the 12 latest finished ones, works with qBittorrent 4.1 or later and Transmission 3.00 or later, and only adds magnet links, not `.torrent` files.
