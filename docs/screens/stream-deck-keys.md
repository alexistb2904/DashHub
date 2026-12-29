---
title: What Stream Deck keys show
description: What each widget draws on Stream Deck keys, with gestures, PIN codes, themes and extension widgets.
order: 150
---

# What Stream Deck keys show

One key is a small picture of its own. Text never runs across the gap between two keys. Only bars and curves continue from one key to the next. When a widget covers several keys, the first key says what it is and how much, and the others draw it.

| Widget | On one key | On several keys | Pressing a key |
| --- | --- | --- | --- |
| Button | Icon, text and live state | The icon and the text take a key each | Tap, long press and double tap, as on a screen |
| Slider | A ring with the level | A minus key and a plus key, and the level fills the keys behind them | Plus and minus change the level by 5 %, and keep going while held. The keys between them mute, when the level can be muted. On a single key, a press mutes and a long press opens the level on all the keys |
| Timer, Pomodoro | Time left and a bar | A play or pause key, then the time | A press starts or pauses, a long press resets. A long press on a timer that hasn't started opens a number pad for its duration |
| Clock | The time and the date | Hours, minutes, seconds and the date on a key each. The analog, hour, words and binary styles have their own layout | None |
| World clock | The first city | One city per key | None |
| Gauge | A ring | The value, then a bar across the other keys | None |
| Value, Text | The text | The words spread over the keys | None |
| Graph, Stat, Line chart, Bar chart | The value and a small plot | The value, then the plot across the other keys | None |
| Pie chart | The donut | The donut, then one key per slice | None |
| Ranking, Funnel | The first row | One row per key | None |
| Calendar heatmap | Seven weeks | The total, then seven weeks per key | None |
| Goal | A ring | The ring, then the value and the target | None |
| PC load rings | One ring | One ring per key | None |
| Now playing | The cover | Previous, play or pause, next. With more keys: the cover, the title and the artist, and the position from two rows of four keys | Each control key runs its command. On a single key: press to play or pause, press twice for the next track, hold for the previous one |
| Discord voice controls | The mic | Mic, headphones, leave | Each key runs its command. On a single key: press for the mic, press twice for the headphones, hold to leave |
| Discord mixer | The first person | One person per key, with a mark on the ones you muted | A press mutes that person for you, a long press opens their volume |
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
- A press that fails shows the reason on the widget's keys for three seconds, or a warning sign when one key is too small for it.

## Gestures

- **Hold a key.** While you hold a key that has a long press, a bar fills at the bottom of it, so you can see when to let go.
- **Press twice.** Both presses count as one gesture when the second comes right after the first. A key with a double press waits a moment before it runs its single press.
- **Hold for a level.** A button with a slider on its long press, a light, a Sonos room or a mixer line opens a level on all the keys: minus, plus, ready steps (0, 25, 50, 75, 100 %, fewer on a small Stream Deck) and a key to close it. It closes by itself after 20 seconds.
- **Long lists.** When a list of people, channels or sounds has more rows than keys, the last key shows the next rows and says where you are (1/3). On a single key, a long press does it, or a double press when the long press already sets a level.

## PIN codes

A button that asks for a PIN works on the keys too. Choose how in the page panel:

- "Type the PIN on the keys", the default. The keys turn into a number pad until you press the check key. Five wrong codes lock the PIN for a minute, on the keys and on the screens alike. A Stream Deck Mini, Neo or + has too few keys for the ten digits, so an arrow key switches between them, and the last key shows what you typed and confirms it.
- "Hold the key for 3 seconds". Quicker, but anyone near the keys can do it. The touch strip still asks for the PIN. Choose it when the PIN is only there to avoid a press by mistake.

The screens keep asking for the PIN either way.

## The theme on the keys

The keys wear the theme of your screens: its colours, its light or dark version, the roundness of its corners, its font, the transparency of its tiles and its wallpaper, which spreads over the whole Stream Deck. When an automation or a scene changes the theme, the keys follow.

To give the keys their own look, pick another theme in "Theme of the keys". The wallpaper of the screens then stays off the keys. Each item can also have its own background colour or picture, corners, transparency, text colour and icon colour, as on a screen.

A font you uploaded shows on the keys when it is a TTF or OTF file. With any other font, the keys use the closest one the PC has.

## Lyrics

The Lyrics widget of the Now playing extension works on keys and on the touch strip. It shows the line being sung, and the next one under it in grey. On the touch strip or a single key the line wraps as one text. Spread over several keys, each key takes whole words, so the gaps between keys never cut a word, and the last row shows the next line. The keys change when the next line starts, not on the next second. The lyrics are the ones the screens use, looked up once for both.

## The look on the keys

On a Stream Deck page, widgets that show more than their name have a "Look on the keys" setting, except buttons and sliders:

- "Large and clear", the default: big text and icons on the plain tiles of the theme.
- "Styled": the cover, blurred, or your accent colour fading to black behind the keys, round buttons with the main one in the accent colour, and a vinyl record that turns while the music plays.

Styled keys are smaller and less readable from afar. That's why it's a choice per widget.

## Extension widgets

Most widgets of the bundled extensions have keys of their own:

- players (Spotify, Sonos, Plex, Kodi, Home Assistant, Google Home, Jellyfin) and radio stations
- lights, rooms, scenes and mixers
- meetings, slides, TV remotes and MIDI pads
- lists (notifications, reminders, pull requests) and counters
- PC sensors, game servers, monitors, market prices, the weather and race data

Where the screen widget reacts to a tap, its keys do too (a scene to switch, a light to toggle, a reminder to tick). A few widgets show only their name: camera and video pictures, web pages, track maps, and lists the screens load on demand (Spotify library and search, activity charts). Extension authors can describe their own keys: see "Stream Deck keys" in [Draw a widget on Stream Deck keys](../extensions/stream-deck-keys.md).
