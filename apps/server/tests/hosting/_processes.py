"""The real processes of the end to end test: a server, a PC, and a fake Home Assistant."""
import asyncio
import ipaddress
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import aiohttp
from aiohttp import web

SERVER = Path(__file__).resolve().parents[2]
ROOT = SERVER.parents[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def lan_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.168.0.1", 9))
            ip = s.getsockname()[0]
        except OSError:
            return None
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ip if address.is_private and not address.is_loopback else None


class Process:
    def __init__(self, name, data, env):
        self.name, self.data, self.env = name, data, env
        self.proc = None
        self.log = data / "process.log"

    def start(self):
        out = self.log.open("a", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, "-m", "dashhub"], cwd=SERVER, env={**os.environ, "LC_ALL": "en_US.UTF-8", **self.env, "DASHHUB_DATA": str(self.data)},
                                     stdout=out, stderr=subprocess.STDOUT)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)

    def tail(self):
        return self.log.read_text("utf-8", "replace")[-4000:] if self.log.exists() else ""


async def until(check, timeout=30.0, what="condition", step=0.25):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = await check()
            if last:
                return last
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError, KeyError):
            pass
        await asyncio.sleep(step)
    raise AssertionError(f"timed out waiting for {what} (last: {last!r})")


def _fake_ha_module():
    source = (ROOT / "plugins" / "homeassistant" / "test_homeassistant.py").read_text("utf-8")
    source = source[:source.rindex("asyncio.run(main())")]
    keep = os.environ.get("DASHHUB_DATA")
    namespace = {"__file__": str(ROOT / "plugins" / "homeassistant" / "test_homeassistant.py"), "__name__": "fake_ha"}
    try:
        exec(compile(source, namespace["__file__"], "exec"), namespace)
    finally:
        if keep is None:
            os.environ.pop("DASHHUB_DATA", None)
        else:
            os.environ["DASHHUB_DATA"] = keep
    return namespace


async def fake_home_assistant():
    module = _fake_ha_module()
    TOKEN, FakeHA = module["TOKEN"], module["FakeHA"]
    fake = FakeHA()
    app = web.Application()
    app.router.add_get("/api/websocket", fake.socket)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return fake, runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}", TOKEN


ECHO_EXTENSION = '''
from pathlib import Path
from dashhub.api import Plugin, action, field
from dashhub.paths import DATA

class Echo(Plugin):
    id = "echo"
    name = "Echo"

    @action("touch", "Write a file on this PC", fields=[field("text", "Text")])
    async def touch(self, text=""):
        with (DATA / "echo.txt").open("a", encoding="utf-8") as f:
            f.write(text + "\\n")
        self.host.set_state("echo", {"last": text})
'''
