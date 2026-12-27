# HTML widgets

21 custom HTML widgets, ready to share. Each one follows the theme and accent, speaks DashHub's 16 languages, and adapts from a tiny tile to a full screen.

- `<name>.html`: the source of a widget, without its translations.
- `translations.json`: every text in the other 15 languages. The build puts the ones a widget uses in its code.
- `dist/<name>.json`: the code to paste on the site's share page.
- `node build.mjs`: checks every widget and writes `dist/` again. Run it after any change.

| Widget | Summary | Tags | Size | Actions | Needs |
| --- | --- | --- | --- | --- | --- |
| [Live pill](live-pill.html) | The one thing that matters right now, in a pill: reminder, call, stream, music, next event, battery or the time. | status, music, discord, minimal | 6×2 | `media.toggle` `media.next` `media.prev` `discord.mute` | Discord extension for the call and mute button |
| [At a glance](glance.html) | A cookie clock with the few things worth a glance: date, next event, weather, low battery, reminder. | clock, weather, calendar, material | 6×4 | none | nothing |
| [Daily rings](daily-rings.html) | Three goals a day as three rings. Tap to add one, hold to take one back, and they empty every morning. | habits, health, goals, rings | 4×4 | `flow.set` | nothing |
| [Window snap](window-snap.html) | Send the window in front to a half, a corner, the center or the next screen, from a blueprint of your desktop. | windows, pc, multitasking, productivity | 6×4 | `windows.window_place` | nothing |
| [Volume knob](volume-knob.html) | A brushed metal volume knob. Turn it with a finger, the wheel or the arrow keys, tap to mute. | volume, audio, pc, hifi | 4×4 | `windows.volume_step` `windows.mute` | nothing |
| [Console](console.html) | A terminal that sums up your machine and your work: load, agents waiting, red builds, reviews, top processes. | developer, terminal, cpu, github | 6×5 | none | Agents and GitHub extensions for the to-do part |
| [PC pet](pc-pet.html) | A pixel pet that lives in your PC. It sweats, naps, dances and plays depending on what the machine is doing. | pet, pixel art, pc, fun | 4×4 | none | nothing |
| [Lava lamp](lava-lamp.html) | A lava lamp heated by your PC. The harder the processor works, the faster the wax moves. | ambient, cpu, retro, decor | 3×6 | none | nothing |
| [Campfire](campfire.html) | Your Discord call around a campfire: who is there, who is talking, who is muted, plus your mic and headphones. | discord, friends, voice, gaming | 6×4 | `discord.mute` `discord.deafen` | Discord extension |
| [Good time to call](good-time.html) | Friends or colleagues in other time zones, and the next hour when everyone is awake. | timezones, friends, remote, call | 6×4 | none | nothing |
| [Door sign](door-sign.html) | A lit sign for your door: on air, in a call, in a meeting, focusing, or come in. Automatic, or tap to choose. | streaming, remote work, sign, focus | 6×4 | `flow.set` | nothing |
| [Bin day](bin-day.html) | Which bin goes out tonight. Up to four bins, every week or every other week, tap when it is out. | home, bins, recycling, family | 6×4 | `flow.set` | nothing |
| [Guest Wi-Fi](guest-wifi.html) | A Wi-Fi code guests scan to join. Made inside the widget, so your password goes nowhere. | wifi, qr code, guests, home | 6×4 | none | nothing |
| [Egg timer](egg-timer.html) | Runny, jammy or hard: the exact time for your egg, from its size, the fridge and your altitude. | kitchen, cooking, timer, eggs | 6×4 | none | nothing |
| [Front page](front-page.html) | Your feeds, your day and your weather, laid out as a newspaper front page. | news, rss, newspaper, weather | 8×6 | none | RSS feeds extension |
| [Rounds](rounds.html) | An interval timer you can read across the room: huge digits, color blocks, beeps. | workout, hiit, timer, brutalist | 6×4 | none | nothing |
| [Metronome](metronome.html) | A metronome that keeps time with the sound clock. Slide the weight, tap a tempo, pick the beats. | music, metronome, tempo, practice | 6×4 | none | nothing |
| [Dice tray](dice-tray.html) | A dice tray for the table: d4 to d100, tap again to add dice, bonus included. | dice, rpg, board games, tabletop | 6×4 | none | nothing |
| [Golden hour](golden-hour.html) | When the light turns golden or blue, for how long, and which way it falls. | photography, sun, light, outdoors | 6×4 | none | nothing |
| [Orrery](orrery.html) | The planets where they really are today, what you can see tonight, and a slider through the year. | astronomy, planets, space, sky | 6×4 | none | nothing |
| [Noise box](noise-box.html) | Rain, waves, a fan or brown noise, made on the spot, with a sleep timer and a volume dial. | sleep, focus, sound, noise | 6×4 | none | nothing |

## Good to know

- Timers and sounds go on when you swipe to another page. A change of profile unloads the page: from the first DashHub after 0.5.3, sounds go on, and Egg timer, Rounds, Noise box and Metronome find their state again.
- The same version lets the owner choose where the sound comes out, and lets Volume knob send an exact value. On older versions, the widgets fall back to what those can do.
- Guest Wi-Fi keeps the password in its settings: share the file from `dist/`, not a tile you have filled in.
- Daily rings and Bin day keep their state in DashHub variables (`rings_*`, `bins_out`), and Door sign in `door_sign`, so every screen shows the same thing.

## Fonts

Embedded as subsets, all under the SIL Open Font License 1.1: Barlow Condensed (Door sign), Rubik Mono One (Rounds), Abril Fatface (Front page), JetBrains Mono (Console).
