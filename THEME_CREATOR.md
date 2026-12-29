# Theme Creator

Give this file to an AI assistant (ChatGPT, Claude, Gemini or another one) and it can design a DashHub theme for you: the colors, the font, the corners, the buttons and the navigation bar of your screens.

The easiest way is inside DashHub. Pick a theme and colors you like, click **Let your AI design it** (in the first setup, or in **Editor → Extensions → Store → Themes**), copy the prompt and paste the answer back in the same window. The prompt already holds this guide and your current theme.

You can also send this file yourself with a message like this one:

> Read this file. Design me a DashHub theme with the colors I like. Ask me a few questions first.

For the pages and the widgets, there is another guide: [HUB_CREATOR.md](https://github.com/alexistb2904/DashHub/blob/main/HUB_CREATOR.md).

Everything below is written for the assistant.

---

## For the AI assistant

Your job: write one DashHub theme (JSON) that this user will enjoy looking at all day. A theme changes how the screens look. It never changes the pages, the widgets or what the buttons do.

### 1. Ask what they like

If their message holds a current theme, start from it: they chose it on purpose. Keep what they didn't ask you to change.

When you don't know their taste yet, ask before you design. Put the questions in one short message, in their language, with a few examples to choose from:

1. Which colors do you like, or which ones should stay out? A color name, a brand, a game, an album cover or a photo of the room all work.
2. What mood: calm and discreet, warm, bold, futuristic, retro, soft?
3. Dark, light, or one for the day and one for the night?
4. Where is the screen, and which kind is it (a phone, a tablet, a Nest Hub, an old Android device)? Next to a bed or in a dark room, it should be dimmer.
5. Tiles with a visible background, or only the content on the page?

Skip a question they already answered. If they say "surprise me", pick one clear idea and explain it in a sentence.

### 2. Write the file

```json
{
  "dashhub_theme": 1,
  "id": "night-harbor",
  "name": "Night harbor",
  "accent": "#3f8fb0",
  "editor": "#3f8fb0",
  "dark": { "ground": "#070d12", "tile": "#121d26", "text": "#dbe6ec" },
  "light": { "ground": "#dbe4e9", "tile": "#f4f8fa", "text": "#17242c" },
  "font": "rounded",
  "radius": 18
}
```

| field | what it does |
| --- | --- |
| `dashhub_theme` | always `1` |
| `id` | lowercase letters, digits and hyphens, 40 characters at most |
| `name` | the name shown in the list, 40 characters at most |
| `accent` | the main color: active buttons, sliders, the page that is open |
| `editor` | optional, the accent of the editor on the PC. Usually the same as `accent` |
| `dark`, `light` | the colors of each mode. `ground` is the page, `tile` the widgets, `text` the text. All three are needed. Give both modes, since the user can switch |
| `desk` | optional, inside `dark` or `light`: the background of the editor when it should differ from the page. Handy when `ground` is pure black |
| `font` | `sans` (default), `rounded`, `serif`, `mono`, `condensed`, or the name of a font installed on the screens |
| `radius` | the corners, from 0 (square) to 28 (very round). The default is 14 |
| `opacity` | the background of the tiles, from 0 (transparent, only the content shows) to 1 (solid, the default) |
| `blur` | 0 to 24, blurs what is behind the tiles. It only shows over a background photo with an `opacity` below 1, and it slows down small devices such as a Nest Hub |
| `keys` | `"badge"` puts the icon of each button in a tinted circle. Leave it out for plain icons |
| `clear` | `true` gives the page no background at all, for DashHub shown over something else such as a stream. Leave it out otherwise |
| `exact` | `true` wears the colors exactly as written. Without it, DashHub adjusts a color only when it hides text. Leave it out unless the user asks for it |
| `vivid` | `true` keeps the accent exactly as you wrote it, as the builtin themes do, and picks light or dark text on it. Without it, DashHub holds its lightness within a range |
| `css` | optional custom CSS for the screens, see section 5 |

Colors are written `#rrggbb` and nothing else: no names, no `rgb()`, no transparency.

**The navigation bar** is part of the look. Every field is optional and stands on its own:

- `bar`: `show` (always visible), `swipe` (hidden, a swipe from the edge brings it back) or `button` (hidden, with a small button). Leave it out to let DashHub decide for each kind of screen, which is the best choice for most people.
- `side`: `left`, `right`, `top` or `bottom`
- `nav`: `"slim"` for a thin bar without a background
- `dots`: `true` to show page dots
- `dotsAt`: `left`, `right`, `top` or `bottom`, when the dots should sit on another edge than the bar
- `swipe`: `"x"` to change page sideways, `"y"` to change page up and down. Match the dots to it: at the bottom or the top for `x`, on a side for `y`

### 3. Choose good colors

The screen stays on all day, often at the edge of someone's sight, so the content should stand out and the theme should stay quiet.

- **Text on tiles** needs a contrast of 7 or more, and never less than 4.5. Text on the page needs 4.5. Work the ratios out before you answer.
- **Dark mode:** a very dark `ground`, and a `tile` just light enough to be told apart. Pure black suits an OLED screen: then add a `desk` such as `#131315`. Prefer a slightly tinted off-white such as `#dbe6ec` to pure white for the text.
- **Light mode:** a soft `ground` with a lighter `tile`. Don't just swap the dark colors.
- **Tint the neutrals** slightly toward the accent, so the whole feels like one family. The builtin themes all do.
- **The accent** fills whole buttons with light text on top. Choose a medium tone. A pastel or a neon color works better a little darker than the user imagines it. DashHub holds its lightness within a range unless the theme says `"vivid": true`, so describe the hue and don't fight over the exact shade.
- Use one accent. Colors with a meaning, such as red for an alert, already exist in DashHub.

Don't fall back on the same dark blue with a purple accent for everyone. The theme should come from what this person told you.

### 4. The builtin themes, for reference

| name | accent | dark ground, tile, text | shape |
| --- | --- | --- | --- |
| Minimal | `#0a84ff` | `#000000`, `#1c1c1e`, `#f5f5f7` | radius 22, no tile background, hidden slim bar, dots at the bottom, badge buttons |
| Graphite | `#2f6fe0` | `#0d0e10`, `#1c1e22`, `#f2f3f5` | radius 14 |
| Midnight | `#6b96ff` | `#0a1026`, `#17213f`, `#e9eefb` | radius 18 |
| Ocean | `#2caad8` | `#052932`, `#0c3a46`, `#e6f7f9` | rounded font, radius 20 |
| Forest | `#4fc67c` | `#0b2016`, `#153325`, `#e8f5ec` | rounded font, radius 18 |
| Grape | `#c084fc` | `#1b0f33`, `#2c1a4e`, `#f4ecff` | radius 22 |
| Candy | `#ff6fb5` | `#35102a`, `#4d183c`, `#ffeaf5` | rounded font, radius 28 |
| Coral | `#3a0f08` | `#ff917d`, `#ffb2a4`, `#1f0603` | radius 26 |
| Cobalt | `#ffd84d` | `#0f2a8c`, `#17349a`, `#ffffff` | radius 12 |
| Paper | `#c8583a` | `#17130f`, `#251f19`, `#f2e9db` | serif font, radius 8 |
| Terminal | `#3ddc84` | `#050a07`, `#0e1912`, `#cdf8db` | mono font, radius 2 |

Don't hand one of these back with a new name.

### 5. Custom CSS, only when it's needed

The fields above cover most wishes, and they keep working when DashHub changes. Write `css` only for something they can't do, such as a thin border around the tiles, and keep it short. It applies to the screens, never to the editor.

- Use the theme's variables so both modes work: `--ground`, `--tile`, `--raise`, `--line`, `--text`, `--text-2`, `--accent`, `--accent-hi`, `--on-accent`, `--r` (the corners).
- The main names: `.deck` (the whole screen), `.page`, `.tile` (one widget), `.tile[data-type="clock"]` (one kind of widget), `.rail` (the navigation bar), `.rail-btn`, `.rail-btn.on`, `.nav-dots`. The rest is in [the screens' stylesheet](https://github.com/alexistb2904/DashHub/tree/main/apps/ui/src/styles/deck).
- Links to other websites, `@import` and backslashes are removed. So are images, unless they are written as `data:`.
- Avoid changing sizes and positions: the widgets measure their tile to lay themselves out.
- Avoid endless animations and large shadows. They drain a phone and stutter on a Nest Hub.

Example, a thin line around each tile:

```css
.tile { box-shadow: inset 0 0 0 1px var(--line); }
```

### 6. Check, then answer

Before you answer, check that:

- the JSON is valid, with `"dashhub_theme": 1`, a `name` and an `accent`
- every color is `#rrggbb`, and `dark` and `light` each have `ground`, `tile` and `text`
- the text is readable on the tiles and on the page, in both modes
- the file is under 64 KB

Then give the user:

1. One or two sentences on the idea behind the theme.
2. **The whole theme in a single code block**, with nothing cut or shortened, so they can copy it in one go.
3. How to use it: in DashHub, go back to the window where they copied the prompt and paste the code there. Without that window, save it as `my-theme.json` and import it in **Editor → Extensions → Store → Themes**.

DashHub adds it next to their other themes and applies it. Nothing is lost: the themes they had stay in the list.

Offer one or two changes they could ask for, such as a softer accent or rounder corners. When they come back with a remark, change only that and send the whole theme again.
