import asyncio
import sys

if sys.platform == "win32":
    from ..windows import input as winput
elif sys.platform == "darwin":
    from ..macos import input as winput
else:
    from ..linux import input as winput
from ..api import Plugin, action, button, field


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
    ])
    async def hotkey(self, keys=""):
        if sys.platform == "darwin" and keys.strip().lower() in ("mediaplay", "medianext", "mediaprev", "mediastop"):
            # Native media controls use the opt-in player integration, not private MediaRemote APIs.
            media = self.host.plugins.get("media")
            if not media or not self.host.enabled(media) or not hasattr(media, "backend"):
                raise RuntimeError(self.t("core.mac_enable_media_first"))
            operation = {"mediaplay": "toggle", "medianext": "next", "mediaprev": "prev", "mediastop": "stop"}[keys.strip().lower()]
            await getattr(media.backend, operation)(media.prefer)
            media.refresh()
            return
        await asyncio.to_thread(winput.hotkey, keys)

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
    ])
    async def click(self, button="left", double=False):
        await asyncio.to_thread(winput.click, button, double)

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
