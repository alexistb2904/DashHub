# Stream Deck

DashHub can put its buttons and widgets on the keys of an Elgato Stream Deck. It talks to the device over USB, the same way the Elgato app does, so only one of the two can use the keys at a time.

It was built against a simulated Stream Deck MK.2 and a simulated Stream Deck +, then tried on a real Stream Deck, where it works. The table at the end lists what the automated tests cover.

## Set it up

Stream Deck support is an extension, off until you turn it on. While it's off, DashHub doesn't look for a Stream Deck at all and the editor has no Stream Deck tab. Picking Stream Deck in the setup assistant turns it on. Otherwise, turn on "Stream Deck" in the extensions, and the tab appears in the editor.

1. Open the editor and pick Stream Deck in the switch at the top (next to Screens).
2. Plug the Stream Deck in. DashHub shows the model it found and its grid. Without a device, pick the model in the list, or choose "Another model" and set the columns and rows yourself.
3. Choose the first page: a ready-made one (PC controls is the default) or a blank page. Then press "Create the profile". The keys appear as a grid, one square per key.
4. Add buttons and widgets from the library. Drag an item to move it, and drag an edge to spread it over more keys.

On a first install, the setup assistant offers Stream Deck next to the screens. Pick it there and DashHub creates the profile when you finish, then opens the editor on its keys.

Stream Deck pages live in the same deck as your screen pages. They use the same actions, sequences and states, and they are saved, exported and imported with the rest. Screens never show them.

A profile can have several pages. The action that changes page, placed on a key, moves the Stream Deck between them (next, previous, or a page you pick).

The page panel also lists ready-made pages: PC controls, Music, This PC and Focus, plus Discord voice and Live with OBS when those extensions are set up. A click adds the page, laid out for your grid. With dials it also gives them a job (volume, music, brightness, pages). Everything on it can be changed afterwards.

The page panel also has the settings of the device itself:

- "Key brightness". DashHub applies it when it takes the device, and again each time you move it.
- "Theme of the keys". See [The theme on the keys](#the-theme-on-the-keys).
- "Buttons that ask for a PIN". See [PIN codes](#pin-codes).
- "Turn the keys off". After 5, 10, 30 or 60 minutes without anyone at the PC, or as soon as the PC is locked, the keys go dark. The first press lights them up again and does nothing else, so you never press a key you can't read.

## What each widget shows

One key is a small picture of its own. Text never runs across the gap between two keys. Only bars and curves continue from one key to the next. When a widget covers several keys, the first key says what it is and how much, and the others draw it.

| Widget | On one key | On several keys | Pressing a key |
| --- | --- | --- | --- |
| Button | Icon, text and live state | The icon and the text take a key each | Tap, long press and double tap, as on a screen |
| Slider | A ring with the level | A plus key and a minus key, the level fills the keys between them | Plus and minus change the level by 5 %, and keep going while held. The middle key mutes. On a single key, a press mutes and a long press opens the level on all the keys |
| Timer, Pomodoro | Time left and a bar | A play or pause key, then the time | A press starts or pauses, a long press resets. A long press on a timer that hasn't started opens a number pad for its duration |
| Clock | The time and the date | Hours, minutes, seconds and the date on a key each. The analog, hour, words and binary styles have their own layout | None |
| World clock | The first city | One city per key | None |
| Gauge | A ring | The value, then a bar across the other keys | None |
| Value, Text | The text | The words spread over the keys | None |
| Graph, Stat, Line chart, Bar chart | The value and a small plot | The value, then the plot across the other keys | None |
| Pie chart | The donut | The donut, then one key per slice | None |
| Ranking, Funnel | The first row | One row per key | None |
| Calendar heatmap | Seven weeks | Seven weeks per key | None |
| Goal | A ring | The ring, then the value and the target | None |
| PC load rings | One ring | One ring per key | None |
| Now playing | The cover | Previous, play or pause, next. With more keys: the cover, the title, the artist and the position | Each control key runs its command. On a single key: press to play or pause, press twice for the next track, hold for the previous one |
| Discord voice controls | The mic | Mic, headphones, leave | Each key runs its command. On a single key: press for the mic, press twice for the headphones, hold to leave |
| Discord mixer | The first person | One person per key, with their volume | A press mutes that person for you, a long press opens their volume |
| Discord voice channel | Who is speaking | One person per key, with a green ring while they speak | Your own key mutes you |
| Discord server voice channels | The first channel | One channel per key, with the number of people in it | Joins the channel |
| Discord channel messages | The last message | The author, then the message | None |
| Discord soundboard | The first sound | One sound per key | Plays the sound |
| Soundboard | The first sound | One sound per key | Plays the sound, or stops it while it plays |
| Web page, Custom HTML, other extensions | An icon and a name | The same | None |

In the library, a "Simplified" badge marks widgets that show less than on a screen, and "Not interactive" marks the ones that only show their name. Hover a widget to see how it will look on keys before you add it.

Things that work differently from a screen:

- The Pomodoro chime at each switch is played by the screens. With a Stream Deck alone there is no chime. A timer's end sound still plays.
- World clock cities use the time zone's own name (Kolkata, Toronto), and dates are written in numbers (15/12).
- A press that fails shows the reason on its key for three seconds.

### Gestures

- **Hold a key.** While you hold a key that has a long press, a bar fills at the bottom of it, so you can see when to let go.
- **Press twice.** Both presses count as one gesture when the second comes right after the first. A key with a double press waits a moment before it runs its single press.
- **Hold for a level.** A button with a slider on its long press, a light, a Sonos room or a mixer line opens a level on all the keys: minus, plus, ready steps (0, 25, 50, 75, 100 %) and a key to close it. It closes by itself after 20 seconds.
- **Long lists.** When a list has more rows than keys, the last key shows the next rows and says where you are (1/3). On a single key, a long press does it, or a double press when the long press already sets a level.

### PIN codes

A button that asks for a PIN works on the keys too. Choose how in the page panel:

- "Type the PIN on the keys", the default. The keys turn into a number pad until you press the check key. Five wrong codes lock the PIN for a minute, on the keys and on the screens alike. A Stream Deck Mini, Neo or + has too few keys for the ten digits, so an arrow key switches between them, and the last key shows what you typed and confirms it.
- "Hold the key for 3 seconds". Quicker, but anyone near the keys can do it. Choose it when the PIN is only there to avoid a press by mistake.

The screens keep asking for the PIN either way.

### The theme on the keys

The keys wear the theme of your screens: its colours, its light or dark version, the roundness of its corners, its font, the transparency of its tiles and its wallpaper, which spreads over the whole Stream Deck. When an automation or a scene changes the theme, the keys follow.

To give the keys their own look, pick another theme in "Theme of the keys". Each item can also have its own background colour or picture, corners, transparency, text colour and icon colour, as on a screen.

A font you uploaded shows on the keys when it is a TTF or OTF file. With any other font, the keys use the closest one the PC has.

### Lyrics

The Lyrics widget of the Now playing extension works on keys and on the touch strip. It shows the line being sung, and the next one under it in grey. On the touch strip or a single key the line wraps as one text. Spread over several keys, each key takes whole words, so the gaps between keys never cut a word, and the last row shows the next line. The keys change when the next line starts, not on the next second. The lyrics are the ones the screens use, looked up once for both.

### The look on the keys

On a Stream Deck page, widgets that show more than their name have a "Look on the keys" setting:

- "Large and clear", the default: big text and icons on the plain tiles of the theme.
- "Styled": the cover, blurred, or your accent colour fading to black behind the keys, round buttons with the main one in the accent colour, and a vinyl record that turns while the music plays.

Styled keys are smaller and less readable from afar. That's why it's a choice per widget.

### Extension widgets

Most widgets of the bundled extensions have keys of their own:

- players (Spotify, Sonos, Plex, Kodi, Home Assistant, Google Home, Jellyfin) and radio stations
- lights, rooms, scenes and mixers
- meetings, slides, TV remotes and MIDI pads
- lists (notifications, reminders, pull requests) and counters
- PC sensors, game servers, monitors, market prices, the weather and race data

Where the screen widget reacts to a tap, its keys do too (a scene to switch, a light to toggle, a reminder to tick). A few widgets show only their name: camera and video pictures, web pages, track maps, and lists the screens load on demand (Spotify library and search, activity charts). Extension authors can describe their own keys: see "Stream Deck keys" in [PLUGINS.md](PLUGINS.md).

## Dials and the touch strip

On a Stream Deck +, the editor shows the touch strip under the keys and the four dials under the strip, where they are on the device.

Each dial is set per page. Click a dial and choose what it does on that page:

| Job | Turning | Pushing | On the strip above it |
| --- | --- | --- | --- |
| Follows the item above it | Acts on the item placed above it: sets a slider, skips tracks on a player, sets the level of a light or a mixer line, changes the duration of a timer that hasn't started, runs the Left and Right actions of a button | Mutes a slider, plays or pauses a player, presses a button | The item itself |
| Sets a level | Changes the level by 2 % per click (PC volume, screen brightness, or any other level) | Mutes, when the level has a mute | The icon, the name, the value and a bar |
| Controls the music | Next or previous track, one track per turn | Play or pause | The cover and the title |
| Turns the pages | Next or previous page | Nothing | The name of the page |
| Runs your own actions | An action list for each click to the left, another for the right | Tap, long press and double tap, each with its own list | The icon and the text you set |

Drag an item from the library onto the strip to show it there. It takes one dial's width, and you can drag its edge to spread it above several dials. An item on the strip hides the picture of the dials under it. A dial that still follows the item above it then acts on that item.

Touching the strip presses what is shown there. On a slider, the left half lowers and the right half raises. A long touch counts as a long press. A swipe along the strip changes page, to the left for the next one.

On a Stream Deck Neo, the two touch keys turn the pages and the small screen shows the page name and the time.

## DashHub and the Elgato app

The Elgato app and DashHub both draw on the keys and read the presses, so they cannot share a Stream Deck. DashHub checks two separate things and shows both above the keys:

- whether the Elgato app is running
- whether DashHub can actually open the device over USB

While the Elgato app is running, DashHub writes nothing to the device, even if it could open it. You then get three choices:

- "Close the Elgato app". DashHub closes it (and the plugins it started), then takes the keys. If the system refuses, quit it yourself as below.
- "Keep the Elgato app". DashHub stays away from the device until you change your mind, including after the Elgato app is closed.
- "I quit it, try again". Quit the Elgato app yourself first: right click its icon near the clock, then Quit. Closing its window is not enough, it keeps running in the notification area.

DashHub closes the Elgato app only when you press that button. It never reads or writes Elgato profiles. They are files that belong to the Elgato app and DashHub does not touch them.

If another program holds the device and the Elgato app is not running, DashHub says the USB access is refused and tries again every few seconds.

Unplugging and plugging back needs nothing from you. DashHub lets go of the device, then repaints every key when it comes back.

## What DashHub does to the device

DashHub sends pictures (keys, touch strip, the Neo's small screen) and the brightness level, and reads key presses, dial turns and touches. That is all. It does not change the boot logo, the firmware or anything stored on the device. When DashHub lets go of the device (you remove the profile, or DashHub quits), it asks the device to show its own logo again. When the Elgato app starts while DashHub is driving, DashHub stops at once and leaves the keys as they are, so it does not draw over what the Elgato app is about to show.

A Stream Deck with no Stream Deck page in DashHub is never opened for writing.

Elgato documents the USB protocol and states that using it is at the user's own responsibility and risk. The protocol pages are at <https://docs.elgato.com/streamdeck/hid/intro/>.

## Supported models

The MK.2 (15 keys) is the main target. The Stream Deck + (8 keys, 4 dials, touch strip) is driven in full. The library DashHub uses also knows the Mini, the XL, the Neo and the + XL (36 keys, 6 dials), and DashHub lists them. The automated tests cover the MK.2 and the +. The other models were not checked one by one.

On the + XL, the strip and the six dials take the first six columns of the editor, which does not match where they sit on the device. The Stream Deck Studio is not supported: its keys are not square and its dials have no strip. The Pedal has nothing to draw on and was not looked at.

DashHub drives one Stream Deck at a time, the first one it finds.

On Linux, the `.deb` and `.rpm` packages install a udev rule that gives the logged-in user access to Elgato devices. On macOS, nothing extra should be needed. Neither system was tested.

## What the library can do

DashHub drives the device with the Python `streamdeck` library (version 0.10.0), over its own HID transport.

| Model | Keys | Dials | Touch strip or screen | Lights | In DashHub |
|---|---|---|---|---|---|
| Original, MK.2, 15-key module | 15 (5 × 3), 72 px | | | | Yes |
| Mini, Mini MK.2, 6-key module | 6 (3 × 2), 80 px | | | | Yes |
| XL, 32-key module | 32 (8 × 4), 96 px | | | | Yes |
| Neo | 8 (4 × 2), 96 px, and 2 touch keys | | Info screen 248 × 58 | Touch key LEDs | Yes |
| + | 8 (4 × 2), 120 px | 4, push and turn | Touch strip 800 × 100: tap, long press, swipe | | Yes |
| + XL | 36 (9 × 4), 112 px | 6, push and turn | Touch strip 1200 × 100 | | Yes |
| Studio | 32 (16 × 2), 80 × 120 px | 2, push and turn | | Knob colour, a ring of 24 LEDs | Not yet |
| Pedal | 3 pedals, no picture | | | | Not yet |

What the library gives: a picture per key, part or all of the touch strip, the Neo screen, brightness, the Elgato logo, serial and firmware numbers, and events for keys, dials and touches. A touch on the strip is reported once it ends: there is no live finger tracking.

What the hardware also does, per Elgato's protocol pages, and DashHub could add later: a plain colour on a key without sending a picture, one picture across the whole panel gaps included, the sleep timer, and the LED ring of the Studio's dials, which would make a natural level meter. Elgato documents nothing that lets two programs share a device or one take it from the other.

## Test without a Stream Deck

In the Stream Deck mode, open "Test without a Stream Deck" and switch on "Simulate a Stream Deck". Under "Simulated model", pick the MK.2 or the Stream Deck +. The pretend device goes through the same USB messages as a real one, so detection, pictures, presses, dials and touches use the real code. Its switches let you:

- unplug it and plug it back
- pretend the Elgato app is running
- pretend another program holds the device
- use the device from the editor ("A click presses the key, touches the strip or pushes the dial"). Scroll over a dial to turn it

While the simulation is on, a real Stream Deck is ignored. Switch it off before testing a real one.

## The Elgato plugin SDK

Elgato also offers a plugin SDK (<https://docs.elgato.com/streamdeck/sdk/guides/devices/>). A plugin runs inside the Elgato app, in Node.js, and adds actions the user places on keys. DashHub does not need one, and this version does not ship one. Here is what a plugin would add and where it stops.

What it would bring:

- DashHub actions on keys without quitting the Elgato app. The Elgato profiles, folders and other plugins keep working beside them. This is the only way to use both at once.
- Reliable detection. The plugin is told when a device connects or disconnects, with its name, its type and its grid size. DashHub could stop guessing whether the Elgato app is the one holding the device.
- Live state on a key. A plugin can set a key's picture and title when DashHub's state changes, and it receives key down and key up.
- Dials. An action can be placed on a dial of a Stream Deck +. The plugin then receives its turns, its pushes and the touches on its part of the strip, and draws that part with a layout (a title, an icon, a value and a bar).

Where it stops:

- The user builds the layout by hand in the Elgato app, one action at a time. A plugin cannot place keys, and it cannot read or change the user's own profiles. It can only switch to profiles shipped inside the plugin.
- No widget across several keys. Nothing in the SDK lets one action cover several keys, so a gauge or a player spread over keys would be several unrelated actions to line up by hand.
- A picture or a title the user set on the key wins over what the plugin sends.
- An action has two states at most. More states mean drawing the picture ourselves, which works.
- Windows and macOS only, with Stream Deck 7.1 or later. There is no Elgato app on Linux.
- One more thing to install and keep up to date, written in Node.js.

Recommendation: keep direct USB as the way to drive the device, because it gives DashHub's editor, widgets across keys, and dials set per page. Direct USB already covers the dials and the strip, so a plugin is not needed for them.

A bridge plugin is still worth building later for people who want to keep the Elgato app. It would be small: the plugin connects to DashHub on the same PC and offers two actions, a "DashHub button" for a key and a "DashHub dial" for a dial. Each one mirrors a DashHub button or dial job, with its live picture, and sends presses and turns back to DashHub. The layout would then be made in the Elgato app, and DashHub would leave the USB device alone, as it already does while the Elgato app runs. It would be an option beside USB. It is not built.

## What was tested

Everything below ran against the simulated MK.2 and the simulated Stream Deck +, in automated tests (`apps/server/tests/stream_deck/test_streamdeck.py`) and by hand in the editor. DashHub has since been tried on a real Stream Deck and works. The last column lists what is worth checking on each model.

| Area | With the simulated device | Worth checking on your model |
| --- | --- | --- |
| Detection | Model, grid, serial and firmware are read. The editor shows them | That Windows lets DashHub open the device, and that the MK.2 answers as the simulation does |
| Key pictures | 72 px pictures are sent for every key, rotated the way the MK.2 expects | Orientation, colours, sharpness and brightness on the real keys |
| First-run assistant | Picking Stream Deck shows the detection and the conflict choices, creates the profile and opens the editor on the keys | The same with a real device |
| Button with live state | A press runs the action, the key changes with the state. Long press and page change work | Press feel and timing, long press and double tap on real keys |
| Gauge across keys | The value is on the first key, the bar on the next follows it | That the two keys line up visually across the gap |
| Timer, slider, player, Discord | Presses reach the right command. Timer start, pause and reset checked end to end | The same on real keys. Discord, the player and the volume were only driven with stand-ins in the automated test, never on the build machine itself |
| Dials (Stream Deck +) | Each job was turned and pushed in the automated test: follow, level, music, pages, own actions. In the editor, a dial was set, reset and turned from the simulator | Turn direction, how fast a level moves per click, and the push on real dials |
| Touch strip (Stream Deck +) | An 800 × 100 picture is sent. Touches on each half, a long touch and a swipe reach the right item | Orientation and colours of the strip, where touches land, and whether a swipe is reported the same way |
| Ready-made pages | Laid out without overlap on 5 × 3, 3 × 2, 8 × 4 and 4 × 2 with dials. Added from the editor on the simulated + | How they look on real keys |
| Neo touch keys and screen, + XL | Not tested, written from the library's description of these models | Everything |
| Elgato conflict | With the app flagged as running, DashHub writes nothing. Keep and retry both work | That the real Elgato app is detected by its process name, and what Windows answers when both want the device |
| PIN, levels, timer duration | Right and wrong codes, the lock after five of them, the 3 second hold, levels and minutes typed on the keys | How the number pad reads on the real keys, and whether 3 seconds feels right |
| Themes | Corners, colours, a theme for the keys only | Light themes and wallpapers on real keys, which look brighter than a monitor |
| Turning the keys off | Dark after the delay, the first press only lights them | That it follows the PC's own idle time and its lock |
| Unplug and plug back | DashHub lets go, then repaints all keys | The same with a real cable, and after the PC sleeps |
| Other models, Linux, macOS | Not tested | Everything |

Known limits of this version: one Stream Deck at a time, and no Stream Deck Studio.
