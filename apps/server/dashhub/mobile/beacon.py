import hashlib
import platform
import time
import traceback

from ..core.paths import hotspot_ip

SERVICE = "_dashhub._tcp.local."
MAX_ADDRESSES = 8
RETRY = 300


def advert(settings):
    """What a paired phone needs to try this DashHub again. It still asks for a proof before it trusts an address."""
    addresses = list(dict.fromkeys([settings["pc_ip"], *(settings.get("_addresses") or settings.get("_local") or ()), hotspot_ip(settings)]))
    return tuple(ip for ip in addresses if ip and not ip.startswith("127."))[:MAX_ADDRESSES], settings["port"]


class Beacon:
    """Announces DashHub on the local network, only while an Android device is paired over Wi-Fi: nothing else looks for it."""

    def __init__(self):
        self.zeroconf = self.sent = self.failed = None
        self.failed_at = 0

    async def update(self, settings, wanted):
        now = advert(settings) if wanted else None
        if now is not None and not now[0]:
            now = None
        if now == self.sent or (now is not None and now == self.failed and time.monotonic() - self.failed_at < RETRY):
            return
        await self.close()
        if now is None:
            return
        from zeroconf import IPVersion, ServiceInfo
        from zeroconf.asyncio import AsyncZeroconf

        addresses, port = now
        # The PC's name stays out of it: the service is named after a digest, like the host it points to.
        tag = hashlib.sha256(f"{platform.node()}:{port}".encode()).hexdigest()[:8]
        try:
            self.zeroconf = AsyncZeroconf(ip_version=IPVersion.V4Only)
            await self.zeroconf.async_register_service(ServiceInfo(
                SERVICE, f"DashHub-{tag}.{SERVICE}", port=port, parsed_addresses=list(addresses),
                properties={"ip": ",".join(addresses)}, server=f"dashhub-{tag}.local."), allow_name_change=True)
            self.sent, self.failed = now, None
        except Exception:
            print(f"beacon: {traceback.format_exc()}", flush=True)
            await self.close()
            self.failed, self.failed_at = now, time.monotonic()

    async def close(self):
        zeroconf, self.zeroconf, self.sent = self.zeroconf, None, None
        if zeroconf:
            try:
                await zeroconf.async_unregister_all_services()
            finally:
                await zeroconf.async_close()
