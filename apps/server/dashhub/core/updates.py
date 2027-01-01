import asyncio
import json
import re
import sys
import time

import aiohttp

from . import desktop_app
from .paths import BUNDLE
from .whatsnew import REPO, TIMEOUT

ACTIONS = ("check", "install", "automatic")
SERVER_TAG = re.compile(r"^server-v(\d+\.\d+\.\d+)$")
DAY = 24 * 3600


def parse(version):
    try:
        return tuple(int(part) for part in str(version).split("."))
    except ValueError:
        return None


def server_version():
    try:
        return (BUNDLE / "apps" / "server" / "VERSION").read_text().strip()
    except OSError:
        return ""


def newest_server(releases):
    found = [(match.group(1), r.get("body") or "") for r in releases if isinstance(r, dict)
             and not r.get("draft") and not r.get("prerelease") and (match := SERVER_TAG.match(str(r.get("tag_name") or "")))]
    return max(found, key=lambda f: parse(f[0]), default=None)


class ServerUpdates:
    """A server is updated by its host (a new image or a new checkout), so this only tells which version is out."""

    def __init__(self):
        self.state = {"supported": True, "server": True, "status": "idle", "current": server_version() or "dev",
                      "latest": None, "notes": "", "checked": None, "error": None}
        self.task = None

    def snapshot(self):
        return self.state

    def receive(self, raw):
        pass

    def request(self, action, value=None):
        if action != "check":
            return False
        if not self.task or self.task.done():
            self.state = {**self.state, "status": "checking"}
            self.task = asyncio.create_task(self.check())
        return True

    async def check(self):
        self.state = {**self.state, "status": "checking"}
        try:
            async with aiohttp.ClientSession(timeout=TIMEOUT) as http:
                url = f"https://api.github.com/repos/{REPO}/releases?per_page=50"
                async with http.get(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "DashHub"}) as r:
                    r.raise_for_status()
                    found = newest_server(await r.json())
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            self.state = {**self.state, "status": "error", "checked": time.time()}
            return
        latest, notes = found or (None, "")
        current = parse(self.state["current"])
        newer = latest is not None and (current is None or parse(latest) > current)
        self.state = {**self.state, "status": "available" if newer else "up_to_date", "latest": latest if newer else None,
                      "notes": notes if newer else "", "checked": time.time()}

    async def watch(self):
        while True:
            await self.check()
            await asyncio.sleep(DAY)


class Updates:
    def __init__(self, managed, notify, ask, write=None):
        self.managed = managed
        self.notify = notify
        self.ask = ask
        self.asked = self.asking = None
        self.write = write or (lambda line: print(line, file=sys.__stdout__, flush=True))
        self.state = {"supported": False, "status": "unsupported", "reason": "starting" if managed else "unmanaged"}

    def snapshot(self):
        return self.state

    def receive(self, raw):
        try:
            state = json.loads(raw)
        except ValueError:
            return
        if not isinstance(state, dict) or not isinstance(state.get("status"), str):
            return
        before = self.state.get("status")
        self.state = state
        if state["status"] == "ready" and before != "ready" and state.get("latest"):
            self.notify(str(state["latest"]))
        # A download that failed is asked about too, or a slow connection keeps an old version for good.
        if state["status"] in ("ready", "error") and state.get("latest") and state["latest"] != self.asked:
            self.asked = state["latest"]
            self.asking = self.ask(state)

    def request(self, action, value=None):
        if not self.managed or action not in ACTIONS:
            return False
        line = {"event": "update", "action": action}
        if action == "automatic":
            line["value"] = bool(value)
        self.write(desktop_app.line(line))
        return True
