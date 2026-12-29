---
title: Game servers
description: Show how many people play on your Minecraft Java and Steam game servers.
order: 450
---

# Game servers

Shows how many people play on your Minecraft Java and Steam game servers.

1. Open **Game** in **Editor → Extensions** and turn on **Game servers**.
2. In **Servers to watch**, add one server per line: `mc.example.com`, `Survival | play.example.com:25566`, or `Retakes | 203.0.113.5:27015 | source` for a Steam server (Counter-Strike, Team Fortress, Garry's Mod, Rust, Valheim and other games that answer Steam's server queries). For a Steam server, give the query port, which some games keep apart from the game port.
3. Add the **Game server status** widget, or **Players online** for one button. Tap the widget for each server's details, hold it to check again.
   DashHub asks each server every 30 seconds from your PC while a page or an automation uses this extension, the same way the game's server list does. Give the port when it isn't 25565 for Minecraft or 27015 for Steam: DashHub doesn't follow the SRV records some Minecraft addresses rely on.
