"""Turning the screens back on, switching Wi-Fi and Bluetooth, and the volume of each app, on each system."""
import asyncio
import json
import re
import subprocess
import sys
import time

from .sensors import slug

FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


async def _run(*cmd, timeout=10):
    if sys.platform.startswith("linux"):
        from dashhub.xdg import arun

        return await arun(*cmd, timeout=timeout)
    out = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True, timeout=timeout,
                                  stdin=subprocess.DEVNULL, creationflags=FLAGS)
    if out.returncode:
        raise RuntimeError((out.stderr or out.stdout).strip() or f"{cmd[0]}: exit {out.returncode}")
    return out.stdout


def _have(name):
    from shutil import which

    return which(name) is not None


async def _first(*attempts):
    error = None
    for attempt in attempts:
        try:
            return await attempt()
        except Exception as e:  # noqa: BLE001 - the next way may work
            error = e
    raise RuntimeError(str(error) if error else "unavailable")


# Screens

def _windows_wake():
    import ctypes

    ctypes.windll.kernel32.SetThreadExecutionState(0x2)  # ES_DISPLAY_REQUIRED, once
    ctypes.windll.user32.mouse_event(0x1, 0, 0, 0, 0)  # a move of zero pixels counts as input


async def wake_screen():
    if sys.platform == "win32":
        return await asyncio.to_thread(_windows_wake)
    if sys.platform == "darwin":
        return await _run("/usr/bin/caffeinate", "-u", "-t", "2")

    async def kde():
        return await _run("kscreen-doctor", "--dpms", "on")

    async def x11():
        return await _run("xset", "dpms", "force", "on")

    async def gnome():
        from dashhub import dbus

        await dbus.call("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "SetActive", "b", [False])

    await _first(kde, x11, gnome)


# Wi-Fi and Bluetooth. `turn` is "on", "off" or "toggle".

def rfkill_blocked(text, kind):
    """True when every `kind` radio ("wlan" or "bluetooth") in `rfkill -J` is blocked, None when there is none."""
    devices = [d for d in (json.loads(text or "{}").get("rfkilldevices") or []) if d.get("type") == kind]
    if not devices:
        return None
    return all("blocked" in (d.get("soft"), d.get("hard")) for d in devices)


def wanted_state(turn, on):
    return (not on) if turn == "toggle" else turn == "on"


async def _windows_radio(kind, turn):
    from winsdk.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

    if await Radio.request_access_async() != RadioAccessStatus.ALLOWED:
        raise RuntimeError("core.pc_radio_denied")
    want = RadioKind.WI_FI if kind == "wifi" else RadioKind.BLUETOOTH
    radios = [r for r in await Radio.get_radios_async() if r.kind == want]
    if not radios:
        raise RuntimeError("core.pc_no_radio")
    on = wanted_state(turn, any(r.state == RadioState.ON for r in radios))
    for r in radios:
        await r.set_state_async(RadioState.ON if on else RadioState.OFF)


def mac_wifi_device(text):
    """The Wi-Fi interface (en0...) from `networksetup -listallhardwareports`."""
    m = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\s*\nDevice: (\S+)", text)
    return m[1] if m else None


IOBLUETOOTH = "/System/Library/Frameworks/IOBluetooth.framework/IOBluetooth"


def _mac_bluetooth(turn):
    """The power switch System Settings uses, read and set without any extra tool."""
    import ctypes

    lib = ctypes.CDLL(IOBLUETOOTH)
    read, write = lib.IOBluetoothPreferenceGetControllerPowerState, lib.IOBluetoothPreferenceSetControllerPowerState
    read.restype, write.argtypes = ctypes.c_int, [ctypes.c_int]
    on = wanted_state(turn, bool(read()))
    write(1 if on else 0)
    for _ in range(20):
        if bool(read()) == on:
            return
        time.sleep(0.1)
    raise RuntimeError("core.pc_mac_bluetooth_refused")


async def _mac_radio(kind, turn):
    if kind == "bluetooth":
        try:
            return await asyncio.to_thread(_mac_bluetooth, turn)
        except (OSError, AttributeError, RuntimeError) as e:
            if not _have("blueutil"):
                raise RuntimeError(str(e) if str(e).startswith("core.") else "core.pc_needs_blueutil")
        on = (await _run("blueutil", "--power")).strip() == "1"
        await _run("blueutil", "--power", "1" if wanted_state(turn, on) else "0")
        return
    device = mac_wifi_device(await _run("/usr/sbin/networksetup", "-listallhardwareports"))
    if not device:
        raise RuntimeError("core.pc_no_radio")
    on = (await _run("/usr/sbin/networksetup", "-getairportpower", device)).strip().endswith("On")
    await _run("/usr/sbin/networksetup", "-setairportpower", device, "on" if wanted_state(turn, on) else "off")


async def _linux_radio(kind, turn):
    async def network_manager():
        if kind == "wifi":
            on = (await _run("nmcli", "radio", "wifi")).strip() == "enabled"
            await _run("nmcli", "radio", "wifi", "on" if wanted_state(turn, on) else "off")
        else:
            on = "Powered: yes" in await _run("bluetoothctl", "show")
            await _run("bluetoothctl", "power", "on" if wanted_state(turn, on) else "off")

    async def rfkill():
        name = "wlan" if kind == "wifi" else "bluetooth"
        blocked = rfkill_blocked(await _run("rfkill", "-J"), name)
        if blocked is None:
            raise RuntimeError("core.pc_no_radio")
        await _run("rfkill", "unblock" if wanted_state(turn, not blocked) else "block", name)

    await _first(network_manager, rfkill)


async def radio(kind, turn):
    if kind not in ("wifi", "bluetooth") or turn not in ("on", "off", "toggle"):
        raise ValueError("core.pc_no_radio")
    if sys.platform == "win32":
        return await _windows_radio(kind, turn)
    if sys.platform == "darwin":
        return await _mac_radio(kind, turn)
    return await _linux_radio(kind, turn)


# Volume of each app, 0 to 100, keyed by slug(app name). macOS has no public way to set it.

def _exe(process):
    try:
        return process.exe()
    except Exception:  # noqa: BLE001 - a protected process keeps its path to itself
        return ""


def _windows_sessions():
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        out = {}
        for session in AudioUtilities.GetAllSessions():
            if session.Process is None:
                continue
            name = session.Process.name().removesuffix(".exe")
            volume = session.SimpleAudioVolume
            entry = out.setdefault(slug(name), {"name": name, "volume": round(volume.GetMasterVolume() * 100), "muted": bool(volume.GetMute()),
                                                "playing": False, "exe": _exe(session.Process)})
            entry["playing"] = entry["playing"] or session.State == 1  # AudioSessionStateActive
        return out
    finally:
        comtypes.CoUninitialize()


def _windows_set(app, level=None, mute=None):
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        found = False
        for session in AudioUtilities.GetAllSessions():
            if session.Process is not None and slug(session.Process.name().removesuffix(".exe")) == app:
                if level is not None:
                    session.SimpleAudioVolume.SetMasterVolume(level / 100, None)
                if mute is not None:
                    session.SimpleAudioVolume.SetMute(int(mute), None)
                found = True
        return found
    finally:
        comtypes.CoUninitialize()


def sink_inputs(items):
    """`pactl -f json list sink-inputs` as {slug: {"name", "volume", "indexes", "muted", "playing", "exe"}}."""
    out = {}
    for item in items:
        props = item.get("properties") or {}
        name = props.get("application.name") or props.get("application.process.binary")
        if not name:
            continue
        values = [c.get("value_percent", "0%") for c in (item.get("volume") or {}).values() if isinstance(c, dict)]
        levels = [int(str(v).rstrip("%") or 0) for v in values]
        entry = out.setdefault(slug(name), {"name": name, "volume": round(sum(levels) / len(levels)) if levels else 0, "indexes": [],
                                            "muted": True, "playing": False, "exe": props.get("application.process.binary") or ""})
        entry["indexes"].append(item.get("index"))
        entry["muted"] = entry["muted"] and bool(item.get("mute"))
        entry["playing"] = entry["playing"] or not item.get("corked")
    return out


async def _linux_sessions():
    from dashhub.xdg import which

    if not which("pactl"):
        return {}
    return sink_inputs(json.loads(await _run("pactl", "-f", "json", "list", "sink-inputs") or "[]"))


async def apps():
    try:
        if sys.platform == "win32":
            return await asyncio.to_thread(_windows_sessions)
        if sys.platform.startswith("linux"):
            return await _linux_sessions()
    except (OSError, RuntimeError, ValueError, ImportError):
        pass
    return {}


async def set_app_volume(app, level):
    level = max(0, min(100, round(float(level))))
    if sys.platform == "win32":
        found = await asyncio.to_thread(_windows_set, app, level)
    elif sys.platform.startswith("linux"):
        entry = (await _linux_sessions()).get(app)
        for index in (entry or {}).get("indexes", []):
            await _run("pactl", "set-sink-input-volume", str(index), f"{level}%")
        found = bool(entry)
    else:
        raise RuntimeError("core.pc_not_on_mac")
    if not found:
        raise RuntimeError("core.pc_app_not_playing")


def spread(volumes):
    """How far below the loudest each app is."""
    top = max(volumes.values())
    return {app: volume - top for app, volume in volumes.items()}


def shifted(spread, level):
    """The loudest lands on `level` and every other app keeps its distance to it, as far as 0 and 100 allow."""
    level = max(0, min(100, round(float(level))))
    return {app: max(0, min(100, level + below)) for app, below in spread.items()}


async def set_app_mute(app, mute):
    if sys.platform == "win32":
        found = await asyncio.to_thread(_windows_set, app, None, mute)
    elif sys.platform.startswith("linux"):
        entry = (await _linux_sessions()).get(app)
        for index in (entry or {}).get("indexes", []):
            await _run("pactl", "set-sink-input-mute", str(index), "1" if mute else "0")
        found = bool(entry)
    else:
        raise RuntimeError("core.pc_not_on_mac")
    if not found:
        raise RuntimeError("core.pc_app_not_playing")
