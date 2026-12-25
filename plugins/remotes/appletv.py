import asyncio

from .base import Adapter, Unpaired

KEYS = {
    "up": ("Up", "up"), "down": ("Down", "down"), "left": ("Left", "left"), "right": ("Right", "right"), "ok": ("Select", "select"),
    "back": ("Menu", "menu"), "home": ("Home", "home"), "menu": ("ControlCenter", "control_center"), "guide": ("Guide", "guide"),
    "play_pause": ("PlayPause", "play_pause"), "play": ("Play", "play"), "pause": ("Pause", "pause"), "stop": ("Stop", "stop"),
    "next": ("Next", "next"), "previous": ("Previous", "previous"), "forward": ("SkipForward", "skip_forward"), "rewind": ("SkipBackward", "skip_backward"),
    "volume_up": ("VolumeUp", "volume_up"), "volume_down": ("VolumeDown", "volume_down"), "channel_up": ("ChannelUp", "channel_up"),
    "channel_down": ("ChannelDown", "channel_down"),
}
FIND = 5
LINK = 15


async def find(device):
    import pyatv

    loop = asyncio.get_running_loop()
    found = await pyatv.scan(loop, timeout=FIND, hosts=[device["address"]])
    return found[0] if found else None


class AppleTV(Adapter):
    kind = "appletv"

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.atv, self.lost = None, None
        self.offers = set()

    @property
    def keys(self):
        return (*(("power_on", "power_off") if {"TurnOn", "TurnOff"} <= self.offers else ()), *(k for k, (feature, _) in KEYS.items() if feature in self.offers))

    @property
    def can(self):
        return tuple(word for word, feature in (("on", "TurnOn"), ("off", "TurnOff"), ("volume", "SetVolume"), ("text", "TextSet")) if feature in self.offers) \
            + (("apps",) if self.apps else ())

    async def session(self):
        import pyatv
        from pyatv import exceptions
        from pyatv.const import Protocol

        config = await find(self.device)
        if not config:
            raise ConnectionError
        for name, credentials in (self.device.get("credentials") or {}).items():
            config.set_credentials(Protocol[name], credentials)
        try:
            async with asyncio.timeout(LINK):
                atv = await pyatv.connect(config, asyncio.get_running_loop(), session=self.hub.http)
        except (exceptions.AuthenticationError, exceptions.NoCredentialsError, exceptions.InvalidCredentialsError) as e:
            raise Unpaired from e
        except (exceptions.ConnectionFailedError, exceptions.NoServiceError, exceptions.ProtocolError) as e:
            raise ConnectionError(str(e)) from e
        self.atv, self.lost = atv, asyncio.Event()
        try:
            atv.listener = atv.power.listener = atv.audio.listener = atv.push_updater.listener = self
            self._features()
            self.online()
            self._read()
            if self._has("PushUpdates"):
                atv.push_updater.start()
            if self._has("AppList"):
                try:
                    self.apps = sorted(({"id": a.identifier, "name": a.name or a.identifier} for a in await atv.apps.app_list()), key=lambda a: a["name"].lower())
                    self.hub.changed()
                except Exception as e:
                    print(f"remotes: the Apple TV did not list its apps: {e!r}", flush=True)
            await self.lost.wait()
        finally:
            self.atv = None
            self.offers = set()
            await asyncio.gather(*atv.close(), return_exceptions=True)

    def _features(self):
        from pyatv.const import FeatureState

        # A button such as Pause is "unavailable" while nothing plays, yet the device has it.
        self.offers = {f.name for f, info in self.atv.features.all_features().items() if info.state != FeatureState.Unsupported}

    def _has(self, name):
        from pyatv.const import FeatureName, FeatureState

        return self.atv.features.in_state(FeatureState.Available, FeatureName[name])

    def _read(self):
        from pyatv.const import PowerState

        self.update(power={PowerState.On: True, PowerState.Off: False}.get(self.atv.power.power_state) if self._has("PowerState") else None,
                    volume=round(self.atv.audio.volume / 100, 3) if self._has("Volume") else None,
                    app=self.atv.metadata.app.identifier if self._has("App") and self.atv.metadata.app else None)

    def connection_lost(self, exception):
        self.lost.set()

    def connection_closed(self):
        self.lost.set()

    def powerstate_update(self, old_state, new_state):
        self._read()

    def volume_update(self, old_level, new_level):
        self.update(volume=round(new_level / 100, 3))

    def volume_device_update(self, output_device, old_level, new_level):
        pass

    def outputdevices_update(self, old_devices, new_devices):
        self._features()
        self.hub.changed()

    def playstatus_update(self, updater, playstatus):
        from pyatv.const import DeviceState

        self._read()
        self.update(playing={DeviceState.Playing: True, DeviceState.Paused: False, DeviceState.Stopped: False}.get(playstatus.device_state),
                    title=" - ".join(x for x in (playstatus.artist, playstatus.title) if x) or None)

    def playstatus_error(self, updater, exception):
        updater.start(initial_delay=10)

    async def _call(self, part, name, *args):
        from pyatv import exceptions

        if not self.atv:
            self.again.set()
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"]))
        try:
            async with asyncio.timeout(LINK):
                return await getattr(getattr(self.atv, part), name)(*args)
        except exceptions.NotSupportedError:
            raise RuntimeError(self.hub.t("remotes.not_now")) from None
        except (exceptions.CommandError, exceptions.ProtocolError, exceptions.BlockedStateError) as e:
            raise RuntimeError(self.hub.t("remotes.not_now")) from e

    async def press(self, key):
        if key in ("power_on", "power_off"):
            return await self._call("power", "turn_on" if key == "power_on" else "turn_off")
        name = KEYS[key][1]
        await self._call("audio" if name.startswith("volume") else "remote_control", name)

    async def set_volume(self, value):
        await self._call("audio", "set_volume", value * 100)

    async def open_app(self, app):
        await self._call("apps", "launch_app", app)

    async def type(self, text):
        await self._call("keyboard", "text_set", text)


async def pair(hub, flow, device):
    import pyatv
    from pyatv import exceptions
    from pyatv.const import PairingRequirement, Protocol

    title = hub.t("remotes.pair_title", name=device["name"])
    flow.tell(title, hub.t("remotes.connecting"))
    config = await find(device)
    if not config:
        raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"]))
    device["credentials"] = kept = {}
    # Two links, each with its own code: one for the buttons, the power and the apps, the other for what is playing.
    wanted = [p for p in (Protocol.Companion, Protocol.AirPlay) if (service := config.get_service(p))
              and not service.requires_password and service.pairing in (PairingRequirement.Mandatory, PairingRequirement.Optional)]
    if not wanted and any(s.pairing == PairingRequirement.Disabled for s in config.services):
        raise RuntimeError(hub.t("remotes.appletv_closed"))
    for turn, protocol in enumerate(wanted, 1):
        error = None
        while True:
            handler = await pyatv.pair(config, protocol, asyncio.get_running_loop(), name="DashHub")
            try:
                await handler.begin()
                if not handler.device_provides_pin:
                    break
                text = hub.t("remotes.pair_code_on_screen") + (" " + hub.t("remotes.code_n_of_n", n=turn, total=len(wanted)) if len(wanted) > 1 else "")
                answer = await flow.ask(title, [hub.code_field()], text, hub.t("remotes.pair"), error=error)
                code = str(answer.get("code") or "").strip()
                if not code.isdigit():
                    error = hub.t("remotes.wrong_code")
                    continue
                handler.pin(int(code))
                await handler.finish()
                if handler.has_paired:
                    kept[protocol.name] = handler.service.credentials
                    break
                error = hub.t("remotes.wrong_code")
            except exceptions.BackOffError:
                if kept:
                    return
                raise RuntimeError(hub.t("remotes.wait_and_retry")) from None
            except (exceptions.PairingError, exceptions.AuthenticationError):
                error = hub.t("remotes.wrong_code")
            except (exceptions.ConnectionFailedError, exceptions.ProtocolError, exceptions.OperationTimeoutError) as e:
                # The buttons already work: what is playing can do without its own link.
                if kept:
                    return
                raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"])) from e
            finally:
                await handler.close()
