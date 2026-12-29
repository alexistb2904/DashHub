import asyncio
import ipaddress
import socket
import time

from ..mobile.companion import BLUETOOTH, clean_text


def _reverse_name(ip):
    try:
        name, _ = socket.getnameinfo((ip, 0), socket.NI_NAMEREQD)
        name = clean_text(name.rstrip("."))
        return name if name != ip else ""
    except OSError:
        return ""


class DeviceNames:
    def __init__(self):
        self.cache = {}
        self.pending = {}

    async def resolve(self, ip):
        try:
            name = await asyncio.to_thread(_reverse_name, ip)
            self.cache.pop(ip, None)
            self.cache[ip] = (name, time.monotonic() + (300 if name else 60))
            if len(self.cache) > 256:
                self.cache.pop(next(iter(self.cache)))
        finally:
            self.pending.pop(ip, None)

    def names(self, addresses):
        now = time.monotonic()
        found = {}
        for ip in addresses:
            try:
                address = ipaddress.IPv4Address(ip)
            except ipaddress.AddressValueError:
                continue
            if not address.is_private or address.is_loopback or address.is_unspecified:
                continue
            name, expires = self.cache.get(ip, ("", 0))
            if name:
                found[ip] = name
            if expires <= now and ip not in self.pending and len(self.pending) < 4:
                self.pending[ip] = asyncio.create_task(self.resolve(ip))
        return found


def known_names(app, addresses, wifi=None):
    settings = app["settings"]
    service = app.get("companion")
    wifi = (service.wifi_devices() if service else {}) if wifi is None else wifi
    names = {ip: service.devices[uid]["name"] for ip, uid in wifi.items()}
    names.update((ip, service.devices[uid]["name"]) for ip in addresses if ip.startswith(BLUETOOTH) and (uid := service.uid_at(ip)))
    for row in (*settings["clients"], *settings["casts"]):
        if isinstance(row, dict) and row.get("ip") and row.get("name"):
            names[row["ip"]] = row["name"]
    resolver = app.get("device_names")
    if resolver:
        names.update(resolver.names(ip for ip in addresses if ip not in names))
    return names


def address_label(ip, names):
    name = names.get(ip)
    if ip.startswith(BLUETOOTH):
        return name or "Bluetooth"
    return f"{ip} ({name})" if name and name != ip else ip
