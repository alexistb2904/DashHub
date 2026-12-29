---
title: Import and export format
description: The JSON file of an exported profile, and what an import does with it.
order: 180
---

# Import and export format

An exported profile is a JSON file:

```json
{
  "format": "dashhub.profile", "version": 1, "exported": "2026-12-04T10:00:00",
  "profile": { "name": "Stream", "icon": "video", "apps": ["obs64.exe"] },
  "pages": [],
  "sequences": [],
  "automations": [],
  "requires": ["obs"]
}
```

- `automations` and `sequences` hold what is attached to the profile (`profile.automations` and `profile.sequences` list their ids), plus the sequences the pages and automations call, followed through calls inside them. **Export every page** takes them all.
- `requires` lists the extensions its widgets, sliders, actions and automation conditions use, and the ones its Custom HTML widgets declare. Built-in ones are left out.

The export is strict and doesn't rely on a list of names:

- Vision automations and the screen addresses are left out.
- Settings fields of kind `secret` are left out.
- For an API request, the URL keeps its host and the plain lowercase words of its path (version numbers and `{vars}` references too). It loses credentials, the fragment, every query value and any other path part, since a token can sit in the path. A URL that can't be cleaned becomes `https://reconfigure.invalid`.
- Header values, the body and scripts are emptied or dropped.
- For an action, only the fields the action declares are kept, and its free text (`text`, `command`, scripts and so on) is dropped.
- The title and body of a message shown on a screen or on the PC, and the text of `tell`, are kept unless they hold an address or a long code.

Anything dropped is listed in the item's `todo` array, for example `"todo": ["url", "headers"]`. The source profile isn't modified.

`POST /api/admin/import/preview` reads a file without changing anything, and `POST /api/admin/import` adds it. Both accept this format and a whole `deck.json` from an older version, and refuse a newer `version`. Import never runs anything. It gives every page, widget, sequence, automation and profile a new id, and follows the references between them, so nothing in your deck gets replaced, and it marks with `"off": true, "review": true`:

- the actions in `SENSITIVE` (`apps/server/dashhub/dashboard/profiles.py`), such as `windows.command`, `windows.open`, `windows.lock`, `keyboard.text`, `keyboard.hotkey`, `twitch.chat` or `docker.power`
- every action of the extensions in `SENSITIVE_PLUGINS` (same file: `homeassistant`, `googlehome` and `mqtt`), since a lock or an alarm can hide behind them
- actions from extensions this PC doesn't have

A widget that holds one of these actions or controls is marked `"review": true` too. A file can hold at most 30 pages, 400 widgets, 100 automations and 50 API requests.

Imported API requests arrive with `"enabled": false, "review": true`, and so do automations. With `?automations=1`, `POST /api/admin/import` turns on the automations that only show messages, change page or profile, set variables, play a sound, set a timer, the brightness or the volume, or play, pause and skip the music. Any other action holds the automation until it is approved, even inside a sequence or an automation it starts. So do a sound from a web address and a `flow.stop_automation` that names no automation. One that the file has with `"enabled": false` stays off. Turning one on in the editor clears `review`. An action or API request that has a `todo` list is always marked for review, and the editor asks for the missing values before it can be turned on.
