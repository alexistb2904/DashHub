# DashHub Server

These pages explain how to install and use DashHub Server. Start with [How DashHub Server works](server/overview.md).

- [Start DashHub Server in 10 minutes](server/quick-start.md): run DashHub Server on a Raspberry Pi, a NAS or a Linux machine with Docker.
- [Démarrage rapide du serveur](server/quick-start-fr.md): lancer DashHub Server avec Docker, ouvrir l'éditeur et lier un PC.
- [VPS and Coolify](server/vps-coolify.md): run DashHub Server on a remote server, with or without Coolify.
- [Link a PC](server/link-a-pc.md): link a PC to the server, and edit the server's pages from that PC.
- [Screens of a linked PC and the relay](server/screens-and-relay.md): choose which pages the screens of a linked PC show, and how they reach the server.
- [Which computer a page acts on](server/which-computer.md): how DashHub picks the computer a button controls when a server and several PCs are linked.
- [Move your pages to the server](server/move-pages.md): send your pages, extension settings and automations from a PC to the server.
- [Rights between the server and each PC](server/rights.md): what the server lets each PC do, and what each PC lets the server do.
- [Server security and password](server/security.md): how the server protects its editor, and how to reset a forgotten password.
- [Devices](server/devices.md): see and set every screen of the server and of its linked PCs in one list.
- [Server settings](server/settings.md): the environment variables and ports of DashHub Server.
- [Docker networking and Cast](server/networking-cast.md): why Cast needs host networking in Docker, and what to do on a bridge network.
- [Stream Deck, MIDI, HDMI-CEC and Docker on the server](server/hardware.md): give the server's container access to USB devices, MIDI, HDMI-CEC and Docker.
- [Install the server without Docker](server/without-docker.md): run DashHub Server from a checkout with systemd.
- [Update the server](server/update.md): update DashHub Server with Docker, Coolify or systemd.
- [Move to the new folders](server/migrate-folders.md): update a source checkout, a systemd server or a fork from the folders of DashHub 0.5.6 to the new ones.

## Update

See [Update the server](server/update.md). A server installed without Docker before the folders moved needs one more command, once: `sudo python3 tools/migrate.py --apply`. [Move to the new folders](server/migrate-folders.md) explains it.
