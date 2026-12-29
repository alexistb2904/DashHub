---
title: Games and Steam
description: List the games installed on this PC, start them in one tap and see your Steam friends.
order: 440
---

# Games and Steam

Lists the games installed on this PC and starts them in one tap: Steam's, the non-Steam games added to Steam, those of Epic Games, GOG, Xbox, Heroic, Lutris, the Riot Client, Battle.net, the EA app, Ubisoft Connect, Amazon Games, itch.io and Rockstar Games, and any program you add yourself. With a Steam key, it also shows which friends are online and what they play.

In **Editor → Extensions**, **Game** holds the library, and each launcher is an extension of its own: **Steam**, **Epic Games**, **GOG**, **Xbox**, **Heroic**, **Lutris**, **Riot Client**, **Battle.net**, **EA app**, **Ubisoft Connect**, **Amazon Games**, **itch.io** and **Rockstar Games**. While a launcher is on, its games are in the library. Turn it off to leave them out. GOG and the Riot Client are listed on Windows and macOS. Xbox (PC Game Pass and the Microsoft Store), Battle.net, the EA app, Ubisoft Connect, Amazon Games and Rockstar Games are on Windows only, and Lutris on Linux only. itch.io is read on every system. Epic Games is read on Windows and macOS, and also on Linux with Epic's rebuilt launcher. Heroic (its Epic, GOG and added games) is read on every system.

1. Turn on **Game** and the launchers you use. DashHub finds Steam by itself (if it doesn't, set **Steam folder** under **Advanced options** in Steam's settings).
2. Add the **Game library** widget, or a ready-made button for a recently played game. The widget shows 12 games at first, the last played ones first. Raise **Games shown** to see up to 60.
    - **Launcher** keeps the games of one launcher. Each launcher also has its own tab in the widget library, with a library that holds only its games.
    - **Show the games added to Steam**, in Steam's settings, covers the non-Steam games you added to Steam.
    - Both Epic launchers work, the classic one and the one Epic rebuilt in 2026. Covers come from the launcher's files when it keeps one: the art you set in Steam for a non-Steam game, the cover Epic's rebuilt launcher already downloaded, the logo of an Xbox game, Lutris's cover. The others get theirs online, as the end of this page explains. A game with no cover shows its icon or its name.
    - **Use my libraries** shows only the libraries you pick. **Manage libraries** opens a window where you make them: give each a name, pick the launchers whose games it holds, add programs (an app of this PC, a file you browse to, or a link that starts a game in its launcher, such as one from Battle.net or the EA app) with a cover you upload, and hide the games you don't want. One widget can hold Steam, Epic and a few programs, another only your programs.
3. The **Dock** widget, in **Essentials**, holds your programs and opens them. It shows those of the libraries you pick, or of every library, in the order you gave them. Set **Layout** to **Dock** for a single row of icons, like the bar at the bottom of a computer screen, and turn **Show names** off to keep only the icons.
4. To change how a game looks, click its pencil in **Manage libraries**, or **Edit games** in **Game**'s settings.
    - Give it another name, your own cover, wide picture, logo and icon, a description, tags, a star rating and a note. The arrow next to a field puts it back to automatic.
    - If DashHub took the game for another one, pick the right one under **Steam game**: search by name, paste a Steam store link, or say it isn't on Steam.
    - Your rating and your note show on the game's page, on every screen that can see your games.
    - For games no store sells, you can add a free **SteamGridDB API key** under **Advanced options** in **Game**'s settings to get covers from there.
5. For friends:
    1. Open steamcommunity.com/dev/apikey, type `localhost` as the domain name, agree to the terms and click **Register**. Copy the key into DashHub.
    2. In Steam's settings in DashHub, enter your Steam profile link (or your custom name) in **Your Steam account**.
    3. In Steam, set your friends list to **Public** in your profile's privacy settings.
    4. Add the **Steam friends** widget.

Your library is read from this PC. Only the editor on this PC can see a program's path or change a library. With a key, DashHub asks Steam about once a minute, while a Steam widget is on screen, for your friends and what they play. With **Banner when a friend starts a game** on, it keeps asking even when no widget shows your friends. Covers and game pages missing on this PC come from the stores of Steam, GOG, Epic Games or Microsoft, and the text from Wikipedia when no store has one. DashHub asks them only while **Get missing covers and game details online** is on in **Game**'s settings, as it is at first, and they see which game is asked for. A game from Epic, GOG, Xbox, Heroic, Lutris or one you added gets a page like Steam's, with its cover, description and screenshots, and Steam's store, searched by name, fills in what the game's own store leaves out. What they send is kept on this PC, so the pages still show offline. Epic's descriptions come first from the catalog Epic's launcher or Heroic keeps on this PC. If you rename a game, the new name is the one searched, and SteamGridDB is asked only with your key.
