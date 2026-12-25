import asyncio

from .base import COLORS, DIGITS, Adapter, Unpaired

KEYS = {
    "power": "POWER", "up": "DPAD_UP", "down": "DPAD_DOWN", "left": "DPAD_LEFT", "right": "DPAD_RIGHT", "ok": "DPAD_CENTER", "back": "BACK",
    "home": "HOME", "menu": "MENU", "info": "INFO", "guide": "GUIDE", "settings": "SETTINGS", "search": "SEARCH",
    "volume_up": "VOLUME_UP", "volume_down": "VOLUME_DOWN", "mute": "VOLUME_MUTE", "channel_up": "CHANNEL_UP", "channel_down": "CHANNEL_DOWN",
    "input": "TV_INPUT", "play_pause": "MEDIA_PLAY_PAUSE", "play": "MEDIA_PLAY", "pause": "MEDIA_PAUSE", "stop": "MEDIA_STOP",
    "previous": "MEDIA_PREVIOUS", "next": "MEDIA_NEXT", "rewind": "MEDIA_REWIND", "forward": "MEDIA_FAST_FORWARD", "record": "MEDIA_RECORD",
    "subtitles": "CAPTIONS", **{c: f"PROG_{c.upper()}" for c in COLORS}, **{d: d for d in DIGITS}, "enter": "ENTER", "delete": "DEL",
}
# The device does not list its apps, so these are the common ones by the name the store gives them. Any other can be typed.
APPS = {
    "com.netflix.ninja": "Netflix", "com.google.android.youtube.tv": "YouTube", "com.amazon.amazonvideo.livingroom": "Prime Video",
    "com.disney.disneyplus": "Disney+", "com.apple.atve.androidtv.appletv": "Apple TV", "com.plexapp.android": "Plex", "org.xbmc.kodi": "Kodi",
    "org.jellyfin.androidtv": "Jellyfin", "com.spotify.tv.android": "Spotify", "tv.twitch.android.app": "Twitch", "org.videolan.vlc": "VLC",
    "com.crunchyroll.crunchyroid": "Crunchyroll", "com.valvesoftware.steamlink": "Steam Link", "tv.arte.plus7": "ARTE",
    "com.google.android.youtube.tvmusic": "YouTube Music", "com.android.vending": "Play Store",
}
STARTED = 8


def client(hub, address):
    from androidtvremote2 import AndroidTVRemote

    folder = hub.data_dir
    return AndroidTVRemote("DashHub", str(folder / "remotes.androidtv.pem"), str(folder / "remotes.androidtv.key"), address)


class AndroidTV(Adapter):
    kind = "androidtv"
    keys = tuple(KEYS)

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.remote = None
        self.apps = [{"id": k, "name": v} for k, v in APPS.items()]

    @property
    def can(self):
        return ("apps", "text", "on", "off") if self.state["online"] else ("apps", "text")

    async def session(self):
        from androidtvremote2 import CannotConnect, ConnectionClosed, InvalidAuth

        remote = self.remote = client(self.hub, self.address)
        lost = asyncio.Event()
        remote.add_is_on_updated_callback(lambda on: self.update(power=bool(on)))
        remote.add_current_app_updated_callback(lambda app: self.update(app=app or None))
        remote.add_volume_info_updated_callback(self._volume)
        remote.add_is_available_updated_callback(lambda there: None if there else lost.set())
        try:
            await remote.async_generate_cert_if_missing()
            async with asyncio.timeout(STARTED):
                await remote.async_connect()
            self.online()
            self.update(power=remote.is_on, app=remote.current_app or None)
            self._volume(remote.volume_info)
            remote.keep_reconnecting(lost.set)
            await lost.wait()
        except InvalidAuth as e:
            raise Unpaired from e
        except (CannotConnect, ConnectionClosed) as e:
            raise ConnectionError(str(e)) from e
        finally:
            self.remote = None
            remote.disconnect()

    def _volume(self, info):
        top = (info or {}).get("max") or 0
        # A box that leaves the sound to the TV answers with a scale of 0.
        self.update(volume=round(info["level"] / top, 3) if top else None, muted=bool(info["muted"]) if top else None)

    def _send(self, call, *args):
        from androidtvremote2 import ConnectionClosed

        if not self.remote:
            self.again.set()
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"]))
        try:
            getattr(self.remote, call)(*args)
        except ConnectionClosed as e:
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"])) from e

    async def press(self, key):
        self._send("send_key_command", KEYS[key])

    async def open_app(self, app):
        self._send("send_launch_app_command", app)

    async def type(self, text):
        self._send("send_text", text)


async def pair(hub, flow, device):
    from androidtvremote2 import CannotConnect, ConnectionClosed, InvalidAuth

    remote = client(hub, device["address"])
    title = hub.t("remotes.pair_title", name=device["name"])
    error = None
    try:
        await remote.async_generate_cert_if_missing()
        name, mac = await remote.async_get_name_and_mac()
        device.update(name=device["name"] or name, mac=mac)
        while True:
            await remote.async_start_pairing()
            answer = await flow.ask(title, [hub.code_field()], hub.t("remotes.pair_code_on_screen"), hub.t("remotes.pair"), error=error)
            try:
                await remote.async_finish_pairing(str(answer.get("code") or "").strip().upper())
                return
            # The code window was closed on the TV, or the code was wrong: either way it shows a new one.
            except (InvalidAuth, ValueError, ConnectionClosed):
                error = hub.t("remotes.wrong_code")
    except (CannotConnect, ConnectionClosed) as e:
        raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"])) from e
    finally:
        remote.disconnect()
