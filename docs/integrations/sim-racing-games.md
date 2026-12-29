---
title: Sim racing games and their setup
description: How to set up each racing game, what DashHub changes in it, and what each game shares.
order: 480
---

# Sim racing games and their setup

## Games and their setup

On Windows, **Turn on** under **Games on this PC** does the setup below for you in Competizione, F1, DiRT Rally 2.0 and BeamNG.drive. Close the game first.

| Game                                         | What to do                                                                                                                                                                                                                                                        |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Assetto Corsa                                | Nothing for your own car. To see the other cars, press **Install** under **Games on this PC**, then restart the game.                                                                                                                                             |
| Assetto Corsa EVO, Assetto Corsa Rally       | Nothing to set.                                                                                                                                                                                                                                                   |
| Assetto Corsa Competizione                   | Nothing for your own car. To see the other cars, open `Documents\Assetto Corsa Competizione\Config\broadcasting.json`, set `updListenerPort` to `9000` (the name is spelled that way), keep the connection password of the file as it is, and restart ACC.        |
| iRacing                                      | Nothing to set.                                                                                                                                                                                                                                                   |
| Le Mans Ultimate                             | In **Settings → Gameplay**, turn **Enable Plugins** on.                                                                                                                                                                                                           |
| RaceRoom                                     | Nothing to set.                                                                                                                                                                                                                                                   |
| Automobilista 2, Project CARS 2              | In **Options → System**, set **Shared Memory** to **Project CARS 2**.                                                                                                                                                                                             |
| F1 23, F1 24, F1 25 and its 2026 season pack | In **Game Options → Settings → Telemetry Settings**, turn **UDP Telemetry** on and **UDP Broadcast Mode** off. Enter `127.0.0.1` as the **UDP IP Address** and `20777` as the **UDP Port**, set **UDP Send Rate** to 60 Hz and **UDP Format** to the newest year. |
| Forza Motorsport                             | In **Settings → Gameplay & HUD**, under **UDP Race Telemetry**, turn **Data Out** on, enter `127.0.0.1` and `20777`, and set **Data Out Packet Format** to **Dash**.                                                                                              |
| Forza Horizon                                | In **Settings → HUD and Gameplay**, at the bottom, turn **Data Out** on, then enter `127.0.0.1` and `20777`.                                                                                                                                                      |
| DiRT Rally 2.0                               | Close the game, open `Documents\My Games\DiRT Rally 2.0\hardwaresettings\hardware_settings_config.xml`, and make the `udp` line read `enabled="true" extradata="3" ip="127.0.0.1" port="20777"`.                                                                  |
| BeamNG.drive                                 | In **Options → Protocols**, turn on the **OutGauge UDP protocol**, then enter `127.0.0.1` and `20777`.                                                                                                                                                            |

F1, Forza, DiRT Rally 2.0 and BeamNG.drive send their data to an address, so they can run on another machine. The other games only share it inside the Windows PC they run on, so DashHub has to run there too.

**The game runs on a console or another PC?** Set **The game runs on** to **A console or another PC**, and enter this PC's address in the game instead of `127.0.0.1`. The setup screen of the widget shows it. Your firewall may ask you to let DashHub receive data.

**You also use SimHub?** The games that need no address can feed both programs at once. The others (F1, Forza, DiRT Rally 2.0 and BeamNG.drive) send to one port, which only one program can listen on. For F1, DiRT Rally 2.0 and BeamNG.drive, press **Share** under **Games on this PC**: the game then sends to DashHub, which passes everything on to the port SimHub listens on, even with no screen on. If both used the same port, DashHub moves to another one by itself, and a game you set by hand must then send to that new port. Keep DashHub running while you play, and decline if SimHub offers to change the game's settings. **Stop sharing** sends the game back to SimHub.

For Forza, or if you prefer SimHub to receive the data first, add DashHub's **Telemetry port** as a target in [SimHub's UDP forwarding](https://github.com/SHWotever/SimHub/wiki/Sharing-UDP-data-with-other-applications). The two programs need different ports. You can also let DashHub listen and enter SimHub's port in **Also send it to port**, under **Advanced options**.

## What DashHub changes in your games

DashHub writes nothing in a game until you press its button, and it asks you to close a game that rewrites its settings when it closes.

- **Assetto Corsa:** the game only shares your own car. DashHub adds a small Lua app in `apps\lua\DashHub` that shares the position, name and lap times of every car with DashHub on this PC. It needs [Custom Shaders Patch](https://acstuff.club/patch/). DashHub looks for the game in your Steam libraries, and the folder button lets you choose it yourself. **Remove** deletes the app.
- **Competizione, F1, DiRT Rally 2.0 and BeamNG.drive:** DashHub changes the few values listed above in the game's settings file. The file as it was stays next to it, with `.dashhub-backup` at the end of its name. If the game already sends its data to another program on this PC, DashHub offers to share it. If it sends to another device, DashHub says so before you replace it.

Forza, Le Mans Ultimate and Automobilista 2 are set up in their own menus.

## What each game shares

DashHub leaves out what a game doesn't send, and it clears the live values when you pause or watch a replay. Your lap times and your fuel use stay if you're back within half an hour.

| Game                            | Car                                | Track                                                | Other cars                  | Tyres                                                                     |
| ------------------------------- | ---------------------------------- | ---------------------------------------------------- | --------------------------- | ------------------------------------------------------------------------- |
| Assetto Corsa                   | name, class                        | name, layout, map from the game's files              | yes, with the DashHub app   | temperatures in three places, pressures, wear                             |
| Assetto Corsa Competizione      | name, class                        | name                                                 | yes, with the setting above | temperature, pressures, brakes                                            |
| Assetto Corsa EVO               | name, class                        | name, layout                                         | positions on track only     | temperatures in three places, pressures, brakes                           |
| Assetto Corsa Rally             | name                               | name                                                 | no                          | temperature, pressures, brakes                                            |
| iRacing                         | name, class                        | name, layout                                         | yes                         | only as they were at your last stop                                       |
| Le Mans Ultimate                | name, class                        | name                                                 | yes                         | temperatures in three places, pressures, wear, brakes                     |
| RaceRoom                        | a number                           | name, layout                                         | yes                         | temperatures in three places, pressures, wear, brakes                     |
| Automobilista 2, Project CARS 2 | name, class                        | name, layout                                         | yes                         | temperature, pressures, wear, brakes, and three places in Automobilista 2 |
| F1 23 to F1 25                  | team, class                        | name                                                 | yes                         | core and surface temperatures, pressures, wear, brakes                    |
| Forza                           | a number, and the class in Horizon | a number in Motorsport                               | no                          | temperature, and wear in Motorsport                                       |
| DiRT Rally 2.0                  | a mark made of its revs and gears  | a mark made of the length and the start of the stage | no                          | brakes                                                                    |
| BeamNG.drive                    | no                                 | no                                                   | no                          | no                                                                        |
