---
title: Import and export
description: Save a profile to a file, share it, import one, or let your own AI build one.
order: 70
---

# Import and export

## Export a profile

1. Open **Editor → Profiles** and select the profile.
2. Open **More options** (the three dots next to its name) and click **Export**. DashHub saves a JSON file with its pages, its automations and its sequences, plus the sequences and automations they use.

**Export every page** saves all your pages. Your own pages and profiles don't change.

The layout and the plain settings stay in the file. Everything that could hold a secret is left out, and shows up on import as a field to fill in again:

- header values and request bodies
- address parameters, and any odd-looking part of an address
- the text of typed texts, commands and scripts
- Vision automations, which are not exported at all

The names of your buttons and the messages your automations show stay in the file, unless a message holds an address or a long code. Read them before you share it.

## Import a profile

1. In **Editor → Profiles**, click **Import** and choose a profile file, or a `deck.json` from an older DashHub.
2. Check what the file holds: the pages, the extensions you don't have, and the actions DashHub will switch off. If the file has automations, **Turn on this profile's automations** says whether they start right away. It is on at first.
3. Click **Import as a new profile**. The pages arrive next to yours, and nothing runs during the import.
4. Open the profile's settings to approve what is switched off.

These stay off until you approve them:

- actions that run commands, open apps, act on windows, lock, sleep or shut down the PC, type text or press keyboard shortcuts
- API requests, and the action that wakes a device on the network
- any action of Home Assistant, Google Home or MQTT
- actions that post, moderate, restart or delete something in another service, such as a Twitch message, a Docker container or a torrent
- actions from extensions you don't have

An automation starts right away only if all it does is harmless: show a message, change page or profile, set a variable, play a sound, set a timer, the brightness or the volume, or play, pause and skip the music. With any other action, it waits for your approval too. An automation its author had turned off stays off.

On a profile, **Automations and sequences** lists what travels with it, and lets you add or remove some. In the catalogue, a profile with ready-made automations has the same kind of switch.

## Let your own AI build one

1. Click **Let your AI build it**, here or in the first setup. DashHub copies a prompt.
2. Paste it in ChatGPT, Claude, Gemini or another assistant, and say what you want.
3. Paste the answer back in the same window. It is then imported like any profile.

**Let your AI design it**, in the Themes store, does the same for a theme. The guides behind them are [HUB_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/HUB_CREATOR.md) and [THEME_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/THEME_CREATOR.md).

The file itself is described in [Import and export format](../reference/import-export-format.md).
