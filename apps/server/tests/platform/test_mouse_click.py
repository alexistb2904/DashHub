import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))


async def typing_click():
    from dashhub.builtin import inputs

    pressed, kept = [], inputs.winput
    inputs.winput = SimpleNamespace(hotkey=lambda keys, hold, go: pressed.append(keys), click=lambda *a: pressed.append("click"))
    try:
        mouse = inputs.Mouse.__new__(inputs.Mouse)
        await mouse.click(keys="ctrl+Shift")
        try:
            await mouse.click(keys="win+r")
            raise AssertionError("a click only holds modifiers")
        except ValueError:
            pass
    finally:
        inputs.winput = kept
    assert pressed == ["ctrl+Shift"], pressed


asyncio.run(typing_click())

print("mouse click: ok")
