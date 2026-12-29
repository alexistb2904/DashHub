---
title: Stream Deck, MIDI, HDMI-CEC and Docker on the server
description: Give the server's container access to USB devices, MIDI, HDMI-CEC and Docker.
order: 140
---

# Stream Deck, MIDI, HDMI-CEC and Docker on the server

## Stream Deck on the server

A Stream Deck plugged into the server stays on day and night and works like on a PC once the Stream Deck extension is on. In Docker, pass the USB device and allow the container's user to open it:

```yaml
    devices:
      - /dev/bus/usb:/dev/bus/usb
    group_add:
      - plugdev
```

On the host, install `deploy/linux/70-dashhub.rules` in `/etc/udev/rules.d/` and reload udev.

## MIDI and HDMI-CEC on the server

A MIDI device plugged into the server needs the sound devices of the host, and the group that owns them (usually `audio`):

```yaml
    devices:
      - /dev/snd:/dev/snd
    group_add:
      - audio
```

The HDMI-CEC part of the universal remote needs the `cec-client` program, which the image doesn't include. Use a native install for that one, with the `cec-utils` package. The other devices of the universal remote only need the network.

## Docker containers on the server

The Docker extension can show and restart the host's containers. The server's container needs the Docker socket for that, and mounting it read-only doesn't make Docker read-only. [Apps and devices](../integrations/docker.md#dashhub-server-in-docker) shows how to give it access, and how a socket proxy limits it.
