---
title: Game state
description: Show your match in Counter-Strike 2, Dota 2 or League of Legends.
order: 460
---

# Game state

Shows what happens in your match while you play Counter-Strike 2, Dota 2 or League of Legends on this PC.

1. Open **Game** in **Editor → Extensions** and turn on **Game state**.
2. Add the **Game state** widget and tap it on the PC. For Counter-Strike 2 and Dota 2, tap **Set up**: DashHub writes a small file named `gamestate_integration_dashhub.cfg` in the game's `cfg` folder (`cfg/gamestate_integration` for Dota 2), which it finds through your Steam libraries. It never replaces a file it didn't write. If the game isn't found, the same screen shows the file's text to save there yourself.
3. For Dota 2, add `-gamestateintegration` to its launch options in Steam. Restart the game.
   League of Legends needs no setup: during a match, DashHub reads the game's own data at `127.0.0.1:2999`. Nothing leaves the PC for any of the three games.
   The values are in the `gamestate` state, for the **Value**, **Gauge** and **Stat** widgets and for automations: `game`, `live`, `health`, `health_percent`, `armor`, `money` (CS2), `gold` (Dota 2, League), `kills`, `deaths`, `assists`, `kda`, `level`, `alive`, `respawn`, `map`, `phase`, and per game `round_phase`, `bomb`, `weapon`, `ammo` (CS2), `mana`, `last_hits`, `gpm`, `clock` (Dota 2, League). The library also has a health gauge and keys for K/D/A, money and gold.
