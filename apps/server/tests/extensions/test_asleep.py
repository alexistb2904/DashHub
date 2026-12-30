"""An optional extension that is off leaves its code out of memory, and nobody can tell: the same lists for the editor and the
screens, in the same order, as when every extension stays loaded, before and after it is turned on."""
import asyncio
import contextlib
import functools
import gc
import io
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from types import ModuleType

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dashhub.api import Plugin  # noqa: E402
from dashhub.core import i18n  # noqa: E402
from dashhub.core.paths import PLUGINS  # noqa: E402
from dashhub.dashboard import catalogue  # noqa: E402
from dashhub.extensions import host as hosts  # noqa: E402
from dashhub.extensions.asleep import Asleep  # noqa: E402

i18n.set_language("en")
rule = hosts.can_sleep


class Hub:
    sockets = {}

    def offers(self):
        return {}

    def tell_watched(self):
        pass


class Host(hosts.Host):
    async def _start(self, plugin):
        self.awake(plugin)


def made(disabled=(), opted=(), hub=False, sleep=True):
    host = Host({"disabled": list(disabled), "opted": list(opted), "casts": [], "clients": []})
    host.hub = Hub() if hub else None
    hosts.can_sleep = rule if sleep else lambda plugin: False
    with contextlib.redirect_stdout(io.StringIO()):
        host.discover()
    hosts.can_sleep = rule
    return host


def shown(host):
    return [json.dumps(host.manifest(admin), ensure_ascii=False) for admin in (True, False)]


def pages(host):
    ctx = catalogue.Context(host, [], [])
    # Every widget gets a random id.
    return re.sub(r'"id": "[0-9a-f]{8}"', "", json.dumps([catalogue.build(t, ctx) for t in catalogue.TEMPLATES], ensure_ascii=False))


def sleeping(host):
    return [p.id for p in host.plugins.values() if isinstance(p, Asleep)]


async def test_same():
    every = made(sleep=False)
    optional = [p.id for p in every.plugins.values() if p.opt_in]
    for name, choice in (("default", {}), ("all on", {"opted": optional}), ("all off", {"disabled": list(every.plugins)})):
        for hub in (False, True):
            loaded, light = made(**choice, hub=hub, sleep=False), made(**choice, hub=hub)
            assert not sleeping(loaded) and all(light.plugins[pid].opt_in for pid in sleeping(light))
            assert len(sleeping(light)) == 0 if name == "all on" else len(sleeping(light)) > 30, (name, sleeping(light))
            assert shown(light) == shown(loaded), (name, hub)
            assert pages(light) == pages(loaded), (name, hub)
            for pid in optional:
                for host in (loaded, light):
                    await host.set_enabled(pid, True)
                assert name != "default" or shown(light) == shown(loaded), (name, hub, pid)
            assert shown(light) == shown(loaded), (name, hub)
            assert not sleeping(light) and list(light.plugins) == list(loaded.plugins)


def test_code_is_gone():
    host = made()
    gc.collect()
    left = {o.__name__.split(".")[0][12:] for o in gc.get_objects() if isinstance(o, ModuleType) and o.__name__.startswith("dashhub_ext_")}
    folders = {host.plugins[pid].folder.name for pid in sleeping(host)}
    assert folders and not folders & left, f"something still holds {folders & left}"


def test_answers_for_an_extension_that_is_off():
    host, loaded = made(), made(sleep=False)
    secret = {"torrents_list": [{"name": "private"}]}
    assert isinstance(host.plugins["torrents"], Asleep)
    assert host.visible(secret, "view") == loaded.visible(secret, "view") != secret
    assert not isinstance(host.plugins["torrents"], Asleep)
    assert type(host.plugins["googlehome"]).speakers is not Plugin.speakers and type(host.plugins["hue"]).speakers is Plugin.speakers
    off = host.plugins["hue"]
    assert not hasattr(off, "no_such_thing") and off.lamps == host.plugins["hue"].lamps
    assert host.plugins["mqtt"].storage is host.plugins["mqtt"].storage


async def test_kept_reference():
    host = made()
    held = {pid: host.plugins[pid] for pid in sleeping(host)}
    obs = held["obs"]
    await host.set_enabled("obs", True)
    obs.configure = functools.partial(Plugin.configure, obs)  # made() starts no connection to renew
    await host.set_config("obs", {"host": "10.0.0.9"})
    assert obs.config["host"] == "10.0.0.9" and all(callable(fn) for _, fn in obs.declared("action").values())
    for pid, plugin in held.items():
        assert host.awake(plugin) is plugin is host.plugins[pid] and not isinstance(plugin, Asleep), pid


def test_failed_wake():
    host = made()
    off = host.plugins["hue"]

    class Broken(Plugin):
        id = "hue"

        def __init__(self, host, folder):
            raise OSError("no code")

    with contextlib.suppress(OSError):
        host._add(Broken, off.folder)
    assert isinstance(off, Asleep) and off.name and host.awake(off) is off


async def test_code_that_no_longer_loads():
    host = made()
    with tempfile.TemporaryDirectory() as folder:
        broken = shutil.copytree(PLUGINS / "hue", Path(folder) / "hue")
        (broken / "plugin.py").write_text("raise OSError('no code')", "utf-8")
        off = host.plugins["hue"]
        order, off.folder = list(host.plugins), broken
        host.opted.add("hue")
        with contextlib.redirect_stdout(io.StringIO()):
            await hosts.Host._start(host, off)
            assert not hasattr(off, "bridges")
        entry = next(p for p in host.manifest(True)["plugins"] if p["id"] == "hue")
        assert entry["enabled"] and entry["status"] == "no code" and list(host.plugins) == order
        host.usage.refresh()
        assert host.visible({"hue": {"on": {}}}, "view") == {"hue": {"on": {}}}
        off.folder = PLUGINS / "hue"
        assert not isinstance(host.awake(off), Asleep)


asyncio.run(test_same())
test_code_is_gone()
test_answers_for_an_extension_that_is_off()
asyncio.run(test_kept_reference())
test_failed_wake()
asyncio.run(test_code_that_no_longer_loads())
print("ok")
