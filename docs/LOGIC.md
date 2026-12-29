# Logic, gestures, states and automations

This document describes how `data/deck.json` records what a button does, and what the server does with it. The editor, the Hub and the server all follow this format.

## An action

```json
{ "do": "discord.mute", "off": true, "note": "also mutes the stream mic" }
```

- `do`: the action, `<plugin>.<action>`. The other keys are its settings.
- `off`: the action is turned off. It stays in the list but doesn't run (the switch on its card in the editor).
- `note`: a free comment, never run.

## A button's gestures

```json
{ "type": "button", "actions": [], "holdActions": [], "doubleActions": [] }
```

- `actions`: short press.
- `holdActions`: long press. Its duration is set by `holdTime` (in seconds, from 0.3 to 3, 0.6 by default). While the finger is down, a ring fills around the icon. A tap and a successful long press also make the key bounce (none of that with reduced motion, except the ring).
- `doubleActions`: double tap. When this list is empty, a short press fires right away. When it isn't, the Hub waits 250 ms for a second tap before running the short press.

The Hub sends `POST /api/press/<widget>?gesture=tap|hold|double` (`?hold=1` is still understood).

`confirm`, `holdConfirm` and `doubleConfirm` set what each gesture asks before it runs: `none` (the default), `tap` (a Run or Cancel dialog on the screen) or `pin` (the deck's PIN code, typed on a keypad). A gesture with no actions of its own runs the tap's, and asks what the tap asks. The PIN code is checked by the PC: without the right code in the body (`{"pin": "1234"}`), the press runs nothing and answers `"pin": "ask"`, `"wrong"`, `"locked"` (5 wrong codes block every PIN button for a minute) or `"unset"` (no PIN code chosen yet, in Settings > General). The code is kept hashed in `data/pin.json`, never in the deck. Automations never ask for it. On a Stream Deck, `tap` turns the key into "Press again" for four seconds, and a second press runs it. A key can't type a code, so its PIN gestures don't run.

## Conditions

A condition checks a variable of the live state (`media.playing`, `discord.mute`, `vars.stream_live`…):

```json
{ "path": "system.cpu", "op": ">", "value": "80" }
```

Operators: `true`, `false`, `==`, `!=`, `>`, `<`, `>=`, `<=`, `contains`. Several conditions combine with `"join": "and"` (all true) or `"join": "or"` (at least one).

`value` can hold a value in braces, with one operation on it: `{ "path": "clock.minute", "op": ">=", "value": "{run.minute + 20}" }`. The same goes for every text that accepts values: `{vars.price * 1.2}`. The operations are `+`, `-`, `*` and `/`, with a number on the right. A missing value or a division by zero gives an empty text.

On `system.focus`, `==` and `!=` ignore a final `.exe` or `.app`.

## If, Else if, Else

```json
{
	"do": "flow.if",
	"branches": [
		{ "join": "and", "conds": [{ "path": "vars.stream_live", "op": "true" }], "then": [] },
		{ "join": "or", "conds": [{ "path": "system.cpu", "op": ">", "value": "80" }], "then": [] }
	],
	"else": []
}
```

The first branch whose conditions are true runs (If, then each Else if). Otherwise, `else` runs. The older single-condition form (`path`, `op`, `value`, `then`, `else`) is still understood.

## Repeat, wait

```json
{ "do": "flow.repeat", "times": 3, "actions": [] }
{ "do": "flow.delay", "ms": 500 }
```

`times` goes from 1 to 50. `ms` goes up to 10,000.

With `until`, a repeat runs its actions, checks the conditions, and starts again until they are true. `times` is then ignored. It ends after an hour in any case, and as soon as an action fails. Starting the same loop again, with a second press of its button for example, ends it too:

```json
{ "do": "flow.repeat", "until": { "conds": [{ "path": "loop.seconds", "op": ">=", "value": "60" }] }, "actions": [] }
```

`flow.stop_automation` stops a running automation (`automation` is its id). With an empty id it stops all of them, and every loop a button or a sequence started.

## Keys and clicks

```json
{ "do": "keyboard.hotkey", "keys": "ctrl+c" }
{ "do": "keyboard.hotkey", "keys": "a+e", "hold": 1.5 }
{ "do": "mouse.click", "button": "left", "spot": { "x": 812, "y": 440 }, "keys": "ctrl" }
```

- `hold`: how long the keys stay down, in seconds, 30 at most.
- `spot`: the point of the screen to click. Without it, the click lands where the mouse is.
- `keys` on a click: the keys held during it, among `ctrl`, `shift`, `alt` and `win` (`cmd` on a Mac).

**Record what I do**, in any list of actions, writes these for you. DashHub notes each key and each click, with the position of the mouse if you want it, and the time between them. You then keep those pauses, set the same one everywhere or drop them, and click any of them to type another length. F10 stops the recording from any app.

- A recording lasts 5 minutes or 200 steps at most. The wheel and drags are not recorded. A modifier pressed alone, such as Win, is.
- It only works in an editor open on the PC itself, and the shortcuts of your automations rest while it runs.
- The recording stays in the memory of DashHub on this PC, and leaves it a few seconds after the end. What you add to the list is saved with your pages, so don't type a password.
- Wayland does not tell apps where the mouse is, so the clicks are recorded without a position there.

## Variables

```json
{ "do": "flow.set", "name": "stream_live", "op": "toggle" }
{ "do": "flow.set", "name": "deaths", "op": "add", "value": "1" }
{ "do": "flow.set", "name": "scene", "op": "set", "value": "Game" }
```

Variables are published in the state under `vars` (`vars.stream_live`) and kept in `vars.json` in the data folder. `"true"` and `"false"` become booleans, and a number becomes a number. A label can show them: `{vars.deaths} deaths`.

## API requests

API requests live in `deck.json` under `apis`, and the editor builds them under **Automations and APIs**, on the **API requests** tab. The [guide on the site](https://dashhub.alexistb.com/docs/api-requests) covers paths, fields, JavaScript and widgets. A request runs on its own (`every` seconds, `open` when a page that reads it opens) or, with `"manual": true`, only when an action sends it:

```json
{ "do": "api.run", "source": "user" }
```

After each answer, the value it keeps is published as `api.user` and the outcome as `api_status.user`:

- `ok`: true when the API answered with a status below 400, `status`: the response code (0 when the request couldn't be sent), `error`: the message when it failed.
- `at`: when the last answer came, in seconds since 1970, so a "value changes" trigger on `api_status.user.at` runs on every answer. `ms`: how long the API took.

When a request fails, `api.run` reports an action error and the next actions still run, so a `flow.if` can check `api_status.user.ok`. The address, the headers and the body accept variables in braces, which lets a second request use the first one's answer:

```json
"apis": [
	{ "name": "user", "url": "https://api.example.com/user", "manual": true },
	{ "name": "ping", "method": "POST", "url": "https://api.example.com/users/{api.user.id}/ping", "manual": true }
]
```

```json
[
	{ "do": "api.run", "source": "user" },
	{
		"do": "flow.if",
		"branches": [{ "conds": [{ "path": "api_status.user.ok", "op": "true" }], "then": [{ "do": "api.run", "source": "ping" }] }],
		"else": [{ "do": "flow.set", "name": "error", "op": "set", "value": "unavailable" }]
	}
]
```

`api.refresh` runs one request by name, or every request that isn't manual when `source` is empty.

### Decks from before 0.3.1

DashHub 0.3.1 removed the HTTP extension. When DashHub loads a deck or imports a profile, each `http.request` and `http.get_json` action becomes a manual API request sent by `api.run`, and the variables follow:

| Before | After |
|---|---|
| `http.<name>.value` | `api.<name>` followed by the old `path` |
| `http.<name>.json`, `http.<name>.text` | `api.<name>` |
| `http.<name>.status`, `.ok`, `.error`, `.at` | `api_status.<name>.status`, `.ok`, `.error`, `.at` |
| `http.<name>` from "Read a JSON value" | `api.<name>` |

A request without a name gets one, such as `request_2`. `.text` no longer holds the raw text when the answer is JSON.

## A button's states

```json
{
	"type": "button",
	"label": "Mic",
	"icon": "mic",
	"rules": [{ "name": "Muted", "path": "discord.mute", "op": "true", "label": "Muted", "icon": "mic-off", "color": "#6b1a22", "active": true }],
	"cycle": false
}
```

- The default state is the button's own look. Each item in `rules` is one more state, with its name, its look, and the condition that turns it on (tied to a variable). The first state whose condition is true is shown.
- `cycle: true`: the conditions are ignored, and each short press moves to the next state (the default, then each state, then the default again). The server keeps the current state in `state.states[<widget>]` (0 for the default).

### Several texts on one button

A button shows up to 4 texts at once. Each one has its own variables, position, size and color:

```json
{
	"type": "button",
	"label": "CPU",
	"labels": [
		{ "text": "CPU" },
		{ "text": "{system.cpu} %", "pos": "bottom", "size": "l", "color": "oklch(0.85 0.13 140)" }
	],
	"rules": [{ "path": "system.cpu", "op": ">", "value": "85", "label2": "{system.cpu} % hot" }]
}
```

- `pos` is `auto` (under the icon, the default), `top`, `middle`, `bottom`, `top-left`, `top-right`, `bottom-left` or `bottom-right`. `size` is `s`, `m`, `l` or `xl`.
- `label` is always the first text. A button without `labels` keeps working as before, with its single text.
- A state replaces the first text with `label`, and the others with `label2`, `label3` and `label4`. An empty value keeps the default text.

## Conditional display

`showWhen` (a condition, or several with `conds` and `join` as above) hides the item on the Hub while it's false. Its space doesn't stay empty: a visible neighbour that shares a whole edge with it takes it over. DashHub looks left then right first (same row, same height), then above then below (same column, same width). `giveTo` (`left`, `right`, `above` or `below`) tries that side first, and the editor offers it as "Its space goes to". A stack whose widgets are all hidden counts as hidden too. With no such neighbour, the space stays empty. The saved deck doesn't change: only the display adapts.

An example from the default pages: the Leave key only shows during a voice call (`discord.channel` is true). Outside a call, the Headset key on its left widens.

## Automations

Chains that run without a button, in `deck.json`:

```json
"automations": [
  {
    "id": "a1b2c3d4", "name": "Evening stream", "enabled": true,
    "trigger": { "kind": "time", "at": "18:00", "days": [1, 2, 3, 4, 5] },
    "actions": []
  }
]
```

Triggers (`trigger.kind`):

- `time`: every day at `at` (the PC's time, 24-hour clock), only on the days in `days` (1 is Monday, 7 is Sunday, empty for every day).
- `interval`: every `every` minutes (1 to 1440), counted from when DashHub starts or the automation is turned on.
- `when`: when its conditions (`conds`, `join`) become true. They have to have been false before: staying true doesn't run it again. With `hold` (seconds), they must stay true that long first.
- `change`: each time the value at `path` changes, for example `media.title` or `system.focus`. The first value seen after startup doesn't count.
- `timer`: when a countdown timer reaches zero, or a timer set to **Until a date** reaches its date. `timer` is the widget id, empty for any timer. The PC keeps each timer's end time, so it fires even when no screen shows it. A timer that ended while DashHub was off does not fire later.
- `keys`: when a shortcut is pressed, in any app. `keys` is one key or several held together, with or without modifiers (`f8`, `ctrl+f1`, `a+e`), written like the Keyboard action writes them. `count` (1 to 9) asks for that many presses in a row, each within 0.4 s of the one before. With `hold` (seconds, 30 at most), the keys must stay down that long.
- `click`: when a mouse button is clicked, in any app. `button` is `left`, `right`, `middle`, `back` or `forward` (the two side buttons of a five-button mouse), or `button6` to `button16` on Linux and macOS. `count` and `hold` work as for `keys`, and `keys` lists what is held during the click: modifiers (`ctrl+alt`), other keys, or other buttons (`mouse:right`).
- `start`: when DashHub starts, once the plugins are ready.

Optional fields, for every trigger:

- `only`: conditions (`conds`, `join`) checked when the trigger fires. The run is skipped unless they are true.
- `cooldown`: seconds that must pass between two automatic runs.
- `also`: a list of other triggers. Any of them starts the automation. A Vision trigger can only be the first one.
- `repeat`: runs the actions in a loop. See below.
- `tell`: shows a notification when the automation runs, and for a loop when it starts and when it stops. `screens: true` shows it on every screen, or only on those in `ips`. `pc` is `toast` for a system notification, or a place on the desktop (`top-left`, `top-right`, `center`, `bottom-left`, `bottom-right`). `text` is an optional message, with values in braces.

### Loops

```json
"repeat": { "mode": "until", "pause": 0.5, "conds": [{ "path": "loop.times", "op": ">=", "value": "10" }] }
```

- `again`: the actions repeat until the trigger fires a second time. Ctrl + click can press a key over and over until the next Ctrl + click.
- `held`: they repeat while the keys or the button stay down. The round in progress always finishes, so a quick press runs the actions once.
- `until`: they repeat until the conditions are true, or until the trigger fires again. The conditions are checked after each round.

`pause` is the time between two rounds in seconds, 0.05 at least. A loop also ends when an action fails, when you change or turn off the automation, and with the Stop button in the editor.

### Values of a run

Inside an automation, conditions and texts can read these. The sequences it calls can too.

| Path | Value |
| --- | --- |
| `run.time`, `run.minute` | When this run started, as `18:05` and as a minute of the day. |
| `run.seconds` | Seconds since then. |
| `run.count` | Runs since DashHub started, this one included. |
| `run.last_time`, `run.last_seconds` | When the run before started, and how many seconds ago. |
| `run.name` | The name of the automation. |
| `loop.times`, `loop.seconds` | Rounds done and seconds spent in the loop. |

An automation that is still running is never started a second time. Triggers are checked once a second, so a `change` that flips back within that second is missed. `keys` and `click` are not polled: they run as soon as the press arrives.

### PC readings

The Hardware extension only reads what a widget, an automation or the open editor uses, and an enabled automation that reads `system.*` keeps it reading with no screen connected.

| Path | Value |
| --- | --- |
| `system.top_cpu`, `system.top_ram` | The 10 busiest apps by CPU or by memory, grouped by name: `name`, `cpu` (% of the whole PC), `ram_mb`, `count`. `system.top_cpu.0.name` is the busiest one. Read every 3 seconds. |
| `system.cores_load`, `system.core_max` | Load of each core and of the busiest one, in %. |
| `system.cpu_mhz`, `system.cpu_mhz_max` | Current and top processor clock. Windows and Linux. |
| `system.cpu_watts` | Processor package power. Linux when the kernel lets users read RAPL, Windows while LibreHardwareMonitor runs, which also gives `system.cpu_temp`. |
| `system.gpu_watts`, `system.gpu_watts_max`, `system.gpu_mhz` | Graphics card power, power limit and clock, also per card under `system.gpus`. NVIDIA on Windows and Linux, AMD on Linux. |
| `system.on_battery`, `system.pc_battery`, `system.pc_battery_seconds` | Laptop battery: unplugged, charge in % and time left. |
| `system.disk_read`, `system.disk_write` | Disk activity in MB/s. |
| `system.uptime_seconds` | Time since the PC started. |

### Keyboard and mouse triggers

With `keys` and `click`, DashHub works as a macro tool: three clicks on the wheel, Ctrl + F1 or A + E together can run any list of actions. Add an `only` condition on `system.focus` to keep a macro to one app.

- DashHub listens without taking anything: the key or the click still reaches the app in front. Pick a shortcut that app doesn't use.
- Letter shortcuts follow the focused app’s layout on Windows, the active input source on macOS, and the active XKB group on X11. KDE Wayland updates shortly after KWin reports a switch. On other Wayland desktops, DashHub uses the configured default layout.
- Modifiers must match exactly. `ctrl+f1` does not run on Ctrl + Shift + F1.
- When two automations use the same press with different counts (one press and two presses, say), the shorter one waits 0.4 s to see whether the press goes on. A press used by one automation only runs at once.
- Holding a key down counts as one press.
- When several shortcuts match, the one with the most keys wins: A + E does not also run the one on E.
- A shortcut made of letters alone runs at once when they go down together, and otherwise after they have stayed down for 0.15 s. Typing fast, where two letters overlap for an instant, does not set it off.
- When the same keys have both a press and a hold, the press runs when you let go.
- Keys and clicks sent by DashHub itself (the Keyboard and Mouse actions) never trigger an automation. On Windows this covers every program that injects input, such as a remapping tool.
- Pointer movement never triggers anything. Linux and macOS do not even report it to DashHub. Windows has no way to send clicks without it, so while the mouse moves DashHub wakes about 30 times a second, checks what piled up in one read, and a click is seen at most 30 ms late.
- Windows reports five mouse buttons. A mouse with more (DPI or thumb buttons) handles the others itself or through its own software: give them a key there, F13 to F24 are free on most keyboards, and use a `keys` trigger.
- DashHub compares each press with the ones your automations wait for and keeps nothing else. No key is stored or sent anywhere, except during a recording you start yourself (see [Keys and clicks](#keys-and-clicks)).

The listener only runs while an enabled automation has one of these triggers, and the mouse is only listened to while one of them is a `click`.

| System  | How it listens                                              | Cost                                                                                                                        |
| ------- | ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Windows | Raw Input, on a queue of its own, never in the input path   | nothing while idle. With a `click` trigger, 0.3% of one core while a 1000 Hz mouse moves and 0.5% at 8000 Hz           |
| Linux   | the event devices, read without grabbing them               | pointer motion is filtered by the kernel (4.4+). KDE Wayland also checks the active layout while the listener is enabled. |
| macOS   | a listen-only event tap for key presses and button presses  | nothing while idle. macOS never calls it for pointer movement                                                               |

`python apps/server/benchmarks/bench_input_watch.py` repeats the Windows measurement. Linux needs a permission, see [LINUX.md](LINUX.md). macOS needs Accessibility, see [MACOS.md](MACOS.md). When DashHub cannot listen, the automation shows it as a failed run.

`POST /api/admin/automation/<id>/run` runs an automation right away (the editor's Run button). It skips `only` and `cooldown`. `GET /api/admin/automations/activity` returns the last 60 runs since startup (`id`, `name`, `at`, `ms`, `source` as `trigger` or `manual`, `errors`) and the ids of the ones running now.

`flow.notify` shows a banner on the hub. Its `title` and `body` accept values in braces, like `{system.cpu}`.

`flow.pc_notify` shows a notification on the PC. It can ask a question with 1 to 3 buttons, each with its own actions:

```json
{
	"do": "flow.pc_notify", "title": "Run the backup?", "timeout": 60,
	"buttons": [{ "label": "Yes", "actions": [] }, { "label": "Later", "actions": [] }]
}
```

A click runs that button's actions, as if they came after the notification in its list, and sets `flow.answer` (the button's text), `flow.question` (the title) and `flow.at` (when). An automation on `change` of `flow.at` sees every answer. After `timeout` seconds (5 to 600, 60 by default) a click no longer counts. Windows shows the buttons in its toast, Linux through the desktop's notification server, macOS in a small window of the DashHub app. A DashHub server can't send buttons that carry actions to a linked PC.

The editor opens automations as a page of their own (`/edit#automations`), with sequences, a template gallery and the activity log. Templates live in `apps/ui/src/editor/automations/templates.ts`. An automation made from one starts paused with `"review": true`.

## Sequences

A sequence is a named action list that any button, gesture or automation can call. Change it once and every caller follows.

```json
"sequences": [
  { "id": "s1", "name": "Go live", "actions": [ { "do": "obs.scene", "scene": "Starting" }, { "do": "flow.delay", "ms": 5000 } ] }
]
```

`flow.call` runs one: `{ "do": "flow.call", "sequence": "s1" }`. It goes through the same engine as any action, so Wait, If and Repeat work inside, and the usual depth limit applies. A sequence can call another one, but not itself, directly or through others: DashHub refuses to save a deck with such a loop. A call to a sequence that was deleted does nothing and reports that the sequence no longer exists.

In the editor, **Save as sequence** under an action list turns it into a sequence and replaces it with a call. The **Sequences** tab of the automations page lists them, with how many places call each one.

## Profiles

A profile groups pages. Screens on a profile show only its pages, and **All pages** shows everything.

```json
"profiles": [
  { "id": "p1", "name": "Stream", "icon": "video", "pages": ["home", "obs"], "apps": ["obs64.exe", "obs", "OBS.app"], "trigger": "foreground" }
]
```

**Editor → Profiles** sets the trigger for each profile.

- **Foreground** (`foreground`) switches while a listed app is in front, then returns to the previous selection.
- **Fullscreen** (`fullscreen`) requires the app to be in front and fullscreen. It takes precedence if the app also matches a foreground profile.
- **On launch** (`launch`) selects the profile when a listed app starts and keeps the selection after it closes. Apps already running when DashHub starts watching establish the initial state.
- **Manual** (`manual`) leaves selection to the screen.

Automatic switching is on by default. Each screen can disable it or lock its current profile from the profile button in the side rail. A switch waits for five seconds after a touch and while a sheet or agent approval is active. Foreground changes must appear in two consecutive checks of the screen (every 0.4 seconds at the default reaction speed, from 0.25 to 3 seconds depending on the speed chosen in Settings). When the foreground is temporarily unknown, the screen keeps its current profile.

DashHub uses process or app names. The foreground name is available as `system.focus` and the fullscreen state as `system.fullscreen` when the desktop reports it. App names match with or without `.exe` and `.app`. The timer keeps counting when a profile hides its page during the current dashboard session.

| Desktop | How DashHub finds the app in front |
|---|---|
| Windows | The Win32 foreground window and its monitor bounds. Windows reports each new window in front as it happens. |
| macOS | `lsappinfo` identifies the front app. Fullscreen uses the window's Accessibility attribute and requires the applicable System Events and Accessibility permissions. |
| Linux, X11 | `xprop` reads the active window and its fullscreen state, and `xprop -spy` reports each new active window as it happens. `xdotool` supports foreground detection as a fallback. |
| Linux, KDE Plasma on Wayland | A KWin script reports the active window and its fullscreen state as they change. |
| Linux, Sway and Hyprland | `swaymsg` and `hyprctl`. Sway's window events and Hyprland's event socket report focus and fullscreen changes as they happen. |
| Linux, GNOME on Wayland | The [Focused Window D-Bus](https://github.com/flexagoon/focused-window-dbus) extension reports the foreground app. Its current response omits fullscreen. |
| Other Wayland compositors | On-launch and manual profiles are available. |

Only Windows has been tried on a real desktop so far. The others are written from each tool's documented output and still need a real test.

## Import and export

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

`automations` and `sequences` hold what is attached to the profile (`profile.automations` and `profile.sequences` list their ids), plus the sequences the pages and automations call, followed through calls inside them. **Export every page** takes them all. Vision automations are left out, and so are the screen addresses. `requires` lists the extensions its actions use. The export is strict and doesn't rely on a list of names. Settings fields of kind `secret` are left out. For an API request, the URL keeps its host and the plain lowercase words of its path (version numbers and `{vars}` references too), and loses credentials, the fragment, every query value and any other path part, since a token can sit in the path. Header values, the body and scripts are emptied or dropped, and a URL that can't be cleaned becomes `https://reconfigure.invalid`. For an action, only the fields the action declares are kept, and its free text (`text`, `command`, scripts and so on) is dropped. The title and body of a message shown on a screen or on the PC, and the text of `tell`, are kept unless they hold an address or a long code. Anything dropped is listed in the item's `todo` array, for example `"todo": ["url", "headers"]`. The source profile isn't modified.

`POST /api/admin/import/preview` reads a file without changing anything, and `POST /api/admin/import` adds it. Both accept this format and a whole `deck.json` from an older version, and refuse a newer `version`. Import never runs anything. It gives every page, widget, sequence, automation and profile a new id, and follows the references between them, so nothing in your deck gets replaced, and it marks with `"off": true, "review": true`:

- actions that run commands, open apps, change the power state or type text (`windows.command`, `windows.open`, `windows.app`, `windows.power`, `keyboard.text`)
- Home Assistant actions that can reach any device or service (`homeassistant.entity`, `homeassistant.service`, `homeassistant.command`, `homeassistant.set_level`, `homeassistant.area`, `homeassistant.option`, `homeassistant.event`, `homeassistant.assist`), since a lock or an alarm can hide behind them
- actions from extensions this PC doesn't have

Imported API requests arrive with `"enabled": false, "review": true`, and so do automations. With `?automations=1`, `POST /api/admin/import` turns on the automations that only show messages, change page or profile, set variables, play a sound, or act on timers, the brightness, the volume and the music. Any other action holds the automation until it is approved, even inside a sequence or an automation it starts. Turning one on in the editor clears `review`. An action or API request that has a `todo` list is always marked for review, and the editor asks for the missing values before it can be turned on.
