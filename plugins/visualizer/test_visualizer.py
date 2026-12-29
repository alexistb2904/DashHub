import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("visualizer_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
visualizer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(visualizer)


async def heard():
    return [("all", ""), ("output:default", ""), ("app:Spotify", "Spotify"), ("output:x", "Headphones"), ("input:default", ""), ("input:y", "Yeti")]


visualizer.sources = heard
plugin = visualizer.Visualizer.__new__(visualizer.Visualizer)
plugin.t = lambda key, **_: key


def ask(role):
    return asyncio.run(plugin.sources({"role": role}))


rows = json.loads(ask("admin").text)
assert [row["value"] for row in rows] == ["all", "output:default", "app:Spotify", "output:x", "input:default", "input:y"]
assert [row["label"] for row in rows] == ["visualizer.everything", "visualizer.default_output", "Spotify", "Headphones", "visualizer.default_input", "Yeti"]
assert [row["group"] for row in rows][2:] == ["visualizer.apps", "visualizer.outputs", "visualizer.microphones", "visualizer.microphones"]

for role in ("control", "view", None):
    try:
        ask(role)
    except web.HTTPForbidden:
        continue
    raise AssertionError(f"{role} reads the names of the apps and the microphones")

script = (HERE / "widget.js").read_text(encoding="utf-8")
styles = {name for name in visualizer.ROUND + visualizer.FLAT}
drawn = {name for name in styles if f"\n  {name}(" in script or f"\n  {name}:" in script}
assert drawn == styles, f"offered but not drawn: {styles - drawn}"
texts = json.loads((HERE / "locales/en.json").read_text(encoding="utf-8"))
assert not {f"visualizer.style_{name}" for name in styles} - texts.keys()

print("visualizer: ok")
