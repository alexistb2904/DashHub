import asyncio
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("clipboard_plugin", HERE / "plugin.py")
clip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clip)

SECRET = "hunter2-clipboard-secret"


class Fake:
    def __init__(self):
        self.calls, self.fmts, self.data, self.n = 0, [], None, 0

    def seq(self):
        self.calls += 1
        return self.n

    def formats(self):
        self.calls += 1
        return self.fmts

    def text(self):
        return self.data

    def files(self):
        return []

    def set_text(self, text):
        self.fmts, self.data, self.n = [13, 16], text, self.n + 1

    def clear(self):
        self.fmts, self.data, self.n = [], None, self.n + 1

    def set_image(self, path):
        raise clip.Unsupported

    def set_files(self, paths):
        raise clip.Unsupported


class Host:
    def __init__(self):
        self.state = {"vars": {"word": SECRET}}

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def fails(call, key, plugin):
    try:
        await call
    except (RuntimeError, ValueError) as e:
        assert str(e) == plugin.t(key), str(e)
        return
    raise AssertionError("did not fail")


def leaks(plugin, host):
    state = host.state["clipboard"]
    return SECRET in json.dumps(state), SECRET in json.dumps(plugin.redact("clipboard", state))


async def main():
    assert clip.kind([]) == "empty" and clip.kind([13, 16]) == "text" and clip.kind([49999]) == "other"
    assert clip.kind([2, 8, 17]) == "image" and clip.kind([15, 13]) == "files" and clip.kind([8, 2, 13]) == "text"
    assert clip.kind(["image/png", "text/html"]) == "image" and clip.kind(["UTF8_STRING", "TARGETS"]) == "text"
    assert clip.kind(["text/uri-list", "text/plain"]) == "files"

    host, fake = Host(), Fake()
    plugin = clip.Clipboard(host, HERE)
    await plugin.start()
    plugin.backend, plugin.config = fake, {"watch": False, "expose": False}

    assert await plugin.poll() is None and fake.calls == 0
    await plugin.copy("say {vars.word}")
    assert fake.data == "say " + SECRET and fake.calls == 0
    await plugin.check()
    state = host.state["clipboard"]
    assert state["type"] == "text" and state["length"] == len(SECRET) + 4 and "preview" not in state
    assert leaks(plugin, host) == (False, False)

    plugin.config["watch"] = True
    await plugin.configure()
    await plugin.poll()
    assert fake.calls and host.state["clipboard"]["changed"] == 0
    await plugin.poll()
    assert host.state["clipboard"]["changed"] == 0
    await plugin.clear()
    await plugin.poll()
    state = host.state["clipboard"]
    assert state["changed"] == 1 and state["time"] and state["type"] == "empty"
    await plugin.copy(SECRET)
    await plugin.poll()
    assert host.state["clipboard"]["changed"] == 2 and leaks(plugin, host) == (False, False)

    plugin.config["expose"] = True
    await plugin.configure()
    await plugin.check()
    assert host.state["clipboard"]["preview"] == SECRET and leaks(plugin, host) == (True, False)
    plugin.config["expose"] = False
    await plugin.configure()
    assert leaks(plugin, host) == (False, False)

    await plugin.read("note")
    assert host.state["clipboard"]["vars"]["note"] == SECRET and leaks(plugin, host) == (True, False)
    plugin.vars.clear()
    plugin._publish()

    folder = Path(tempfile.mkdtemp())
    png = folder / "dot.png"
    Image.new("RGBA", (4, 3), (255, 0, 0, 128)).save(png)
    await fails(plugin.copy_image(str(png)), "clipboard.unsupported", plugin)
    await fails(plugin.copy_files([str(png)]), "clipboard.unsupported", plugin)
    clip.which = lambda *_: None
    plugin.backend = clip.Linux()
    await fails(plugin.copy_image(str(png)), "clipboard.unsupported", plugin)
    await fails(plugin.copy_files([str(png)]), "clipboard.unsupported", plugin)
    await fails(plugin.copy_image(str(folder / "missing.png")), "clipboard.file_not_found", plugin)
    await fails(plugin.copy_files([" "]), "clipboard.file_not_found", plugin)
    await fails(plugin.poll(), "clipboard.unsupported", plugin)

    if sys.platform == "win32":
        await real(folder, png)


async def real(folder, png):
    host = Host()
    plugin = clip.Clipboard(host, HERE)
    await plugin.start()
    plugin.config = {"watch": False, "expose": False}
    backend = plugin.backend
    previous = backend.text() if clip.kind(backend.formats()) == "text" else None
    try:
        await plugin.copy("round trip {vars.word}")
        await plugin.check()
        state = host.state["clipboard"]
        assert state["type"] == "text" and state["length"] == len(SECRET) + 11
        await plugin.read("got")
        assert host.state["clipboard"]["vars"]["got"] == "round trip " + SECRET
        await plugin.copy_image(f'"{png}"')
        await plugin.check()
        assert host.state["clipboard"]["type"] == "image"
        await plugin.copy_files([str(png), str(folder)])
        await plugin.check()
        assert host.state["clipboard"]["type"] == "files" and host.state["clipboard"]["count"] == 2
        expected = sorted(os.path.normcase(str(p.resolve())) for p in (png, folder))
        actual = sorted(os.path.normcase(str(Path(p).resolve())) for p in backend.files())
        assert actual == expected, (actual, expected)
        await plugin.clear()
        await plugin.check()
        assert host.state["clipboard"]["type"] == "empty"
    finally:
        if previous:
            backend.set_text(previous)


out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    asyncio.run(main())
assert SECRET not in out.getvalue()
print("clipboard: ok")
