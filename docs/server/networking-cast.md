---
title: Docker networking and Cast
description: Why Cast needs host networking in Docker, and what to do on a bridge network.
order: 130
---

# Docker networking and Cast

Cast needs two things from the network:

1. **Discovery.** Chromecasts and Nest Hubs announce themselves with mDNS (multicast on 224.0.0.251, UDP 5353). A container on Docker's default bridge network doesn't see this multicast traffic, so mDNS finds no TV there.
2. **A reachable address.** The TV opens the dashboard at the server's address. That address must be one the TV can reach, not the container's internal 172.17.x.x address.

With `network_mode: host`, both work with no extra setting. Host networking exposes both ports on the host's interfaces, so keep them private with your firewall.

Without host networking, use [compose.bridge.yaml](https://raw.githubusercontent.com/alexistb2904/DashHub/main/deploy/docker/compose.bridge.yaml):

- Publish both ports with the same numbers on both sides (`8770:8770` and `8771:8771`).
- Set `DASHHUB_ADDRESS` to the host's address on your network, so screens, PCs and the certificate use it.
- Browsers, phones, the Android app, the editor and linked PCs all work.
- Cast discovery by mDNS doesn't work. The editor also looks for Cast devices at every address in the /24 around `DASHHUB_ADDRESS`, so it still finds the TVs on that network. It only does so for a home address (10.x, 172.16.x to 172.31.x, 192.168.x), not for a Tailscale one. A macvlan network gives the container its own address on your LAN and brings mDNS back.

On a bridge, a device on your LAN usually keeps its own address as seen by DashHub. Requests sent from the Docker host itself appear to come from the bridge gateway. When every device appears at the gateway, see [VPS and Coolify](vps-coolify.md).
