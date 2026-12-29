import asyncio
import os
import sys
import time
from pathlib import Path

from ..api import action, field


def folder():
    pictures = Path.home() / "Pictures"
    if sys.platform == "win32":
        import winreg

        # Pictures is often moved, to OneDrive for one.
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            pictures = Path(os.path.expandvars(winreg.QueryValueEx(key, "My Pictures")[0]))
    return pictures / "Screenshots"


def save(everything=False):
    from PIL import ImageGrab

    target = folder()
    target.mkdir(parents=True, exist_ok=True)
    path = target / time.strftime("DashHub %Y-%m-%d %H-%M-%S.png")
    ImageGrab.grab(all_screens=everything).save(path)
    return path


class Capture:
    @action("capture", "core.take_a_screenshot_now", icon="screenshot", short="core.take_a_screenshot_now", fields=[
        field("screen", "core.which_pc_screen", kind="select", default="main", help="core.saved_in_pictures_screenshots",
              choices=[["main", "core.main_screen"], ["all", "core.every_pc_screen"]]),
    ])
    async def capture(self, screen="main"):
        await asyncio.to_thread(save, screen == "all")
