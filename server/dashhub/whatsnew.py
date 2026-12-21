import os
import platform
import re
import sys

import aiohttp

from .paths import FROZEN

REPO = os.getenv("DASHHUB_RELEASES_REPO", "alexistb2904/DashHub")
MAX_FEEDBACK = 1000
LEAD = re.compile(r"\*\*(.+?)\*\*")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
TIMEOUT = aiohttp.ClientTimeout(total=10)
_notes = {}


def plain(text):
    return LINK.sub(r"\1", text).replace("**", "").replace("`", "").strip().rstrip(":")


def highlights(body):
    sections, keep = [], True
    for line in body.splitlines():
        if line.startswith("## "):
            keep = not line[3:].strip().lower().startswith("download")
        elif keep and line.startswith("### "):
            sections.append({"title": re.sub(r"^\W+", "", line[4:]).strip(), "items": []})
        elif keep and line.startswith("- "):
            lead = LEAD.match(line[2:])
            if not sections:
                sections.append({"title": "", "items": []})
            sections[-1]["items"].append(plain(lead.group(1) if lead else line[2:]))
    return [s for s in sections if s["items"]]


async def release(tag):
    if tag not in _notes:
        url = f"https://api.github.com/repos/{REPO}/releases/tags/{tag}"
        async with aiohttp.ClientSession(timeout=TIMEOUT) as http:
            async with http.get(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "DashHub"}) as r:
                r.raise_for_status()
                _notes[tag] = highlights((await r.json()).get("body") or "")
    return _notes[tag]


def _package(env):
    for key, name in (("APPIMAGE", "AppImage"), ("FLATPAK_ID", "Flatpak"), ("SNAP", "Snap")):
        if env.get(key):
            return name
    return "installed" if FROZEN else "source"


def system(env=None):
    """What tells one setup from another when something misbehaves. No name, no address and no path in it."""
    env = os.environ if env is None else env
    found = {"arch": platform.machine(), "package": _package(env)}
    if sys.platform == "linux":
        try:
            release = platform.freedesktop_os_release()
        except OSError:
            release = {}
        found["system"] = release.get("PRETTY_NAME") or release.get("NAME") or ""
        found["desktop"] = " ".join(v for v in (env.get("XDG_CURRENT_DESKTOP"), env.get("XDG_SESSION_TYPE")) if v)
    elif sys.platform == "win32":
        found["system"] = f"Windows {platform.release()} {platform.version()}"
    elif sys.platform == "darwin":
        found["system"] = f"macOS {platform.mac_ver()[0]}"
    return {key: value[:80] for key, value in found.items() if value}
