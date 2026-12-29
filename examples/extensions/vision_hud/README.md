# HUD calibration example

This example publishes three on-screen numbers: kills, grenades remaining, and
deaths. It does not inspect a game process or send game inputs.

1. Copy this folder, named `vision_hud`, into **extensions/** in your DashHub data
   directory. The folder name must stay equal to the `id` in `plugin.py`.
2. Restart DashHub, enable **HUD calibration example**, and turn on local
   screen capture for it.
3. Install the optional OCR pack in **Settings → Vision**.
4. Open **Calibrate zones** in the extension's settings. While the HUD is
   visible, take a preview on the right screen. Use the capture delay if you
   need time to switch back to the game.
5. Draw a tight rectangle around the first number, test the reading, and
   select **Save zone**. The editor moves to the next required zone. Each zone
   can be selected again directly to adjust it.

The extension reads all three named rectangles in one call to
`read_calibrated` and publishes them as ordinary extension state. An unreadable
number is `null`, never zero. Calibrate again if the game uses a different aspect
ratio, HUD scale, or safe area. The example uses a generic HUD and was not
written against a specific game layout.
