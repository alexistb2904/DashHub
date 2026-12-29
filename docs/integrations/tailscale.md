---
title: Tailscale
description: See which devices of your tailnet are online.
order: 630
---

# Tailscale

Lists the devices of your tailnet, which are online, and when the others were last seen.

1. Turn on **Tailscale** in **Editor → Extensions**.
2. Pick where DashHub reads the devices:
    - **Tailscale on this machine** needs nothing else. DashHub asks the Tailscale client running on the same machine, through its local socket, and nothing leaves the machine. It works with Tailscale on Linux and Windows, and on a Mac with the open source `tailscaled` (Homebrew). The Mac app from the App Store or from Tailscale's site doesn't open this socket to other apps: use the API there.
    - **Tailscale API** works anywhere. In the Tailscale admin console, open **Settings → Keys**, generate an **API access token** and paste it. DashHub then asks `api.tailscale.com` once a minute. The token expires after 90 days at most, so set a reminder to replace it.
3. Add the **Tailscale devices** widget.

View-only screens see the devices but not their Tailscale addresses. For a DashHub Server in Docker, mount the host's socket and point **Tailscale socket** (under the advanced settings) at it, for example `- /var/run/tailscale/tailscaled.sock:/var/run/tailscale/tailscaled.sock`.
