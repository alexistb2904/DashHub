# Hub Creator

Give this file to an AI assistant (ChatGPT, Claude, Gemini or another one) and it can build DashHub pages around how you use your PC. Send it with a message like this one:

> Read this file. From what you know about me, build me a DashHub profile that fits how I use my PC. Ask me a few questions first if you need to.

DashHub can prepare that message for you: click **Let your AI build it** in the first setup, or in **Editor → Profiles**, then paste the answer back in the same window. For the colors and the look, there is a guide of its own: [THEME_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/THEME_CREATOR.md).

The assistant writes a profile file. You can also import it in **Editor → Profiles → Import**. It shows up as a new profile next to yours and replaces nothing. Actions that run commands, open apps or call the network arrive switched off, and you turn each one on yourself once you've checked it.

If the assistant can run commands on your PC (Claude Code, Codex and the like), it can read which extensions you have turned on and import the profile for you.

Everything below is written for the assistant.

---

## For the AI assistant

Your job: produce one DashHub profile file (JSON) that fits this user, then get it imported. Follow these steps in order.

### 1. Learn about the user

Start from what you already know about them and from what their message says about their DashHub. When something below is still missing, **ask before you build**. Put the missing questions in one short message, in their language, with a few examples to choose from:

1. What kind of PC is it (gaming PC, work laptop, shared family PC) and which system does it run?
2. What do you do most on it (work, code, games, streaming, music, video calls, photo or video editing)?
3. Which apps do you use the most? Ask for the music app, the voice chat and the main work app or games by name.
4. What will show DashHub (a phone, a tablet, a Nest Hub, an old Android device, a second PC screen), held upright or on its side, and where will it sit?
5. What annoys you today, or what do you reach for ten times a day? The best buttons come from this answer.

Don't ask what you can read yourself, and don't ask again for something they already said. If they answer "whatever you think is best", choose for them and say what you assumed. Colors and fonts belong to the theme: point to THEME_CREATOR.md when they ask for a look.

Then plan two to five pages around their day, for example a home page, a work page and a stream or game page. Every widget should earn its place: a small screen with fewer, larger items beats a crowded one. On a phone, plan for one or two columns of large items.

If they want more than that, plan several profiles of two to six pages each (work, games, voice chat, music, night), each with the trigger that brings it up at the right time. A file holds one profile, so write one file per profile.

**Think in stacks.** A `stack` puts several widgets in one place and shows the one that matters now. It's what turns a wall of buttons into a page that follows the user: the call controls appear during a call, the player while music plays, the clock the rest of the time. For each large area of a page, ask yourself whether its content is useful all day. If it isn't, use a `first` stack:

| the area shows | while | and otherwise |
| --- | --- | --- |
| `discord.voice` or `meetings.controls` | a call is on (`discord.channel`, `meetings.in_call`) | the calendar or the reminders |
| `media.player` with its lyrics | `media.playing` is true | a clock or the weather |
| `agents.sessions` | `agents.attention` is above 0 | the tasks of the day |
| `obs.status` or `twitch.chat` | `obs.streaming` is true | the scenes or the games |
| `reminders.list` | `reminders.due_count` is above 0 | notes or habits |

Leave it out where it brings nothing. A button the user presses without looking must never move, so keep the mic, the volume and the main keys fixed. One or two stacks on a page are enough, and a page with nothing that changes needs none. Section 7 shows how to write one.

### 2. Find out what this DashHub offers

**If you can run commands on the user's PC**, read the live catalog instead of trusting the lists below:

1. Read the port from `settings.json` in the data folder:
    - Windows: `%APPDATA%\com.dashhub.desktop\settings.json`
    - Linux: `~/.local/share/com.dashhub.desktop/settings.json`
    - macOS: `~/Library/Application Support/com.dashhub.desktop/settings.json`
2. `GET http://127.0.0.1:<port>/api/manifest`. Each entry in `plugins` has `enabled`, and for enabled extensions its `widgets`, `actions` and `controls`, each with its `fields`. Use only those. `status` tells when an extension is on but not set up or not connected: leave its widgets out, or tell the user what is missing.
3. `GET http://127.0.0.1:<port>/api/admin/export` returns the user's current pages as a profile file. Read it to see what they already have, and reuse the exact values it holds (scene names, Discord channels, Home Assistant entities, app paths).
4. `GET http://127.0.0.1:<port>/api/events` streams the live state, one `state` event after another. Read the first few seconds, then close it. Check there that every path you use in a condition exists: a path with a typo never fails, it only stays false.

**If you can't**, use the catalog in section 5 and tell the user which extensions the profile needs. They turn them on in **Editor → Extensions**.

### 3. Write the file

```json
{
  "format": "dashhub.profile",
  "version": 1,
  "profile": { "name": "Evening", "icon": "moon", "apps": [], "trigger": "manual" },
  "pages": [
    { "id": "home", "name": "Home", "icon": "home", "cols": 8, "rows": 5, "widgets": [] }
  ],
  "sequences": []
}
```

- `profile.trigger` says when the profile comes up:
    - `manual`: the user picks it on the screen.
    - `foreground`: while one of `apps` is in front. `apps` are process names such as `obs64.exe`, `code.exe`, `steam.exe`, `spotify`.
    - `fullscreen`: while one of `apps` is in front and fullscreen. `"anyFullscreen": true` takes any fullscreen app, except those in `exclude`.
    - `launch`: when one of `apps` starts.
    - `state`: while `when` is true, such as `"when": { "conds": [{ "path": "games.playing", "op": "true" }], "join": "and" }`. `hold` (seconds, up to 3600) keeps the profile that long after it stops, so a quick look at another window does not switch the screen.
    - `hours`: from `from` to `to`, such as `"from": "22:00", "to": "07:00"`, on the days in `days` (1 is Monday, empty for every day).
- An app in front wins over `state`, and `state` wins over `hours`. Between two profiles of the same kind, the first in the user's list wins. When they already have a profile with the same trigger, say so: theirs keeps coming up until they move the new one above it.
- The navigation bar can be set for this profile. Leave these out to follow the user's own settings: `bar` (show, swipe, button), `side` (left, right, top, bottom), `nav` (full, slim), `dots` (true or false, the page dots), `dotsAt` (left, right, top, bottom) and `swipe` (`x` to change page sideways, `y` to change page up and down). They fit a profile that needs the whole screen, such as a game dashboard with `"bar": "swipe"`.
- `profile.only` (conditions, written like `when`) limits any trigger. `profile.defaultPage` is the id of the page to open on, else the first one.
- At most 30 pages and 400 widgets in one file.
- Ids can be any short text. Import gives every page, widget and sequence a new id, and follows the references between them, so they only need to match inside the file.
- `flow.page` takes the id of a page of the file, `next` or `prev`. `flow.profile_on` and `flow.profile_off` can't name a profile of another file: the user picks it in the editor.
- A profile file can hold automations, in an `automations` list next to `sequences`. [Automations](https://github.com/alexistb2904/DashHub/blob/main/docs/reference/automations.md) describes their format. If you can't read that page, describe the ones you suggest (the trigger, the condition, the actions), and the user builds them in **Editor → Automations and APIs**. On import, the editor turns on the automations that only do harmless things (show messages, change page or profile, set variables, play a sound, set a timer, the brightness or the volume, play, pause and skip the music), unless the user switches off **Turn on this profile's automations**. Those with any other action wait for the user's approval. An import with the `POST` of section 9 leaves them all off.

### 4. The grid

A page is a grid of **16 columns by 10 rows** of half cells (`cols: 8, rows: 5` counts whole buttons). Every widget has a position and a size in half cells:

```json
{ "id": "w1", "type": "clock", "x": 0, "y": 0, "w": 6, "h": 4 }
```

- `x` goes from 0 to 15, `y` from 0 to 9. `x + w` must stay at or below 16, and `y + h` at or below 10.
- A normal button is `w: 2, h: 2`, so a full page holds 8 × 5 of them.
- Widgets must not overlap. Fill the page without holes: a gap looks like a mistake on the screen.
- The sizes in the catalog are the defaults. Most widgets look better larger (a player at 8 × 4 or 10 × 4, a clock at 6 × 4).

A layout that works on a Nest Hub (1024 × 600):

```
x: 0           6                16
y:0 [ clock 6×4 ][ media.player 10×4  ]
y:4 [ weather 6×2][ btn ][ btn ][ btn ][ btn ][ btn ]
y:6 [ rings 5×4 ][slider 2×4][ btn 4×2 ][ btn 2×2 ][ btn 3×2 ]
y:8 [           ][          ][ btn 4×2 ][ btn 2×2 ][ btn 3×2 ]
```

### 5. Widget catalog

**Core widgets** (always there):

| type | default size | main fields |
| --- | --- | --- |
| `button` | 2 × 2 | `label`, `labels` (up to 4 texts, each `text`, `pos`, `size`, `color`), `icon`, `iconOn`, `iconSize` (s, m, l, fill), `iconFit` (cover or contain, for a fill image), `bgOn`, `textColorOn`, `iconColorOn` (colors while on), `actions`, `holdActions`, `holdTime` (0.3 to 3 seconds), `doubleActions`, `holdSlider` (a control to drag after a long press, see section 6), `confirm`, `holdConfirm`, `doubleConfirm` (none, tap, pin), `rules`, `cycle` |
| `slider` | 2 × 6 | `control` (see section 6), `label`, `icon`, `design` (fill, glass, rail, seg, knob), `direction` (auto, v, h), `showValue`, `swipePages` (vertical only, default true: a sideways swipe changes page instead of moving the slider) |
| `stack` | 4 × 4 | `mode` (swipe, rotate, first), `every` (seconds, for rotate), `children` (see section 7) |
| `clock` | 4 × 2 | `design` (digital, analog, hour, words, binary), `zone` (an IANA time zone such as `Asia/Tokyo`, empty for local time), `label`, `seconds`, `date`, `hours` (24, 12, empty for the general setting) |
| `worldclock` | 4 × 4 | `zones` (a list of IANA time zones), `hours` (24, 12) |
| `timer` | 4 × 2 | `label`, `mode` (down, up, date), `minutes`, `until` (for date), `startSound`, `sound` |
| `pomodoro` | 4 × 2 | `work`, `rest`, `long` (minutes), `rounds`, `sound` |
| `value` | 2 × 2 | `label`, `icon`, `text` (with variables, `{system.cpu} %`), `fit` |
| `gauge` | 4 × 2 | `label`, `path`, `min`, `max`, `unit`, `alert`, `design` (bar, dial, blocks, tank), `steps` |
| `graph` | 4 × 2 | `label`, `path`, `also` (up to 7 more paths), `names`, `period` (empty for live, or 1h, 6h, 24h, 7d, 30d), `max` (0 fits the values), `unit`, and the look of a line |
| `goal` | 4 × 2 | `label`, `icon`, `path`, `goal`, `format`, `unit` |
| `stat` | 4 × 2 | `label`, `icon`, `path`, `format` (compact, full, percent, duration), `unit`, `compare` (a path), `invert`, `trend` (the path of a list), `trendKey`, `period` (1h to 30d, draws what the PC kept of `path`), `steps`, `paint` (text, or background for the whole tile) |
| `linechart` | 8 × 4 | `label`, `icon`, `path` (a list), `labelKey`, `valueKey`, `names`, `format`, `unit`, and the look of a line |
| `barchart` | 6 × 4 | `label`, `icon`, `path` (a list), `labelKey`, `valueKey` (several, separated by commas), `names`, `stack`, `grid`, `max`, `format`, `unit`, `palette`, `colors`, `steps` |
| `piechart` | 6 × 4 | `label`, `path` (a list), `labelKey`, `valueKey`, `max`, `donut`, `legend` (empty for the share, value, both, none), `format`, `palette`, `colors` |
| `ranking`, `funnel` | 4 × 4 | `label`, `path` (a list), `labelKey`, `valueKey`, `max`, `share`, `format`, `unit`, `palette`, `colors`, `steps` |
| `heatmap` | 8 × 3 | `label`, `icon`, `path` (a list), `labelKey` (the date), `valueKey`, `weeks`, `format`, `unit` |
| `table` | 6 × 4 | `label`, `icon`, `path` (a list), `columns` (a list of `key`, `title`), `header`, `max`, `cells` (empty for colored text, fill, bars), `colors`, `steps` |
| `statusgrid` | 6 × 3 | `label`, `icon`, `path` (a list), `labelKey`, `valueKey`, `max`, `format`, `unit`, `palette`, `colors`, `steps`, `paint` (empty for the whole cell, or text) |
| `timeline` | 8 × 3 | `label`, `icon`, `paths` (on or off, or a name), `names`, `period` (1h to 30d), `palette`, `colors`, `steps` |
| `rings` | 4 × 2 | `metrics` (list of cpu, ram, gpu, vram, disk, net, swap), `design` (lines, large, ring, card) |
| `text` | 4 × 2 | `text`, `size` (s, m, l), `align` (left, center) |
| `web` | 6 × 4 | `url`, `zoom`, `reload` (minutes), `interactive` |
| `html` | 4 × 4 | `html`, `paths` (the readings it uses), `transparent`. How to write one: [docs/ai/custom-html-widget.md](https://github.com/alexistb2904/DashHub/blob/main/docs/ai/custom-html-widget.md) |
| `gallery` | 4 × 4 | `source` (photos, folder), `photos` (a list of photo names), `folder`, `design` (slideshow, single, grid, carousel), `every` (seconds, 3 to 120), `effect` (fade, slide, zoom), `fit` (cover, contain), `shuffle` |
| `video` | 4 × 3 | `source` (videos, folder), `videos`, `folder`, `design` (one, playlist), `fit` (cover, contain), `shuffle`, `sound` |

Colors of the charts: `palette` (vivid, classic, soft, ocean, sunset, forest, or a list of colors), `colors` (a list of `name`, `color`, for one series or one entry) and `steps` (a list of `value`, `color`: the color from that value on). The look of a line: `shape` (straight, smooth, steps, bars), `stroke` (thin, thick), `area`, `points`, `stack`, `grid`, `zero`, `legend` (empty for the names, last, stats, none), `palette`, `colors`, `steps`.

Every widget also takes `accent` (the color of its lines, bars and highlights), `bg` (a background color such as `#1c3f6e`, or `transparent` for no tile at all), `bgImage` (a photo name) with `bgDim` (0 to 0.8), `textColor` and `iconColor` (left out for automatic), `textSize` (s, m, l, xl), `opacity` (0 for no background, up to 1), `corners`, `looks` and `showWhen` (both in section 7).

Leave the colors out by default: the user's theme already sets them. Keep `bg` for the one or two main keys of a page, and for a state worth noticing.

A photo name is what `POST /api/admin/photo` answers for the image sent as the raw body, such as `3f2a9c0e1b7d4a6f8e2c5b19.webp`. The deck only keeps names, never the image itself. `theme.image` and `theme.dim` put a photo behind every page.

**Extension widgets** (only when the extension is on). The part before the dot is the extension:

| type | size | fields |
| --- | --- | --- |
| `windows.mixer` | 6 × 6 | Windows and Linux only |
| `windows.open_windows` | 6 × 6 |  |
| `system.stats` | 4 × 2 | `metrics` |
| `system.top` | 4 × 4 | `sort` (cpu, ram), `rows` |
| `system.cores` | 4 × 2 |  |
| `adblock.stats` | 4 × 4 | `minutes` |
| `agents.sessions` | 6 × 4 | `only`, `dashy` (true shows a Dashy in place of the dot) |
| `agents.progress` | 6 × 6 | `look` (`team`, `race`), `only` |
| `agents.usage` | 4 × 4 | `cost` |
| `applemusic.player` | 8 × 4 | `controls` (shuffle, repeat, like), the fields of `media.player` |
| `applemusic.library` | 8 × 4 | `view` (playlists, tracks, albums, recent), `layout` (grid, list, shelf) |
| `applemusic.search` | 8 × 5 |  |
| `arr.upcoming` | 8 × 4 | `what` (sonarr, radarr), `layout` (posters, list, week) |
| `arr.queue` | 6 × 4 | `what` (sonarr, radarr) |
| `arr.recent` | 8 × 4 | `what` (sonarr, radarr), `layout` (posters, list) |
| `arr.missing` | 6 × 4 | `what` (sonarr, radarr) |
| `arr.health` | 4 × 2 |  |
| `battery.list` | 4 × 4 | `design` (drawing, lines, ring) |
| `bthid.trackpad` | 8 × 6 | `phone`, `speed`, `buttons` |
| `bthid.keyboard` | 8 × 4 | `phone`, `media` |
| `calendar.agenda` | 4 × 4 | `calendar`, `location` |
| `calendar.next` | 4 × 2 | `calendar` |
| `calendar.month` | 4 × 4 | `calendar` |
| `deezer.player` | 8 × 4 | `controls` (shuffle, repeat, like), the fields of `media.player` |
| `deezer.library` | 8 × 4 | `view` (playlists, tracks, albums, artists), `layout` (grid, list, shelf) |
| `deezer.search` | 8 × 5 |  |
| `youtubemusic.player` | 8 × 4 | `controls` (shuffle, repeat, like, dislike), the fields of `media.player` |
| `youtubemusic.queue` | 4 × 4 |  |
| `youtubemusic.library` | 8 × 4 | `layout` (grid, list, shelf). Your playlists, only with YouTube Music Desktop App |
| `youtubemusic.search` | 8 × 5 |  |
| `youtubemusic.about` | 6 × 4 | Only with Pear Desktop |
| `discord.voice` | 6 × 6 | `design` (list, grid, spotlight, faces), `names`, `details` |
| `discord.channel` | 6 × 6 | `call`, `guild`, `channels`, `rotate`, `every`, `design` (list, cozy, compact, latest), `media`, `topic` |
| `discord.dms` | 6 × 6 | `pinned`, `preview` |
| `discord.controls` | 6 × 3 | `camera`, `share` |
| `discord.lobby` | 6 × 6 | `guild`, `favorites`, `hide_empty` |
| `discord.soundboard` | 6 × 4 | `sounds` |
| `discord.tuning`, `discord.mixer` | see the manifest | only once **Voice tuning widgets** is on in the Discord extension. `discord.mixer` has `balance` |
| `docker.containers` | 6 × 4 | `only_running` |
| `games.library` | 8 × 4 | `tap` (sheet, launch, none), `count`, `layout` (grid, shelf), `names`, `shuffle`, `show` (new, recent, forgotten, solo, multi, coop, controller), `order` (name, playtime, size), `launcher`, `mine`, `libraries`, `games` |
| `games.programs` | 8 × 4 | `tap` (sheet, launch, none), `count`, `layout` (grid, shelf, dock), `names`, `shuffle`, `libraries` |
| `games.continue` | 8 × 4 | `launcher` |
| `games.free` | 8 × 4 | `next` |
| `games.random` | 2 × 2 | `show` (new, recent, forgotten, solo, multi, coop, controller), `launcher` |
| `games.steam_store` | 8 × 4 | `list` (new, top, specials, coming), `hide_owned` |
| `games.discover` | 4 × 4 |  |
| `games.stats` | 8 × 4 | `launcher` |
| `steam.friends` | 4 × 4 | `offline` |
| `gameservers.status` | 4 × 4 | `server` |
| `gamestate.hud` | 4 × 2 |  |
| `github.prs` | 4 × 4 | `show` (both, mine, review, issues, all), `drafts`, `repo` |
| `github.stars` | 4 × 2 | `repository` |
| `github.repository` | 6 × 4 | `repository`, `feed` (actions, commits, pulls, issues, releases), `active_only` |
| `github.ci` | 6 × 4 | `repos`, `failing_only` |
| `github.inbox` | 6 × 4 | `participating` |
| `github.activity` | 8 × 3 |  |
| `gitlab.pipelines` | 6 × 5 | `projects`, `show` (main, mine), `failing_only` |
| `gitlab.merges` | 5 × 5 | `show` (both, review, mine), `drafts` |
| `gitlab.todos` | 5 × 5 |  |
| `gitlab.issues` | 5 × 4 |  |
| `forgejo.ci` | 6 × 5 | `repos`, `failing_only` |
| `forgejo.pulls` | 5 × 5 | `show` (both, review, mine), `drafts` |
| `forgejo.inbox` | 5 × 5 |  |
| `forgejo.issues` | 5 × 4 |  |
| `googlehome.player` | 8 × 4 | `device`, the fields of `media.player` |
| `googlehome.speakers` | 4 × 4 | `devices` |
| `googlehome.device` | 2 × 2 | `device`, `kind` (light, plug, fan, blind, thermostat, tv, speaker, vacuum, lock, garage, scene), `name`, `icon`, `dim`, `color`, `modes` |
| `googlehome.room` | 4 × 4 | `room`, `name`, `devices`, `color` |
| `googlehome.thermostat` | 4 × 2 | `nest`, `device`, `name`, `modes` |
| `googlehome.home` | 8 × 4 | `rooms` |
| `googlehome.lights` | 4 × 4 | `area`, `things`, `name` |
| `googlehome.covers` | 4 × 4 | `area`, `things`, `name` |
| `googlehome.scenes` | 4 × 2 | `things` |
| `googlehome.remote` | 4 × 4 | `thing`, `name` |
| `googlehome.assistant` | 4 × 4 | `quick`, `broadcast` |
| `grafana.dashboard` | 10 × 8 | `dashboard`, `vars`, `range` (now-15m, now-1h, now-3h, now-6h, now-24h, now-7d, now-30d, now/d), `every` (10, 30, 60, 300) |
| `grafana.panel` | 6 × 4 | `dashboard`, `panel`, `label`, `vars`, `range` (now-15m, now-1h, now-3h, now-6h, now-24h, now-7d, now-30d, now/d), `every` (10, 30, 60, 300) |
| `grafana.alerts` | 4 × 4 |  |
| `grafana.value` | 3 × 2 | `dashboard`, `panel`, `reading`, `label`, `vars`, `range` (now-15m, now-1h, now-3h, now-6h, now-24h, now-7d, now-30d, now/d), `every` (10, 30, 60, 300) |
| `grafana.rules` | 4 × 4 | `rules` |
| `habits.calendar` | 11 × 6 |  |
| `habits.today` | 5 × 6 |  |
| `habits.habit` | 4 × 4 | `habit`, `icon` |
| `homeassistant.player` | 8 × 4 | `entity`, the fields of `media.player` |
| `homeassistant.entity` | 2 × 2 | `entity`, `name`, `icon`, `tap` (auto, toggle, sheet, none) |
| `homeassistant.thermostat` | 4 × 2 | `entity`, `name` |
| `homeassistant.graph` | 4 × 2 | `entity`, `hours` (3, 12, 24, 168), `name` |
| `homeassistant.camera` | 4 × 4 | `entity`, `every` |
| `homeassistant.room` | 4 × 4 | `area`, `name`, `devices`, `slider`, `color` |
| `homeassistant.home` | 8 × 4 | `rooms`, `summary`, `motion` |
| `homeassistant.lights` | 4 × 4 | `area`, `entities`, `name` |
| `homeassistant.covers` | 4 × 4 | `area`, `entities`, `name`, `slider` |
| `homeassistant.sensors` | 4 × 3 | `area`, `entities`, `name` |
| `homeassistant.scenes` | 4 × 2 | `area`, `entities` |
| `homeassistant.remote` | 4 × 4 | `entity`, `name` |
| `homeassistant.alarm` | 4 × 3 | `entity`, `name` |
| `homeassistant.energy` | 4 × 4 | `entities`, `name` |
| `homeassistant.todo` | 4 × 4 | `entity`, `name`, `add`, `done` |
| `homeassistant.activity` | 4 × 4 |  |
| `jellyfin.now` | 6 × 3 | `controls`, `poster` |
| `jellyfin.shelf` | 8 × 4 | `list` (resume, latest), `titles` |
| `jira.issues` | 6 × 4 | `source` |
| `jira.sprint` | 6 × 4 | `board`, `mine` |
| `kick.live` | 6 × 4 | `trend` |
| `kick.events` | 6 × 4 |  |
| `kick.chat` | 6 × 6 | `write` |
| `kodi.player` | 8 × 4 | the fields of `media.player` |
| `lights.list` | 4 × 4 | `title`, `lights` |
| `lights.effects` | 6 × 6 | `light`, `title`, `effects`, `speed` (slow, normal, fast) |
| `lights.color` | 6 × 6 | `light`, `title` |
| `lights.light` | 4 × 4 | `light`, `title` |
| `lights.profiles` | 4 × 4 | `title` |
| `linear.issues` | 6 × 4 | `source` |
| `linear.cycle` | 6 × 4 | `team`, `mine` |
| `linear.inbox` | 6 × 4 | `unread` |
| `mail.unread` | 2 × 2 | `account` (all, 1, 2, 3), `breakdown` |
| `markets.watch` | 4 × 2 | `assets` |
| `media.player` | 8 × 4 | `design` (ambient, vinyl, classic, cover, minimal, bar, art, sleeve, ring, cassette, polaroid, poster, ticket), `seek`, `immersive`, `expand`, `style` (fill, glow, karaoke, pop, dynamic), `lyricsColors`, `hideCredit` |
| `media.lyrics` | 6 × 4 | `style` (fill, glow, karaoke, pop, dynamic), `lyricsColors`, `hideCredit` |
| `meetings.controls` | 6 × 4 | `app` (auto, teams, zoom, meet) |
| `midi.piano` | 12 × 5 | `device`, `start`, `octaves`, `channel`, `velocity` |
| `midi.pads` | 6 × 6 | `device`, `start`, `size` (2x4, 4x4, 8x8), `names`, `channel`, `velocity` |
| `midi.bend` | 2 × 5 | `device`, `channel` |
| `mqtt.value` | 4 × 4 | `source`, `path`, `unit`, `name`, `graph` |
| `mqtt.devices` | 6 × 6 | `group`, `devices`, `name` |
| `mqtt.device` | 2 × 2 | `device`, `name` |
| `nas.overview` | 4 × 4 | `unit` |
| `nas.volumes` | 4 × 2 | `unit` |
| `nas.disks` | 4 × 2 | `unit` |
| `network.monitor` | 4 × 4 | `targets` |
| `network.latency` | 2 × 2 | `target` |
| `network.loss` | 2 × 2 | `target` |
| `network.speed` | 4 × 3 |  |
| `network.service` | 4 × 1 | `target`, `title`, `note`, `icon` |
| `notes.list` | 4 × 4 | `list`, `show` (checklist, note) |
| `notifications.list` | 6 × 4 |  |
| `obs.scenes` | 8 × 4 |  |
| `obs.status` | 6 × 4 |  |
| `obs.mixer` | 8 × 6 | `inputs` |
| `obs.monitor` | 8 × 6 | `view` (program, preview, source), `source`, `every` (live, 0.5, 1, 2, 5), `fps` (10, 15, 30, 60), `resolution` (auto, 854, 1280, 1920) |
| `obs.events` | 6 × 6 |  |
| `plex.player` | 8 × 4 | `player`, the fields of `media.player` |
| `presentation.remote` | 6 × 4 | `minutes` |
| `printers.status` | 4 × 4 | `printer` (1, 2, 3), `file`, `temps` |
| `proxmox.guests` | 6 × 4 | `only_running` |
| `push.value` | 4 × 2 | `key`, `caption`, `style` (value, gauge, chart, list), `stale` |
| `radio.stations` | 4 × 4 |  |
| `reminders.list` | 4 × 4 | `done`, `add`, `snooze` |
| `remotes.remote` | 5 × 12 | `device`, `sound`, `power`, `apps` |
| `remotes.pad` | 4 × 4 | `device`, `design` (buttons, touch) |
| `remotes.keys` | 4 × 2 | `device`, `group` (volume, playback, numbers, channels, colors) |
| `remotes.launch` | 4 × 4 | `device`, `show` (apps, sources) |
| `rss.list` | 6 × 6 | `feed`, `source` |
| `sensors.reading` | 4 × 2 | `sensor` |
| `simracing.dash` | 12 × 8 | `design` (digital, race, analog, arc), `big` (gear, speed), `dial` (both, rpm, speed), `top`, `slot1`, `slot2`, `slot3`, `slot4`, `slot5`, `slot6`, `slot7`, `slot8`, `slot9` |
| `simracing.map` | 8 × 8 | `design` (full, follow, ring, strip, minimal), `who` (all, class, near), `label` (position, number, short, none), `paint` (simracing_sectors, simracing_live.speed, simracing_live.delta), `up` (heading, north) |
| `simracing.relative` | 6 × 6 | `design` (near, order), `who` (all, class) |
| `simracing.radar` | 4 × 4 | `range` |
| `simracing.flag` | 4 × 2 |  |
| `simracing.tyres` | 4 × 4 | `cold`, `hot` |
| `simracing.fuel` | 4 × 4 |  |
| `simracing.sectors` | 6 × 4 |  |
| `simracing.laps` | 4 × 4 |  |
| `simracing.stint` | 6 × 4 |  |
| `slack.mentions` | 4 × 4 | `dms`, `text`, `channel` |
| `sonos.player` | 8 × 4 | `room`, the fields of `media.player` |
| `sonos.rooms` | 4 × 4 | `rooms` |
| `soundboard.board` | 6 × 4 | `sounds`, `volume` |
| `spotify.player` | 8 × 4 | `controls`, `details`, `design` (the same as `media.player`), `seek`, `immersive`, `expand`, `style` (fill, glow, karaoke, pop, dynamic), `lyricsColors`, `hideCredit` |
| `spotify.library` | 8 × 4 | `view` (playlists, tracks, albums, artists, shows, recent, top_tracks, top_artists, playlist), `playlist`, `range` (short_term, medium_term, long_term), `layout` (grid, list, shelf), `titles` |
| `spotify.search` | 8 × 5 | `types` |
| `spotify.queue` | 4 × 4 | `design` (list, next) |
| `spotify.devices` | 4 × 4 | `volume` |
| `spotify.jam` | 4 × 4 | `code`. Only with the **Spotify app on this computer** connection, on Windows or macOS |
| `spotify.taste` | 6 × 4 | Only with the **Spotify app on this computer** connection, on Windows or macOS |
| `spotify.about` | 6 × 5 | `bio`. Only with the **Spotify app on this computer** connection, on Windows or macOS |
| `streamerbot.events` | 6 × 6 |  |
| `streamlabs.scenes` | 8 × 4 |  |
| `streamlabs.status` | 6 × 4 |  |
| `streamlabs.mixer` | 8 × 6 | `inputs` |
| `streamlabs.monitor` | 8 × 6 | `every` (live, 0.5, 1, 2, 5), `fps` (10, 15, 30, 60), `resolution` (auto, 854, 1280, 1920) |
| `streamlabs.events` | 6 × 6 |  |
| `tailscale.devices` | 4 × 4 | `only_online` |
| `todoist.tasks` | 4 × 5 | `view` (today, upcoming, project, filter), `project`, `filter`, `where`, `add` |
| `todoist.next` | 4 × 2 | `view` (today, upcoming, project, filter), `project`, `filter` |
| `torrents.downloads` | 6 × 4 | `buttons`, `finished` |
| `trello.board` | 4 × 4 | `board`, `labels`, `where` |
| `twitch.live` | 6 × 4 | `trend` |
| `twitch.events` | 6 × 4 |  |
| `twitch.chat` | 6 × 6 | `write` |
| `uptimekuma.status` | 4 × 4 | `only_down` |
| `visualizer.sound` | 8 × 4 | `style` (bars, center, blocks, dots, ring, halo, orbit, pulse, echo, cosmos, line, waves, ridge, aurora, heat), `mirror`, `peaks`, `title`, `count` (8 to 128), `thick` (15 to 100), `cover` (spin, still, off), `expand`, `sources` (`[{"value": "all", "level": 100}]`), `sensitivity` (25 to 300), `smooth` (0 to 100), `palette` (cover, accent, rainbow), `bar`, `bar2`, `peak`, `light`, `glow` |
| `visualizer.lyrics` | 12 × 6 | `style` (ring, halo, orbit, pulse, echo, cosmos), `place` (around, side, stack), `hideCredit`, the fields of `visualizer.sound` except `mirror`, `peaks` and `title` |
| `wallpaperengine.current` | 6 × 4 | `monitor`, `tap` (list, random, none), `title`. Windows and Linux only |
| `wallpaperengine.library` | 8 × 6 | `wallpapers`, `monitor`. Windows and Linux only |
| `weather.now` | 4 × 2 |  |
| `weather.hours` | 8 × 2 | `rain` |
| `weather.days` | 4 × 4 |  |
| `weather.details` | 4 × 4 | `metrics` |
| `weather.wind` | 2 × 2 |  |
| `weather.sun` | 4 × 2 |  |
| `weather.moon` | 2 × 2 |  |
| `weather.rain` | 4 × 2 |  |
| `weather.air` | 4 × 2 | `index` (eu, us), `pollen` |
| `weather.place` | 4 × 2 |  |
| `websites.status` | 4 × 4 | `site`, `only_down`, `graph` |
| `wled.strip` | 6 × 4 | `light`, `title`, `live`, `presets` |
| `wled.lights` | 6 × 4 | `title`, `lights` |
| `youtube.live` | 6 × 4 | `trend` |
| `youtube.chat` | 6 × 6 | `write` |
| `activity.summary` | 4 × 2 | `report`, `period` (day, week, month, year), `display` (stat, linechart, barchart, piechart, ranking, heatmap, goal, gauge), `app`, `category`, `project`, `language`, `game`, `label`, `results`, `goalMinutes` |
| `activity.current` | 4 × 2 | `report` (current_activity, current_project, current_game), `label` |
| `activity.timeline` | 8 × 4 | `app`, `category`, `project`, `language`, `game`, `label` |

The page is 10 half cells high: write `remotes.remote` with `h: 10` at most.

The reports of `activity.summary`: screen, categories, applications, history, trends, heatmap, daily_goal, weekly_goal, presence, away, day_bounds, active_vs_idle, app_time, category_time, sessions, streak, longest, daily_average, productivity, coding, coding_history, coding_heatmap, languages, projects, editors, branches, coding_goal, coding_streak, coding_average, ai_assistance, ai_real, ai_history, agents, ai_lines, ai_edits, ai_vs_human, hours, development_sessions, project_time, language_time, gaming, games, gaming_breakdown, gaming_history, gaming_heatmap, gaming_limit, gaming_longest, gaming_vs_work, game_time, gaming_sessions, gaming_average.

Some fields hold a list picked from the user's own setup, such as `channels` of `discord.channel` or `entities` of `homeassistant.lights`. Write each item as an object, with the value and the name to show: `[{ "value": "1578777260108947656", "label": "general" }]`. A list of bare ids can leave the widget stuck on loading. The exceptions are `metrics`, `zones`, `types`, `controls` and `details`, which are lists of plain words.

### 6. Action catalog

A button runs a list of actions: `{ "do": "<extension>.<action>", ...fields }`.

**Flow** (built in):

- `flow.call` (`sequence`), `flow.delay` (`ms`, up to 10000), `flow.repeat` (`times` or `until`, `actions`). `until` takes conditions, such as `{ "conds": [{ "path": "loop.seconds", "op": ">=", "value": "60" }] }`, and a second press ends the loop
- `flow.if` (`branches`, `else`), `flow.set` (`name`, `op`: set, toggle, add, `value`)
- `flow.append` (`name`, `by`: time, day, name, `label`, `value`, `keep`) builds the list `vars.<name>` for a chart, a ranking or a table
- `flow.page` (`page`: a page id, next, prev), `flow.profile_on` and `flow.profile_off` (`profile`), `flow.theme` (`theme`), `flow.automation` (`automation`), `flow.stop_automation` (`automation`, empty to stop every loop)
- `flow.notify` (`title`, `body`, `screens`): a banner on the DashHub screens
- `flow.pc_notify` (`title`, `body`, `buttons`, `timeout`): a notification on the PC, with up to 3 buttons that run actions
- `flow.desktop_message` (`title`, `body`, `position`, `seconds`): a message over whatever is on the PC screen

**The rest**, by extension. `windows.` is also the prefix on Linux and macOS:

- **Computer:** `windows.app` (`path`, `args`, `process`, `mode` (toggle, open, close)), `windows.app_mute` (`app`), `windows.app_volume` (`app`, `level`), `windows.audio_device` (`device`, `other`), `windows.capture` (`screen` (main, all)), `windows.close_window`, `windows.command` (`cmd`, `admin`), `windows.desktop`, `windows.explorer`, `windows.layout_delete` (`name`), `windows.layout_restore` (`name`, `launch`), `windows.layout_save` (`name`), `windows.lock`, `windows.mic_mute`, `windows.mute`, `windows.open` (`target`), `windows.settings` (`page` (sound, display, bluetooth, network, windowsupdate, apps-volume, nightlight, notifications, gaming-gamebar)), `windows.power` (`what` (shutdown, restart, hibernate, signout)), `windows.radio` (`kind` (wifi, bluetooth), `turn` (toggle, on, off)), `windows.recycle`, `windows.screen_off`, `windows.screenshot`, `windows.sleep`, `windows.task_manager`, `windows.volume_step` (`step`), `windows.wake_screen`, `windows.window_focus` (`path`, `process`, `args`, `again` (next, min), `then`), `windows.window_place` (`app`, `place`, `monitor`), `windows.window_top` (`app`, `turn` (toggle, on, off)). `app_mute`, `app_volume` and `window_top` don't work on macOS
- **Keyboard:** `keyboard.hotkey` (`keys`, with `+` between them, and `hold` in seconds to keep them down), `keyboard.text` (`text`)
- **Mouse:** `mouse.click` (`button` (left, right, middle), `double`, `spot` (`x` and `y` on the screen), `keys` held during the click), `mouse.move` (`x`, `y`, `relative`), `mouse.scroll` (`notches`)
- **Sound:** `sound.play` (`speaker`, `sound`, `url`)
- **API requests:** `api.refresh` (`source`), `api.run` (`source`)
- **Screen brightness:** `brightness.down` (`display`), `brightness.input` (`display`, `source`), `brightness.set` (`display`, `percent`), `brightness.up` (`display`)
- **Activity:** `activity.end_focus`, `activity.pause` (`minutes`), `activity.resume`, `activity.start_focus`
- **Pi-hole and AdGuard Home:** `adblock.pause` (`minutes`)
- **Apple Music:** `applemusic.like` (`state` (toggle, on, off)), `applemusic.next`, `applemusic.pause`, `applemusic.play` (`uri`), `applemusic.prev`, `applemusic.repeat` (`state` (cycle, off, all, one)), `applemusic.resume`, `applemusic.seek` (`pos`), `applemusic.shuffle` (`state` (toggle, on, off)), `applemusic.toggle`, `applemusic.volume_step` (`step`)
- **Bluetooth keyboard and mouse:** `bthid.click` (`button` (left, right, middle), `hold` (click, down, up), `phone`), `bthid.connect` (`phone`, `host`), `bthid.keys` (`keys`, `phone`), `bthid.media` (`key`, `phone`), `bthid.move` (`x`, `y`, `phone`), `bthid.scroll` (`y`, `x`, `phone`), `bthid.text` (`text`, `phone`)
- **Sonarr and Radarr:** `arr.refresh` (`app` (sonarr, radarr), `what` (downloads, library)), `arr.search` (`item`), `arr.search_missing` (`app` (sonarr, radarr))
- **Clipboard:** `clipboard.check`, `clipboard.clear`, `clipboard.copy` (`text`), `clipboard.copy_files` (`paths`), `clipboard.copy_image` (`path`), `clipboard.read` (`name`)
- **Clips:** `clips.folder`, `clips.record` (`mode` (toggle, start, stop)), `clips.save` (`seconds` (15, 20, 30, 60, 120, 300, 600))
- **Deezer:** `deezer.flow`, `deezer.like` (`state` (toggle, on, off)), `deezer.next`, `deezer.pause`, `deezer.play` (`uri`), `deezer.prev`, `deezer.repeat` (`state` (cycle, off, all, one)), `deezer.resume`, `deezer.seek` (`pos`), `deezer.shuffle` (`state` (toggle, on, off)), `deezer.toggle`, `deezer.volume_step` (`step`)
- **YouTube Music:** `youtubemusic.dislike` (`state` (toggle, on, off)), `youtubemusic.like` (`state` (toggle, on, off)), `youtubemusic.next`, `youtubemusic.pause`, `youtubemusic.play` (`uri`), `youtubemusic.play_next` (`uri`), `youtubemusic.prev`, `youtubemusic.queue` (`uri`), `youtubemusic.repeat` (`state` (cycle, off, all, one)), `youtubemusic.resume`, `youtubemusic.seek` (`pos`), `youtubemusic.shuffle` (`state` (toggle, on, off)), `youtubemusic.skip_by` (`seconds`), `youtubemusic.toggle`, `youtubemusic.volume_step` (`step`), `youtubemusic.volume_to` (`level`). `play_next` and `queue` only work with Pear Desktop
- **Discord:** `discord.camera`, `discord.deafen`, `discord.device` (`side` (input, output), `device`), `discord.invite` (`guild`, `channel`, `max_age`, `max_uses`, `temporary`), `discord.join` (`guild`, `channel`), `discord.leave`, `discord.mute`, `discord.open_call`, `discord.open_channel` (`guild`, `channel`), `discord.option` (`option` (noise_suppression, echo_cancellation, automatic_gain_control)), `discord.ptt`, `discord.screenshare` (`source` (ask, screen, program), `program`), `discord.status` (`kind` (playing, listening, watching, competing), `name`, `text`, `line`, `timer` (none, since, until), `minutes`, `image`, `image_text`, `button1`, `link1`, `button2`, `link2`), `discord.play_sound` (`sound`), `discord.talk`. The fields of `discord.screenshare` exist on Windows only
- **Docker:** `docker.power` (`container`, `what` (restart, stop, start)), `docker.check_updates`
- **Elgato lights:** `elgato.color` (`light`, `color`), `elgato.light` (`light`, `mode` (toggle, on, off)), `elgato.temperature` (`light`, `kelvin`)
- **Game:** `games.stop` (`game`), `games.launch` (`game`), `games.folder` (`game`), `games.store` (`game`), `games.random` (`show` (new, recent, forgotten, solo, multi, coop, controller), `launcher`)
- **Game servers:** `gameservers.check`
- **Game state:** `gamestate.install` (`game` (cs2, dota2))
- **GitHub:** `github.dispatch` (`repository`, `workflow`, `branch`), `github.mark_read`, `github.open` (`page` (notifications, pulls, reviews, issues, actions, repository), `repository`), `github.rerun` (`repository`, `branch`)
- **Forgejo / Gitea:** `forgejo.cancel` (`repository`, `branch`), `forgejo.notes_read`, `forgejo.open` (`page` (notifications, pulls, reviews, issues, actions, repository), `repository`), `forgejo.rerun` (`repository`, `branch`), `forgejo.run` (`repository`, `workflow`, `branch`, `inputs`)
- **GitLab:** `gitlab.cancel` (`project`, `branch`), `gitlab.open` (`page` (todos, merges, issues, pipelines, project_merges, project), `project`), `gitlab.retry` (`project`, `branch`), `gitlab.run` (`project`, `branch`, `variables`), `gitlab.todos_done`
- **Google Home:** `googlehome.ask` (`text`), `googlehome.broadcast` (`message`), `googlehome.device` (`device`, `command`, `value`), `googlehome.media` (`device`, `command` (toggle, play, pause, next, previous, stop, mute, volume_up, volume_down)), `googlehome.play_url` (`device`, `url`, `kind` (audio/mpeg, video/mp4, image/jpeg)), `googlehome.room` (`room`, `command` (toggle, on, off, level, color), `value`), `googlehome.thermostat` (`nest`, `kind` (set, step), `value`), `googlehome.thermostat_mode` (`nest`, `mode` (HEAT, COOL, HEATCOOL, OFF, ECO))
- **Grafana:** `grafana.annotate` (`dashboard`, `text`), `grafana.check`, `grafana.silence` (`rule`, `minutes`)
- **Habit Streaks:** `habits.tick` (`habit`, `state` (toggle, on, off))
- **Home Assistant:** `homeassistant.area` (`area`, `what` (lights, all), `mode` (toggle, on, off)), `homeassistant.assist` (`text`), `homeassistant.color` (`light`, `kind` (color, white), `color`, `kelvin`, `level`), `homeassistant.command` (`entity`, `command`), `homeassistant.entity` (`entity`, `mode` (toggle, on, off)), `homeassistant.event` (`event`, `data`), `homeassistant.light` (`light`, `mode` (toggle, on, off)), `homeassistant.option` (`entity`, `option`), `homeassistant.scene` (`scene`), `homeassistant.script` (`script`), `homeassistant.notify` (`target`, `title`, `message`), `homeassistant.service` (`service`, `entity`, `data`, `entities`, `area`), `homeassistant.set_level` (`entity`, `percent`), `homeassistant.speak` (`player`, `message`, `engine`), `homeassistant.temperature` (`entity`, `kind` (set, step), `value`), `homeassistant.todo_add` (`entity`, `item`)
- **Philips Hue:** `hue.color` (`light`, `color`), `hue.light` (`light`, `mode` (toggle, on, off)), `hue.scene` (`scene`), `hue.set_brightness` (`light`, `percent`), `hue.white` (`light`, `kelvin`)
- **Jellyfin:** `jellyfin.command` (`command` (play_pause, next, previous, stop), `session`)
- **Jira:** `jira.assign` (`issue`), `jira.move` (`issue`, `status`), `jira.open` (`page` (issue, list, board), `issue`, `source`, `board`)
- **Kick:** `kick.add_reward` (`title`, `cost`), `kick.category` (`category`), `kick.chat` (`text`), `kick.reward` (`reward`), `kick.test` (`kind` (follow, sub, gift, kicks, reward)), `kick.title` (`title`)
- **Kodi:** `kodi.command` (`command` (play_pause, next, previous, stop))
- **Lights:** `lights.color` (`light`, `color`, `fade`), `lights.effect` (`light`, `effect`, `speed` (slow, normal, fast)), `lights.flash` (`light`, `color`, `times`), `lights.follow` (`light`, `source` (cover, music, screen, value, off), and for a value `path`, `low`, `high`, `from`, `to`, `gauge`), `lights.light` (`light`, `mode` (toggle, on, off)), `lights.openrgb_profile` (`profile`), `lights.paint` (`light`, `zone`, `color`, `second`, `fade`), `lights.screen_follow` (`light`, `mode` (toggle, on, off)), `lights.set_brightness` (`light`, `percent`, `fade`), `lights.strip` (`mode` (toggle, on, off)), `lights.white` (`light`, `kelvin`, `fade`)
- **Linear:** `linear.assign` (`issue`), `linear.move` (`issue`, `status`), `linear.open` (`page` (issue, mine, inbox), `issue`, `note`), `linear.priority` (`issue`, `priority` (1, 2, 3, 4, 0)), `linear.read_all`
- **Mail:** `mail.check`
- **Now playing:** `media.next`, `media.prev`, `media.seek` (`pos`), `media.toggle`
- **Video calls:** `meetings.camera` (`app` (auto, teams, zoom, meet)), `meetings.hand` (`app` (auto, teams, zoom, meet)), `meetings.leave` (`app` (auto, teams, zoom, meet)), `meetings.mute` (`app` (auto, teams, zoom, meet))
- **MIDI:** `midi.cc` (`device`, `number`, `value`, `channel`), `midi.hold` (`device`, `note`, `down`, `channel`, `velocity`), `midi.note` (`device`, `note`, `length`, `channel`, `velocity`), `midi.pitch_send` (`device`, `value`, `channel`), `midi.program` (`device`, `program`, `bank`, `channel`), `midi.quiet` (`device`), `midi.toggle` (`device`, `number`, `channel`), `midi.transport` (`device`, `what` (play, stop, record, pause, rewind, forward))
- **MQTT:** `mqtt.command` (`device`, `command` (open, stop, close)), `mqtt.device` (`device`, `mode` (toggle, on, off)), `mqtt.option` (`device`, `option`), `mqtt.publish` (`topic`, `payload`, `retain`), `mqtt.set_level` (`device`, `percent`), `mqtt.switch` (`topic`, `mode` (toggle, on, off), `payload_on`, `payload_off`, `state`, `retain`)
- **NAS:** `nas.power` (`nas`, `what` (restart, shutdown))
- **Network:** `network.speedtest`, `network.wake` (`device`, `mac`, `host`)
- **Notes:** `notes.add` (`list`, `text`), `notes.clear_done` (`list`), `notes.set_note` (`list`, `text`), `notes.toggle` (`list`, `item`)
- **OBS Studio:** `obs.chapter` (`name`), `obs.collection` (`collection`), `obs.filter` (`source`, `filter`, `mode` (toggle, on, off)), `obs.hotkey` (`hotkey`), `obs.media` (`input`, `mode` (toggle, play, pause, restart, stop, next, previous)), `obs.mic`, `obs.monitoring` (`input`, `mode` (toggle, off, monitor, both)), `obs.mute` (`input`), `obs.pause`, `obs.preview` (`scene`), `obs.previous_scene`, `obs.profile` (`profile`), `obs.projector` (`view` (program, preview, multiview, source), `source`, `monitor`), `obs.properties` (`input`, `window` (properties, filters, interact)), `obs.record` (`mode` (toggle, start, stop)), `obs.refresh_browser` (`input`), `obs.replay` (`mode` (toggle, start, stop)), `obs.save_replay`, `obs.scene` (`scene`), `obs.screenshot` (`source`, `folder`, `format` (png, jpg)), `obs.set_transition` (`transition`, `duration`), `obs.set_volume` (`input`, `level`), `obs.source` (`scene`, `source`, `mode` (toggle, show, hide)), `obs.split`, `obs.stream` (`mode` (toggle, start, stop)), `obs.studio`, `obs.text` (`input`, `text`), `obs.transition`, `obs.virtualcam` (`mode` (toggle, start, stop))
- **OSC (VRChat, mixers, lighting software):** `osc.chatbox` (`target`, `text`, `sound`), `osc.press` (`target`, `address`), `osc.send` (`target`, `address`, `value`, `type` (auto, float, int, text, bool, none)), `osc.toggle` (`target`, `address`, `on`, `off`)
- **Plex:** `plex.command` (`command` (play_pause, next, previous, stop), `player`)
- **Presentation remote:** `presentation.black`, `presentation.next`, `presentation.previous`, `presentation.stop_timer`, `presentation.timer` (`minutes`)
- **3D printers:** `printers.job` (`printer` (1, 2, 3), `what` (pause, resume, cancel))
- **Proxmox VE:** `proxmox.power` (`guest`, `what` (start, shutdown, reboot, stop))
- **Webhooks:** `push.clear` (`key`), `push.set` (`key`, `value`)
- **Radio:** `radio.play` (`station`, `output`), `radio.stop`
- **Reminders:** `reminders.add` (`text`, `minutes`, `at`, `repeat` (none, daily, weekdays, weekly, monthly)), `reminders.clear_done`, `reminders.done_next`, `reminders.snooze_next` (`minutes`)
- **Universal remote (TVs and boxes):** `remotes.key` (`device`, `key`), `remotes.mute` (`device`), `remotes.open_app` (`device`, `app`), `remotes.power` (`device`, `mode` (toggle, on, off)), `remotes.source` (`device`, `source`), `remotes.text` (`device`, `text`)
- **RSS feeds:** `rss.refresh`
- **SteelSeries Sonar (Windows and Linux only):** `sonar.mute` (`channel` (master, game, chatRender, chatCapture, media, aux), `mix` (monitoring, streaming, both), `op` (toggle, on, off)), `sonar.set_volume` (`channel` (master, game, chatRender, chatCapture, media, aux), `mix` (monitoring, streaming), `value`, `relative`). On Linux: `sonar.headset_setting` (`setting`, `value`)
- **Sonos:** `sonos.command` (`command` (play_pause, next, previous, stop), `room`), `sonos.join` (`room`, `to`), `sonos.leave` (`room`), `sonos.mute` (`room`)
- **Sound / Soundboard:** `soundboard.folder`, `soundboard.play` (`sound`, `volume`, `again` (stop, restart, overlap), `device`), `soundboard.stop`
- **Spotify:** `spotify.add` (`playlist`), `spotify.add_to` (`playlists`, `uri`), `spotify.device` (`device`), `spotify.follow` (`mode` (toggle, add, remove), `uri`), `spotify.jam` (`state` (toggle, on, off)), `spotify.like` (`mode` (toggle, add, remove), `uri`), `spotify.liked_songs` (`shuffle`), `spotify.new_playlist` (`name`, `uri`), `spotify.next`, `spotify.pause`, `spotify.play` (`uri`, `within`, `device`), `spotify.playlist` (`playlist`), `spotify.prev`, `spotify.queue` (`uri`), `spotify.remove` (`playlist`, `uri`), `spotify.repeat` (`state` (cycle, off, context, track)), `spotify.resume`, `spotify.reveal` (`uri`), `spotify.save` (`mode` (toggle, add, remove), `uri`), `spotify.seek` (`pos`), `spotify.shuffle` (`state` (toggle, on, off)), `spotify.skip_by` (`seconds`), `spotify.speed` (`rate`), `spotify.toggle`, `spotify.volume_step` (`step`), `spotify.volume_to` (`level`). `jam`, `reveal` and `speed` only work with the **Spotify app on this computer** connection, on Windows or macOS
- **Streamer.bot:** `streamerbot.run` (`action`, `args`)
- **Streamlabs Desktop:** `streamlabs.collection` (`collection`), `streamlabs.mic`, `streamlabs.mute` (`input`), `streamlabs.previous_scene`, `streamlabs.properties` (`input`), `streamlabs.record` (`mode` (toggle, start, stop)), `streamlabs.refresh_browser` (`input`), `streamlabs.replay` (`mode` (toggle, start, stop)), `streamlabs.save_replay`, `streamlabs.scene` (`scene`), `streamlabs.set_volume` (`input`, `level`), `streamlabs.source` (`scene`, `source`, `mode` (toggle, show, hide)), `streamlabs.stream` (`mode` (toggle, start, stop)), `streamlabs.studio`, `streamlabs.test_event` (`kind` (follow, subscription, gift, bits, tip, raid, host, superchat, member)), `streamlabs.text` (`input`, `text`), `streamlabs.transition`, `streamlabs.virtualcam` (`mode` (toggle, start, stop))
- **Todoist:** `todoist.add` (`text`, `project`, `day` (today, tomorrow), `priority` (1, 2, 3)), `todoist.complete_next`, `todoist.open` (`id`), `todoist.undo` (`id`)
- **Downloads (qBittorrent and Transmission):** `torrents.add` (`link`), `torrents.pause` (`torrent`, `what` (toggle, pause, resume)), `torrents.remove` (`torrent`, `files`), `torrents.slow` (`what` (toggle, on, off))
- **Twitch:** `twitch.ad` (`length` (30, 60, 90, 120, 150, 180)), `twitch.announce` (`text`, `color` (primary, blue, green, orange, purple)), `twitch.cancel_raid`, `twitch.category` (`game`), `twitch.chat` (`text`), `twitch.chat_mode` (`mode` (slow, emote_only, followers_only, subscribers_only)), `twitch.clip`, `twitch.end_poll`, `twitch.marker`, `twitch.raid` (`channel`), `twitch.shield`, `twitch.shoutout` (`channel`), `twitch.snooze_ad`, `twitch.poll` (`title`, `choices`, `duration` (30, 60, 120, 180, 300, 600)), `twitch.test` (`kind` (follow, sub, cheer, raid, redemption)), `twitch.title` (`title`)
- **Wallpaper Engine (Windows and Linux only):** `wallpaperengine.set` (`wallpaper` (id or title), `monitor`), `wallpaperengine.random` (`wallpapers`, `monitor`), `wallpaperengine.playlist` (`playlist`, `monitor`), `wallpaperengine.next` (`monitor`), `wallpaperengine.pause` (`op` (toggle, on, off)), `wallpaperengine.mute` (`op` (toggle, on, off))
- **Voicemeeter (Windows only):** `voicemeeter.mute` (`channel`, `op` (toggle, on, off)), `voicemeeter.restart`, `voicemeeter.route` (`channel`, `out`)
- **Websites:** `websites.check`
- **WLED:** `wled.color` (`light`, `color`, `plain`, `segment`), `wled.cycle` (`light`, `step` (next, previous, random)), `wled.effect` (`light`, `effect`, `segment`), `wled.nightlight` (`light`, `minutes`, `mode` (toggle, on, off)), `wled.palette` (`light`, `palette`, `segment`), `wled.power` (`light`, `mode` (toggle, on, off)), `wled.preset` (`light`, `preset`), `wled.segment` (`light`, `segment`, `mode` (toggle, on, off)), `wled.set_brightness` (`light`, `percent`, `change` (set, up, down), `segment`), `wled.sync` (`light`, `mode` (toggle, on, off)), `wled.tune` (`light`, `speed`, `intensity`, `segment`), `wled.white` (`light`, `kelvin`, `segment`)
- **YouTube Live:** `youtube.chat` (`text`), `youtube.title` (`title`)

**API requests** replaced the old `http.request` and `http.get_json` actions. Put the request in the file under `apis` and run it with `api.run`. See [API requests](https://github.com/alexistb2904/DashHub/blob/main/docs/reference/api-requests.md).

**Controls** for a slider's `control` field, with the extra fields they need on the slider: `windows.app_level` (`target`, `app`, `apps`; not on macOS), `windows.volume`, `youtubemusic.volume`, `applemusic.volume`, `brightness.level` (`display`), `deezer.volume`, `discord.input`, `discord.output`, `elgato.brightness` (`light`), `googlehome.volume` (`device`), `homeassistant.brightness` (`light`), `homeassistant.level` (`entity`), `hue.brightness` (`light`), `lights.brightness` (`light`), `midi.level` (`device`, `number`, `channel`), `midi.pitch` (`device`, `channel`), `mqtt.level` (`device`), `mqtt.topic_level` (`topic`, `min`, `max`, `payload`, `state`, `retain`), `obs.volume` (`input`), `osc.level` (`target`, `address`, `low`, `high`, `whole`), `remotes.volume` (`device`), `sonar.volume` (`channel`, `mix`), `sonos.volume` (`room`), `spotify.volume`, `streamlabs.volume` (`input`), `voicemeeter.volume` (`channel`), `wled.brightness` (`light`), `wled.intensity` (`light`), `wled.speed` (`light`). A button takes one too, as `"holdSlider": { "control": "discord.input", "direction": "h" }`: hold the key, then drag to set the level.

**Values from the user's own setup.** Fields such as an OBS `scene`, a Discord `channel`, a Home Assistant `entity`, a Spotify `playlist` or an app `path` must match what exists on their PC. With command access, each such field has a `url` in the manifest: `GET` it on the same address to list the real values. Use a value only when you know it exactly. Otherwise leave the field out and tell the user to pick it in the editor: a wrong value fails, an empty one is easy to fill.

### 7. States, conditions and sequences

A button lights up from the live state with `rules`. The first state whose conditions are true is shown:

```json
{
  "type": "button", "x": 0, "y": 6, "w": 2, "h": 2,
  "label": "Mic", "icon": "mic",
  "actions": [{ "do": "discord.mute" }],
  "rules": [{ "name": "Muted", "conds": [{ "path": "discord.mute", "op": "true" }], "icon": "mic-off", "label": "Muted", "active": true }]
}
```

Operators: `true`, `false`, `==`, `!=`, `>`, `<`, `>=`, `<=`, `contains`. Useful state paths: `system.cpu`, `system.ram`, `system.focus` (the app in front), `media.playing`, `media.has_lyrics` (`word`, `line` or `plain` for lyrics without timing, false when the song has none, empty while they are searched), `windows.muted`, `windows.mic_muted`, `discord.mute`, `discord.deaf`, `discord.channel` (true during a call), `obs.streaming`, `obs.recording`, `spotify.playing`, `vars.<name>` for variables set with `flow.set`. The extensions publish many more: `games.playing`, `activity.category` (development, gaming, communication), `agents.attention`, `github.red`, `weather.icon`, `reminders.due_count`, `clock.minute` (minutes since midnight), `clock.weekday`.

`showWhen` hides a widget while its condition is false, and a neighbour of the same height or width takes its space (left first, unless `giveTo` names another side: `left`, `right`, `above` or `below`): `"showWhen": { "path": "discord.channel", "op": "true" }`. For several conditions, give it `conds` and `join` instead: `"showWhen": { "join": "or", "conds": [{ "path": "obs.streaming", "op": "true" }, { "path": "obs.recording", "op": "true" }] }`.

**Conditional looks.** `looks` changes the style of any widget while a condition holds. The first one that is true applies. `style` takes `bg`, `textColor`, `iconColor`, `opacity` and `corners`:

```json
{ "type": "rings", "x": 0, "y": 0, "w": 8, "h": 3, "metrics": ["cpu", "gpu"], "design": "large",
  "looks": [{ "name": "Hot", "join": "and", "conds": [{ "path": "system.gpu_temp", "op": ">=", "value": 80 }], "style": { "bg": "#2a1618" } }] }
```

**Stacks.** Section 1 says when to use one. With `swipe` the user slides between them, with `rotate` they take turns, and with `first` the first child whose `showWhen` is true is shown. Take `first` when the situation decides, `swipe` when the user does, and `rotate` only for things to glance at, such as weather, news or photos. Children have no `x`, `y`, `w` or `h`, and a stack can't hold another stack. End a `first` stack with a child that has no condition, so the place is never empty:

```json
{ "type": "stack", "x": 0, "y": 0, "w": 9, "h": 6, "mode": "first", "children": [
  { "id": "s1", "type": "agents.sessions", "showWhen": { "path": "agents.attention", "op": ">", "value": 0 } },
  { "id": "s2", "type": "discord.voice", "design": "faces", "names": true, "showWhen": { "path": "discord.channel", "op": "true" } },
  { "id": "s3", "type": "rings", "metrics": ["cpu", "gpu", "ram"], "design": "lines" }
] }
```

Lyrics under a player work well with `"showWhen": { "path": "media.playing", "op": "true" }, "giveTo": "above"`: the player grows over them when the music stops.

A sequence is a named action list several buttons can call:

```json
"sequences": [{ "id": "golive", "name": "Go live", "actions": [{ "do": "obs.scene", "scene": "Starting" }, { "do": "flow.delay", "ms": 5000 }, { "do": "obs.stream", "mode": "start" }] }]
```

A button calls it with `{ "do": "flow.call", "sequence": "golive" }`. The full rules for branches, gestures and variables are in [Buttons, gestures and states](https://github.com/alexistb2904/DashHub/blob/main/docs/reference/deck-format.md).

### 8. Icons

Use one of these names for `icon`, `iconOn`, a page or a profile:

`home edit grid mic mic-wave mic-off headphones headphones-off volume volume-off play pause next prev music gamepad chat discord phone-off lock sliders plug bell clock cpu monitor memory disk app folder terminal keyboard mouse globe moon sun cloud cloud-sun rain snow fog bolt drop branch grip repeat variable note layers type puzzle star heart thumb-down thumb-down-fill power camera video record broadcast user bot battery settings alert image plus minus x check trash copy chevron-up chevron-down chevron-left chevron-right bluetooth battery-charging battery-low download upload shuffle wifi speed lightbulb thermometer lock-open door shield tv speaker fire leaf gift user-add coin megaphone trophy flag eye eye-off scissors film timer pulse rotate refresh swap stop group send list map-pin rocket chart cart key window sparkle openai search webcam screenshot bookmark windy snowflake garage sofa water siren walk menu plane backspace shift steam xbox spotify twitch youtube external store wifi-off file-zip fullscreen panel-left panel-right arrow-up arrow-down line-chart pie-chart info devices help palette funnel calendar target api ranking undo redo heart-fill queue playlist-add album history more smartphone computer tablet repeat-one user-follow user-unfollow car github slack reddit epic gog heroic lutris docker elgato googlehome grafana homeassistant hue jellyfin kick kodi obs plex proxmox steelseries sonos deezer applemusic youtubemusic streamlabs tailscale trello uptimekuma star-fill amazon riot battlenet ea ubisoft itch rockstar steering snap-left snap-right blender figma forgejo gitlab jira linear qbittorrent radarr resolve sonarr synology todoist transmission truenas unraid remote dial rewind forward subtitles android apple piano signal`

### 9. Check, then import

Before you hand the file over, check that:

- it is valid JSON with `"format": "dashhub.profile"` and `"version": 1`
- no two widgets on a page overlap and none goes past 16 × 10
- every `type`, `do` and `control` comes from the catalog or the manifest
- every `flow.call` points to a sequence in the file
- every list of channels, devices or entities holds `{ "value", "label" }` objects
- every `first` stack ends with a child that has no condition, and no button used without looking sits in a stack
- labels are short (one or two words fit on a button)

**Without command access**, give the user the whole JSON in one code block, or as a file (`my-hub.json`), and these steps: open DashHub, go to **Editor → Profiles**, click **Let your AI build it** and paste the code there, or pick the file with **Import**. Read the summary, then confirm. Then list the extensions they need to turn on and the fields they need to fill in the editor.

**With command access**, save the file, then preview it and import it:

```
POST http://127.0.0.1:<port>/api/admin/import/preview   (body: the file)
POST http://127.0.0.1:<port>/api/admin/import           (body: the file)
```

The preview lists the pages, the missing extensions and the actions that will arrive switched off. Show that summary to the user and import only after they agree. Never write `deck.json` yourself: the import keeps their current setup safe, and a direct edit doesn't.

After the import, tell the user to open the new profile in the editor and turn on, one by one, the actions marked for review. DashHub leaves them off on purpose: commands, apps, files and links to open, keyboard shortcuts and typing, power, lock and sleep, chat messages, API requests, actions that post, moderate, restart or delete something in another service, and everything from Home Assistant, Google Home and MQTT. The preview lists them under `review`.

### 10. A full example

A home page for someone who listens to music, talks on Discord and codes:

```json
{
  "format": "dashhub.profile",
  "version": 1,
  "profile": { "name": "My day", "icon": "sun", "apps": [], "trigger": "manual" },
  "pages": [
    {
      "id": "home", "name": "Home", "icon": "home", "cols": 8, "rows": 5,
      "widgets": [
        { "id": "clock", "type": "clock", "x": 0, "y": 0, "w": 6, "h": 4 },
        { "id": "player", "type": "media.player", "x": 6, "y": 0, "w": 10, "h": 4, "design": "ambient" },
        { "id": "now", "type": "stack", "x": 0, "y": 4, "w": 6, "h": 2, "mode": "first", "children": [
          { "id": "due", "type": "reminders.list", "showWhen": { "path": "reminders.due_count", "op": ">", "value": 0 } },
          { "id": "weather", "type": "weather.now" }
        ] },
        { "id": "prev", "type": "button", "x": 6, "y": 4, "w": 2, "h": 2, "label": "Back", "icon": "prev", "actions": [{ "do": "media.prev" }] },
        { "id": "play", "type": "button", "x": 8, "y": 4, "w": 2, "h": 2, "label": "Play", "icon": "play", "actions": [{ "do": "media.toggle" }],
          "rules": [{ "name": "Playing", "conds": [{ "path": "media.playing", "op": "true" }], "icon": "pause", "label": "Pause" }] },
        { "id": "next", "type": "button", "x": 10, "y": 4, "w": 2, "h": 2, "label": "Next", "icon": "next", "actions": [{ "do": "media.next" }] },
        { "id": "lock", "type": "button", "x": 12, "y": 4, "w": 2, "h": 2, "label": "Lock", "icon": "lock", "actions": [{ "do": "windows.lock" }] },
        { "id": "shot", "type": "button", "x": 14, "y": 4, "w": 2, "h": 2, "label": "Capture", "icon": "screenshot", "actions": [{ "do": "windows.screenshot" }] },
        { "id": "call", "type": "stack", "x": 0, "y": 6, "w": 6, "h": 4, "mode": "first", "children": [
          { "id": "voice", "type": "discord.voice", "design": "faces", "names": true, "showWhen": { "path": "discord.channel", "op": "true" } },
          { "id": "rings", "type": "rings", "metrics": ["cpu", "ram", "gpu"], "design": "large" }
        ] },
        { "id": "vol", "type": "slider", "x": 6, "y": 6, "w": 2, "h": 4, "control": "windows.volume", "label": "PC", "icon": "volume", "design": "rail", "direction": "v" },
        { "id": "mic", "type": "button", "x": 8, "y": 6, "w": 4, "h": 2, "label": "Mic", "icon": "mic", "actions": [{ "do": "discord.mute" }],
          "rules": [{ "name": "Muted", "conds": [{ "path": "discord.mute", "op": "true" }], "icon": "mic-off", "label": "Muted", "active": true }] },
        { "id": "deaf", "type": "button", "x": 8, "y": 8, "w": 4, "h": 2, "label": "Headset", "icon": "headphones", "actions": [{ "do": "discord.deafen" }],
          "rules": [{ "name": "Deafened", "conds": [{ "path": "discord.deaf", "op": "true" }], "icon": "headphones-off", "active": true }] },
        { "id": "code", "type": "button", "x": 12, "y": 6, "w": 4, "h": 2, "label": "Focus", "icon": "terminal", "actions": [{ "do": "flow.call", "sequence": "focus" }] },
        { "id": "page", "type": "button", "x": 12, "y": 8, "w": 4, "h": 2, "label": "Work", "icon": "chevron-right", "actions": [{ "do": "flow.page", "page": "next" }] }
      ]
    },
    {
      "id": "work", "name": "Work", "icon": "terminal", "cols": 8, "rows": 5,
      "widgets": [
        { "id": "agents", "type": "agents.sessions", "x": 0, "y": 0, "w": 10, "h": 10 },
        { "id": "usage", "type": "agents.usage", "x": 10, "y": 0, "w": 6, "h": 6 },
        { "id": "notifs", "type": "notifications.list", "x": 10, "y": 6, "w": 6, "h": 4 }
      ]
    }
  ],
  "sequences": [
    { "id": "focus", "name": "Focus mode", "actions": [
      { "do": "media.toggle" },
      { "do": "discord.deafen" },
      { "do": "flow.page", "page": "next" }
    ] }
  ]
}
```
