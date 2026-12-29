"""The Wi-Fi network this PC can make itself, for a place where devices on the same Wi-Fi cannot see each other."""
import asyncio
import re
import secrets
import shutil
import sys
import time

import psutil

from ..platform.interfaces import networks

RETRY = 60
NAME = "DashHub direct"


class HotspotError(Exception):
    """The reason, one of the `direct.why_*` texts of the editor."""


# Windows

class WindowsHotspot:
    """The mobile hotspot of Windows, with the name and password it already has."""

    WHY = {1: "policy", 2: "hardware", 3: "operator", 4: "edition", 5: "hardware", 7: "hardware"}
    FAILED = {3: "wifi_off", 6: "busy", 8: "no_network"}

    def _manager(self):
        from winsdk.windows.networking.connectivity import NetworkInformation
        from winsdk.windows.networking.networkoperators import NetworkOperatorTetheringManager as Manager

        first = NetworkInformation.get_internet_connection_profile()
        why = ""
        for profile in ([first] if first else []) + list(NetworkInformation.get_connection_profiles()):
            can = int(Manager.get_tethering_capability_from_connection_profile(profile))
            if can == 0:
                return Manager.create_from_connection_profile(profile), profile.profile_name
            why = why or self.WHY.get(can, "failed")
        raise HotspotError(why or "no_network")

    def _read(self):
        manager, via = self._manager()
        point = manager.get_current_access_point_configuration()
        on = int(manager.tethering_operational_state) == 1
        return {"on": on, "ssid": point.ssid, "password": point.passphrase, "via": via, "clients": manager.client_count if on else 0,
                "ip": next((n["ip"] for n in networks() if n["ip"].startswith("192.168.137.")), "") if on else ""}

    async def read(self):
        return await asyncio.to_thread(self._read)

    async def turn(self, on):
        manager, _ = self._manager()
        result = await (manager.start_tethering_async() if on else manager.stop_tethering_async())
        if int(result.status):
            raise HotspotError(self.FAILED.get(int(result.status), "failed"))


# Linux

def wifi_cards(text):
    """The Wi-Fi cards of `nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device`: [(device, state, connection)]."""
    rows = [re.split(r"(?<!\\):", line, maxsplit=3) for line in text.splitlines()]
    return [(r[0], r[2], r[3].replace("\\:", ":")) for r in rows if len(r) == 4 and r[1] == "wifi"]


class LinuxHotspot:
    async def _nmcli(self, *args):
        from ..platform.xdg import arun

        return await arun("env", "LC_ALL=C", "nmcli", *args, timeout=40)

    async def _card(self):
        if not shutil.which("nmcli"):
            raise HotspotError("no_manager")
        cards = wifi_cards(await self._nmcli("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"))
        if not cards:
            raise HotspotError("hardware")
        # Ours first, then a card that is free: making a network takes a card off the Wi-Fi it is on.
        cards.sort(key=lambda c: (c[2] != NAME, c[1] == "connected"))
        for device, state, connection in cards:
            if "yes" in await self._nmcli("-g", "WIFI-PROPERTIES.AP", "device", "show", device):
                if state == "unavailable":
                    raise HotspotError("wifi_off")
                return device, connection if state == "connected" else ""
        raise HotspotError("hardware")

    async def _known(self):
        try:
            out = await self._nmcli("-s", "-e", "no", "-g", "802-11-wireless.ssid,802-11-wireless-security.psk", "connection", "show", NAME)
        except Exception:
            return "", ""
        ssid, _, password = out.strip("\n").partition("\n")
        return ssid, password.strip()

    async def read(self):
        device, connection = await self._card()
        on = connection == NAME
        ssid, password = await self._known()
        return {"on": on, "ssid": ssid, "password": password, "via": "", "drops": "" if on else connection, "clients": None,
                "ip": next((n["ip"] for n in networks() if n["name"] == device), "") if on else ""}

    async def turn(self, on):
        device, _ = await self._card()
        try:
            if not on:
                await self._nmcli("connection", "down", NAME)
            elif (await self._known())[0]:
                await self._nmcli("connection", "up", NAME, "ifname", device)
            else:
                await self._nmcli("device", "wifi", "hotspot", "ifname", device, "con-name", NAME,
                                  "ssid", f"DashHub-{secrets.token_hex(2)}", "password", "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10)))
        except RuntimeError as error:
            print(f"Hotspot: {error}", flush=True)
            raise HotspotError("failed") from None


# macOS

class MacHotspot:
    """macOS only lets its owner turn Internet Sharing on: DashHub sees the network it makes and says how."""

    async def read(self):
        ip = next((n["ip"] for n in networks() if n["name"].startswith("bridge") and n["ip"].startswith("192.168.2.")), "")
        stats = psutil.net_if_stats()
        wired = next((n["ip"] for n in networks() if n["kind"] == "lan" and n["name"] != "en0" and n["name"].startswith("en") and stats[n["name"]].isup), "")
        return {"on": bool(ip), "ssid": "", "password": "", "via": "", "clients": None, "ip": ip, "manual": True, "wired": bool(wired)}

    async def turn(self, on):
        from ..platform.xdg import arun

        await arun("/usr/bin/open", "x-apple.systempreferences:com.apple.Sharing-Settings.extension")


def maker_here():
    if sys.platform == "win32":
        return WindowsHotspot()
    return MacHotspot() if sys.platform == "darwin" else LinuxHotspot()


class Hotspot:
    def __init__(self, settings, maker=maker_here):
        self.settings, self.maker = settings, maker()
        self.lock = asyncio.Lock()
        self.tried = -RETRY

    async def status(self):
        out = {"on": False, "why": "", "keep": bool(self.settings.get("hotspot")), "port": self.settings["port"], "os": sys.platform}
        if self.settings.get("_server"):
            return {**out, "why": "server"}
        try:
            out.update(await self.maker.read())
        except HotspotError as error:
            out["why"] = str(error)
        except Exception as error:
            print(f"Hotspot: {error!r}", flush=True)
            out["why"] = "failed"
        # Offered to screens for as long as it is up, even when the owner chose which addresses this PC gives out.
        self.settings["_hotspot"] = out.get("ip") or ""
        return out

    async def turn(self, on, by_itself=False):
        async with self.lock:
            if by_itself and not self.settings.get("hotspot"):
                return await self.status()
            await self.maker.turn(on)
            for _ in range(20):
                now = await self.status()
                if now["on"] == on and (now.get("ip") or not on) or now.get("manual"):
                    break
                await asyncio.sleep(0.5)
            return now

    async def tend(self):
        """Windows turns the network off after a few minutes with no device on it, and every system does when the PC sleeps."""
        if not self.settings.get("hotspot") or self.settings.get("_server") or time.monotonic() - self.tried < RETRY:
            return
        now = await self.status()
        if now["on"] or now["why"] or now.get("manual"):
            return
        self.tried = time.monotonic()
        try:
            await self.turn(True, by_itself=True)
        except Exception as error:
            print(f"Hotspot not turned on: {error}", flush=True)
