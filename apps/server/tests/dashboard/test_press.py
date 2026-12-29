import asyncio
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.extensions.host import Host as RealHost  # noqa: E402


async def one_action():
    real, ran = RealHost({"disabled": [], "opted": []}), []
    for name in ("a", "b"):
        real.actions[f"test.{name}"] = ({"label": name, "fields": []}, lambda name=name: ran.append(name))
    page = {"type": "html", "actions": [{"do": "test.a"}, {"do": "test.b"}]}
    await real.press(page, only=2)
    await real.press(page, only=9)
    await real.press({**page, "type": "button"}, only=1)
    assert ran == ["b"], "a Custom HTML page runs one action of its list by number, and only such a page"
    await real.press(page)
    assert ran == ["b", "a", "b"]


asyncio.run(one_action())

print("press: ok")
