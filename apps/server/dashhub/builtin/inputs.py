import asyncio
import sys
import time

if sys.platform == "win32":
    from ..platform.windows import input as winput
elif sys.platform == "darwin":
    from ..platform.macos import input as winput
else:
    from ..platform.linux import input as winput
from ..core import i18n
from ..api import Plugin, action, button, field
from ..automation.hotkeys import MODIFIERS


class Keyboard(Plugin):
    id = "keyboard"
    name = "core.keyboard"
    icon = "keyboard"
    description = "core.shortcuts_and_text_typing"
    presets = [
        button("core.shortcut", "keyboard", "keyboard.hotkey", keys=""),
        button("core.type_some_text", "type", "keyboard.text", text=""),
        button("core.copy", "copy", "keyboard.hotkey", keys="cmd+c" if sys.platform == "darwin" else "ctrl+c"),
        button("core.paste", "layers", "keyboard.hotkey", keys="cmd+v" if sys.platform == "darwin" else "ctrl+v"),
    ]

    def status(self):
        if sys.platform == "darwin" and not winput.AXIsProcessTrusted():
            return self.t("core.mac_accessibility_required")
        return self.error

    @action("hotkey", "core.send_a_shortcut", icon="keyboard", fields=[
        field("keys", "core.shortcut", kind="keys", help="core.examples_ctrl_shift_m_alt_f4"),
        field("hold", "core.hold_down_for_seconds", kind="number", default=0, advanced=True),
    ])
    async def hotkey(self, keys="", hold=0):
        key = keys.strip().lower()
        if sys.platform == "darwin" and key in ("mediaplay", "medianext", "mediaprev", "mediastop"):
            media = self.host.plugins.get("media")
            if media and self.host.enabled(media) and hasattr(media, "backend"):
                operation = {"mediaplay": "toggle", "medianext": "next", "mediaprev": "prev", "mediastop": "stop"}[key]
                await getattr(media.backend, operation)(media.prefer)
                media.refresh()
                return
            if key == "mediastop":
                raise RuntimeError(self.t("core.mac_enable_media_first"))
        await asyncio.to_thread(winput.hotkey, keys, min(max(float(hold or 0), 0), 30))

    @action("text", "core.type_text", icon="type", fields=[field("text", "core.text", kind="textarea")])
    async def text(self, text=""):
        await asyncio.to_thread(winput.type_text, text)


class Mouse(Plugin):
    id = "mouse"
    name = "core.mouse"
    icon = "mouse"
    description = "core.clicks_scroll_wheel_and_pointer_movement"
    presets = [
        button("core.click", "mouse", "mouse.click", button="left", double=False),
        button("core.scroll", "chevron-down", "mouse.scroll", notches=-3),
    ]

    def status(self):
        if sys.platform == "darwin" and not winput.AXIsProcessTrusted():
            return self.t("core.mac_accessibility_required")
        return self.error

    @action("click", "core.click_2", icon="mouse", fields=[
        field("button", "core.button", kind="select", choices=[["left", "core.left"], ["right", "core.right"], ["middle", "core.middle"]], default="left"),
        field("double", "core.double_click", kind="bool", default=False),
        field("spot", "core.where_to_click", kind="spot"),
        field("keys", "core.keys_held_while_clicking", kind="keys", advanced=True, help="core.only_modifiers_during_a_click"),
    ])
    async def click(self, button="left", double=False, spot=None, keys=""):
        # A click needs fewer rights than typing, so it must not be a way to press any shortcut.
        if any(k.strip().lower() not in MODIFIERS for k in str(keys or "").split("+") if k.strip()):
            raise ValueError(i18n.t("core.only_modifiers_during_a_click"))
        place = (float(spot["x"]), float(spot["y"])) if isinstance(spot, dict) and spot.get("x") is not None and spot.get("y") is not None else None

        def go():
            if place:
                winput.move(*place)
                time.sleep(0.02)
            winput.click(button, double)

        await asyncio.to_thread(winput.hotkey, keys, 0, go) if keys else await asyncio.to_thread(go)

    @action("scroll", "core.scroll_2", icon="mouse", fields=[
        field("notches", "core.notches_negative_to_scroll_down", kind="number", default=-3),
    ])
    async def scroll(self, notches=-3):
        await asyncio.to_thread(winput.scroll, notches)

    @action("move", "core.move_the_pointer", icon="mouse", fields=[
        field("x", "core.x", kind="number", default=0),
        field("y", "core.y", kind="number", default=0),
        field("relative", "core.relative_to_the_current_position", kind="bool", default=False),
    ])
    async def move(self, x=0, y=0, relative=False):
        await asyncio.to_thread(winput.move, x, y, relative)
