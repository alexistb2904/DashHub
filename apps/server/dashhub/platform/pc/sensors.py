"""What the PC is doing that the system extension does not show: microphone and camera use, and the owner's command sensors."""
import asyncio
import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
MAX_COMMANDS = 20
MAX_OUTPUT = 200
OWN = {Path(sys.executable).stem.lower(), "dashhub"}


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:40]


def parse_commands(text):
    """One sensor a line, `name = command`. Blank lines and lines starting with # are skipped."""
    out = {}
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, cmd = line.partition("=")
        name, cmd = slug(name), cmd.strip()
        if sep and name and cmd and name not in out and len(out) < MAX_COMMANDS:
            out[name] = cmd
    return out


def value_of(output):
    text = output.strip()[:MAX_OUTPUT]
    try:
        number = float(text.replace(",", "."))
    except ValueError:
        return text
    if number != number or number in (float("inf"), float("-inf")):
        return text
    return int(number) if number.is_integer() and "." not in text and "," not in text else number


async def run_command(cmd, timeout):
    env = None
    if sys.platform.startswith("linux"):
        from dashhub.platform.xdg import clean_env

        env = clean_env()
    proc = await asyncio.create_subprocess_shell(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                 stderr=subprocess.DEVNULL, env=env, creationflags=FLAGS)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return None
    except BaseException:
        if proc.returncode is None:
            proc.kill()
        raise
    return value_of(out.decode("oem" if sys.platform == "win32" else "utf-8", errors="replace"))


# Windows keeps, for each app allowed to use the microphone or the camera, when it last started and stopped.
# An app whose last stop is 0 is using the device now.

def package_label(name):
    return name.split("_")[0].rsplit(".", 1)[-1]


def exe_label(name):
    return Path(name.replace("#", "\\").replace("\\", "/")).stem


_consents, _consents_lock = {}, threading.Lock()
CONSENT_FOR = 300


def _windows_apps(kind):
    # Two extensions ask at the same time: the second one waits for the new answer.
    with _consents_lock:
        return _watched_apps(kind)


def _watched_apps(kind):
    """Read again once Windows reports a change below the keys, or after a while."""
    import win32api
    import win32event
    import winreg

    known = _consents.get(kind)
    if not known:
        known = _consents[kind] = {"changed": win32event.CreateEvent(None, False, True, None), "keys": [], "until": 0, "apps": []}
    if win32event.WaitForSingleObject(known["changed"], 0) and time.monotonic() < known["until"]:
        return known["apps"]
    if time.monotonic() >= known["until"]:
        known["keys"] = []
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            with contextlib.suppress(OSError):
                known["keys"].append(winreg.OpenKey(root, f"{CONSENT}\\{kind}"))
        # A key that is not there yet can't be watched.
        known["until"] = time.monotonic() + (CONSENT_FOR if len(known["keys"]) == 2 else 5)
    try:
        for key in known["keys"]:
            # Asked before reading, so a change during the reading is seen at the next call.
            win32api.RegNotifyChangeKeyValue(key, True, 5 | 0x10000000, known["changed"], True)
    except win32api.error:
        known["until"] = 0
    known["apps"] = _read_apps(kind)
    return known["apps"]


def _read_apps(kind):
    import winreg

    def children(key):
        index = 0
        while True:
            try:
                yield winreg.EnumKey(key, index)
            except OSError:
                return
            index += 1

    def active(parent, name):
        try:
            with winreg.OpenKey(parent, name) as key:
                return winreg.QueryValueEx(key, "LastUsedTimeStop")[0] == 0 and winreg.QueryValueEx(key, "LastUsedTimeStart")[0] > 0
        except OSError:
            return False

    apps = set()
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            base = winreg.OpenKey(root, f"{CONSENT}\\{kind}")
        except OSError:
            continue
        with base:
            for name in list(children(base)):
                if name == "NonPackaged":
                    with winreg.OpenKey(base, name) as exes:
                        apps.update(exe_label(exe) for exe in list(children(exes)) if active(exes, exe))
                elif active(base, name):
                    apps.add(package_label(name))
    return sorted(a for a in apps if a.lower() not in OWN)


def recording_apps(outputs, sources):
    """The apps recording from a microphone, from `pactl -f json list source-outputs` and `... sources`.
    A stream that reads a speaker's monitor, or that is paused, is not a microphone in use."""
    monitors = {s.get("index") for s in sources if s.get("monitor_of_sink") not in (None, "", "n/a")
                or str(s.get("name", "")).endswith(".monitor")}
    apps = set()
    for out in outputs:
        props = out.get("properties") or {}
        if out.get("source") in monitors or out.get("corked") or str(props.get("application.process.id")) == str(os.getpid()):
            continue
        apps.add(props.get("application.name") or props.get("application.process.binary") or "?")
    return sorted(apps)


def camera_pids(proc=Path("/proc")):
    """The programs holding a /dev/video device open. Only our own user's processes can be read, which is what matters."""
    apps = set()
    for pid in proc.iterdir():
        if not pid.name.isdigit() or pid.name == str(os.getpid()):
            continue
        try:
            fds = list((pid / "fd").iterdir())
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            if target.startswith("/dev/video"):
                try:
                    apps.add((pid / "comm").read_text(errors="replace").strip())
                except OSError:
                    apps.add(pid.name)
                break
    return sorted(apps)


async def _linux_mic():
    from dashhub.platform.xdg import arun, which

    if not which("pactl"):
        return None
    outputs = json.loads(await arun("pactl", "-f", "json", "list", "source-outputs") or "[]")
    if not outputs:
        return []
    sources = json.loads(await arun("pactl", "-f", "json", "list", "sources") or "[]")
    return recording_apps(outputs, sources)


def _mac_mic():
    from dashhub.platform.macos import activity, coreaudio as ca

    h = ca.hal()
    pids = ca.process_pids(ca.RECORDING, h)
    if pids is not None:
        return activity.app_names(pids)
    device = ca.default_device(True, h)
    if not device:
        return None
    running = h.u32(device, ca.RUNNING_SOMEWHERE)
    return None if running is None else ([""] if running else [])


def _mac_camera():
    from dashhub.platform.macos import activity

    on = activity.camera_on()
    return None if on is None else ([""] if on else [])


async def microphone():
    """The apps using a microphone, [""] when one is in use by an app that cannot be named, None when unknown."""
    try:
        if sys.platform == "win32":
            return await asyncio.to_thread(_windows_apps, "microphone")
        if sys.platform == "darwin":
            return await asyncio.to_thread(_mac_mic)
        return await _linux_mic()
    except (OSError, RuntimeError, ValueError, ImportError):
        return None


async def camera():
    try:
        if sys.platform == "win32":
            return await asyncio.to_thread(_windows_apps, "webcam")
        if sys.platform == "darwin":
            return await asyncio.to_thread(_mac_camera)
        if sys.platform.startswith("linux"):
            return await asyncio.to_thread(lambda: camera_pids() if any(Path("/dev").glob("video*")) else [])
    except (OSError, RuntimeError, ImportError):
        pass
    return None
