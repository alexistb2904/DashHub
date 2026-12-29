---
title: Local Vision
description: Read values from the screen, in an extension or in an automation.
order: 60
---

# Local Vision

The core provides a local, on-demand screen recognition worker via `self.vision` on
the Python side. An extension must explicitly opt in (`opt_in = True`) and expose
a boolean setting named `vision_capture` (default false). Explain in the extension's
description that it reads the selected display. No screenshots are published by
the core. Extensions remain trusted Python code, not sandboxed.

```python
class Example(Plugin):
    id = "example"
    opt_in = True
    settings = (field("vision_capture", "Allow local screen capture", kind="bool", default=False),)

    async def poll(self):
        if not self.config.get("vision_capture"):
            return {"score": None}
        result = await self.vision.read({
            "score": {"region": (.85, .03, .1, .04), "kind": "digits", "threshold": .85}
        }, monitor=1, hz=5)
        return {"score": result["score"]["value"]}
```

Regions are normalized (x, y, width, height) relative to a physical display
(index starts at 1). Results have `value` and `confidence`. Raw pixels stay in
the capture worker. At most eight regions per read; the requested rate is a cap
per extension, up to 20 Hz. Use small regions and a low rate for slow-changing state.

**Vision without the OCR pack:**

- `color`: `rgb`, optional per-channel `tolerance` (default 20) and
  `threshold` (default 0.85). Confidence is the matching pixel fraction,
  **not** the average color. Value is whether that fraction meets the threshold.
- `gauge`: `rgb`, `tolerance`, `coverage` (default 0.5), and `direction`:
  `left-to-right` (default), `right-to-left`, `top-to-bottom` or `bottom-to-top`.
  Value is the fill percentage from the chosen edge: each successive line must
  have enough pixels matching the fill color. A thin border at the start (at
  most three pixels) is tolerated; a distant patch does not count as fill. Confidence is the matching fraction over the whole region.
- `sample`: approximate dominant RGB (a bounded color sampling), its fraction,
  and exact center RGB in `center`. The local Settings → Vision probe can build
  a region spec without returning a screenshot.
- `template`: grayscale similarity against an extension-relative image.
  Use a reference at the displayed pixel scale and a tight search area (up to
  16,384 candidate positions). It detects known appearances, not arbitrary objects,
  and is not invariant to theme, scale or rotation.
- Boolean `color` and `template` can set `hold_ms` and `exit_threshold` (at
  most the entry threshold) to debounce an alert over successive samples.
  `watch(..., changes_only=True, value_only=True)` ignores confidence-only changes.

**Vision with the optional official OCR pack:** `ocr` (text, optionally
`detect=True`) and `digits` (strict ASCII integer) use the local OCR executable.
OCR confidence is a model score, not a calibrated probability. Rejected OCR
readings return `None`. Use small, tightly cropped text regions before enabling
text detection. The other Vision modes work without the pack or Internet.

The extension still declares opt-in and requests the local capture setting.
Neither `read()` nor `prepare_ocr()` can start a download. If the pack is
missing, incompatible or damaged, they raise `OCRPackRequired` (from
`dashhub.vision_packs`), a `RuntimeError` with code `ocr_pack_required`. Tell the owner to open
**Settings → Vision** to check size and install the matching official pack;
other extension functionality can remain available. Once installed, the pack
is shared by extensions and runs offline. Both workers stop independently after
12 idle seconds. Cancel a consuming `watch()` task in your extension's `stop()`.

**Platform status:** actual capture uses MSS on Windows (GDI), macOS (Quartz,
with Screen Recording permission), and Linux X11. Wayland is rejected before
starting workers or preparing a pack. No screenshot is sent by the Vision API.
See [OCR pack release and testing](../development/ocr-pack.md) for artifacts and local checks.

## Named regions for extensions

Declare the rectangles the owner needs to draw. Labels and the recognition
options come from the extension; the player's settings supply only positions.

```python
vision_zones = {
    "score": {"label": "Score counter", "kind": "digits", "threshold": .7},
    "indicator": {"label": "Status light", "kind": "color",
                  "rgb": [255, 0, 0], "required": False},
}

async def poll(self):
    return await self.vision.read_calibrated(hz=2)
```

The extension must still opt in and declare the local capture setting. In its
settings, the owner can pick a screen, make a single local preview, test a slot
and save its rectangle. Required slots must be configured before reading starts.
Call read_calibrated() without an aspect override in production; DashHub picks
the matching profile for the current display. Catch VisionCalibrationRequired
(from `dashhub.vision_profiles`) to show a setup hint. A missing OCR pack is
reported independently. See the [complete HUD example](https://github.com/alexistb2904/DashHub/tree/main/examples/extensions/vision_hud).

Coordinates are fractions of the display, not pixel counts. A 16:9 profile is
reused across 16:9 resolutions, including nominal 16:9 1366×768. If the HUD
moves when changing its scale, safe area, or window placement, calibrate again.
Use a separate profile for 4:3 or ultrawide rather than stretching a calibration.
Display changes are checked in both capture workers.

## Vision in an automation

Open **Automations and APIs → Automations → New automation**. Pick **Screen
reading (Vision)** under **When** to watch for a reading to become true. Under **Only if**, use **Vision
condition** to take a reading only when the rule's trigger fires.
Ordinary conditions and Vision conditions are joined with the same **and** /
**or** switch. The **Then** step still accepts the usual actions and sequences.

| Goal                          | When                                                                                   | Only if                                          |
| ----------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------ |
| React to a red (or green) dot | Vision → Color match. Pick the color, draw tightly around the dot, and choose Present. | Optional ordinary conditions.                    |
| Check a gauge at 20:00        | At a set time → 20:00.                                                                 | Vision → Gauge fill → At least 90%, for example. |
| React to new text on the HUD  | Vision → Read text → Contains the desired text.                                        | Optional ordinary or Vision conditions.          |
| React when an icon appears    | Vision → Match an image. Choose a tight PNG/JPG crop at the icon's on-screen size.     | Optional.                                        |

Preview and test a region before using it. DashHub pauses the rule whenever
you add or edit a Vision block. Turn it back on after checking the actions.
An enabled Vision trigger samples at 1–5 Hz. It establishes a baseline and
requires two matching reads after a non-match; it does not fire merely
because the very first reading matches. A Vision condition with an unreadable
region does not pass, even when testing for an absent color or icon.

Screen regions are bound to their display ratio. Recalibrate if the HUD moves
or changes scale; a reference image also needs to match the size it appears
on-screen. OCR uses the optional pack. Color, gauge and reference image checks
do not need it. Test capture and authorizations remain owner-only and local.
Shared decks do not include local permissions or stored reference images.

For extension development, **Settings → Vision** can test regions and export
their coordinates. To calibrate a specific extension with multiple named zones,
use its **Calibrate Vision zones** section. Save each zone in order; the editor advances
to the next required one. An on-demand preview is never written to disk.
