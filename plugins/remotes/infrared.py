"""Remotes without a network: infrared or radio codes sent by a Broadlink box, infrared ones also by a phone that has an emitter."""
import asyncio
import base64
import binascii
import re

from .base import COLORS, DIGITS, KEYS, Adapter

LEARN = 30
MAX_PULSES = 1024
IR_PACKET = 0x26


def lsb(value, bits=8):
    return [(value >> i) & 1 for i in range(bits)]


def pulse_distance(bits, lead, mark, zero, one, gap=40000):
    out = [*lead]
    for bit in bits:
        out += [mark, one if bit else zero]
    return [*out, mark, gap]


def nec(address, command, samsung=False):
    """NEC sends the opposite of each byte after it. An address above 255 fills both bytes, and Samsung repeats its address."""
    low, high = address & 0xFF, address >> 8
    second = low if samsung else high if address > 0xFF else low ^ 0xFF
    bits = [b for byte in (low, second, command & 0xFF, command >> 8 if command > 0xFF else command ^ 0xFF) for b in lsb(byte)]
    return {"freq": 38000, "pulses": pulse_distance(bits, (4500, 4500) if samsung else (9000, 4500), 560, 560, 1690)}


def sirc(address, command, size=12):
    bits = lsb(command, 7) + lsb(address, 13 if size == 20 else size - 7)
    frame = [2400, 600]
    for bit in bits:
        frame += [1200 if bit else 600, 600]
    # Sony wants the frame at least three times, 45 ms apart.
    frame[-1] = max(45000 - sum(frame[:-1]), 10000)
    return {"freq": 40000, "pulses": frame * 3}


SAMSUNG = {"power": 0x02, "power_on": 0x99, "power_off": 0x98, "volume_up": 0x07, "volume_down": 0x0B, "mute": 0x0F, "channel_up": 0x12, "channel_down": 0x10,
           "input": 0x01, "up": 0x60, "down": 0x61, "left": 0x65, "right": 0x62, "ok": 0x68, "back": 0x58, "home": 0x79, "menu": 0x1A, "exit": 0x2D,
           "guide": 0x4F, "info": 0x1F, **dict(zip(DIGITS, (0x11, 0x04, 0x05, 0x06, 0x08, 0x09, 0x0A, 0x0C, 0x0D, 0x0E))),
           **dict(zip(COLORS, (0x6C, 0x14, 0x15, 0x16))), "play": 0x47, "pause": 0x4A, "stop": 0x46, "rewind": 0x45, "forward": 0x48}
LG = {"power": 0x08, "power_on": 0xC4, "power_off": 0xC5, "volume_up": 0x02, "volume_down": 0x03, "mute": 0x09, "channel_up": 0x00, "channel_down": 0x01,
      "input": 0x0B, "up": 0x40, "down": 0x41, "left": 0x07, "right": 0x06, "ok": 0x44, "back": 0x28, "home": 0x7C, "settings": 0x43, "exit": 0x5B,
      "info": 0xAA, **{d: 0x10 + int(d) for d in DIGITS}, **dict(zip(COLORS, (0x72, 0x71, 0x63, 0x61))),
      "play": 0xB0, "pause": 0xBA, "stop": 0xB1, "rewind": 0x8F, "forward": 0x8E}
SONY = {"power": 21, "power_on": 46, "power_off": 47, "volume_up": 18, "volume_down": 19, "mute": 20, "channel_up": 16, "channel_down": 17, "input": 37,
        "up": 116, "down": 117, "left": 52, "right": 51, "ok": 101, "home": 96, "info": 58, **{d: (int(d) - 1) % 10 for d in DIGITS}}
SONY_MORE = {"back": 0x23, **dict(zip(COLORS, (0x25, 0x26, 0x27, 0x24))), "play": 0x1A, "pause": 0x19, "stop": 0x18, "rewind": 0x1B, "forward": 0x1C}
TOSHIBA = {"power": 0x12, "volume_up": 0x1A, "volume_down": 0x1E, "mute": 0x10, "channel_up": 0x1B, "channel_down": 0x1F, "input": 0x0F,
           **{d: int(d) for d in DIGITS}}
BRANDS = {
    "samsung": ("Samsung", lambda: {k: nec(0x07, v, samsung=True) for k, v in SAMSUNG.items()}),
    "lg": ("LG", lambda: {k: nec(0x04, v) for k, v in LG.items()}),
    "sony": ("Sony", lambda: {**{k: sirc(1, v) for k, v in SONY.items()}, **{k: sirc(0x97, v, 15) for k, v in SONY_MORE.items()}}),
    "toshiba": ("Toshiba", lambda: {k: nec(0x40, v) for k, v in TOSHIBA.items()}),
}


def to_packet(code):
    """What the Broadlink box takes."""
    from broadlink.remote import pulses_to_data

    return base64.b64decode(code["b64"]) if "b64" in code else bytes(pulses_to_data(code["pulses"]))


def to_pulses(code):
    """What a phone's emitter takes. None for a radio code, which only a Broadlink box with a radio can send."""
    if "pulses" in code:
        return code["freq"], code["pulses"]
    from broadlink.remote import data_to_pulses

    raw = base64.b64decode(code["b64"])
    return (38000, [p for p in data_to_pulses(raw) if p][:MAX_PULSES]) if len(raw) > 5 and raw[0] == IR_PACKET else None


def pronto(text):
    words = [int(w, 16) for w in text.split()]
    if len(words) < 6 or words[0] != 0 or not words[1]:
        raise ValueError
    unit = words[1] * 0.241246
    once, again = words[2] * 2, words[3] * 2
    burst = words[4:4 + once] or words[4 + once:4 + once + again]
    if len(burst) < 2 or len(words) < 4 + once + again:
        raise ValueError
    return {"freq": round(1_000_000 / unit), "pulses": [max(round(w * unit), 1) for w in burst][:MAX_PULSES]}


def _flipper_hex(text):
    return int.from_bytes(bytes(int(b, 16) for b in text.split()), "little")


def flipper(text):
    """The remotes of a Flipper .ir file: {name: code}. A protocol DashHub cannot write is left out."""
    out = {}
    for part in re.split(r"^#.*$", text, flags=re.M):
        for block in re.split(r"(?m)^(?=name:)", part):
            said = dict(line.split(":", 1) for line in block.splitlines() if ":" in line)
            said = {k.strip(): v.strip() for k, v in said.items()}
            name = said.get("name")
            if not name:
                continue
            try:
                if said.get("type") == "raw":
                    pulses = [int(x) for x in said["data"].split()][:MAX_PULSES]
                    if all(0 < p < 2_000_000 for p in pulses) and pulses:
                        out[name] = {"freq": min(max(int(float(said.get("frequency", 38000))), 20000), 60000), "pulses": pulses}
                    continue
                address, command, protocol = _flipper_hex(said["address"]), _flipper_hex(said["command"]), said.get("protocol")
            except (KeyError, ValueError):
                continue
            if protocol == "NEC":
                out[name] = nec(address & 0xFF, command & 0xFF)
            elif protocol == "NECext":
                out[name] = nec(address & 0xFFFF if address > 0xFF else address, command & 0xFFFF)
            elif protocol == "Samsung32":
                out[name] = nec(address & 0xFF, command & 0xFF, samsung=True)
            elif protocol in ("SIRC", "SIRC15", "SIRC20"):
                out[name] = sirc(address, command & 0x7F, int(protocol[4:] or 12))
    return out


# How a Flipper file usually names the buttons DashHub knows.
ALIASES = {"power": "power", "power_on": "power_on", "on": "power_on", "power_off": "power_off", "off": "power_off", "vol_up": "volume_up", "vol+": "volume_up",
           "volume_up": "volume_up", "vol_dn": "volume_down", "vol_down": "volume_down", "vol-": "volume_down", "volume_down": "volume_down", "mute": "mute",
           "ch_next": "channel_up", "ch_up": "channel_up", "ch+": "channel_up", "ch_prev": "channel_down", "ch_down": "channel_down", "ch_dn": "channel_down",
           "ch-": "channel_down", "ok": "ok", "enter": "ok", "select": "ok", "return": "back", "source": "input", "input": "input", "play_pause": "play_pause"}


def read_codes(text):
    """What someone pasted: a Flipper file (several buttons), a Pronto code or a Broadlink one (one button, under None)."""
    text = text.strip()
    if re.search(r"(?m)^name:", text):
        found = {}
        for name, code in flipper(text).items():
            key = re.sub(r"\s+", "_", name.strip().lower())
            found[ALIASES.get(key, key if key in KEYS else name.strip()[:40])] = code
        if found:
            return found
    elif re.fullmatch(r"(?:[0-9A-Fa-f]{4}\s+){5,}[0-9A-Fa-f]{4}", text):
        return {None: pronto(text)}
    else:
        try:
            raw = base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError):
            raw = b""
        if 6 < len(raw) < 4096 and raw[0] in (IR_PACKET, 0xB2, 0xD7):
            return {None: {"b64": text}}
    raise ValueError


class Box:
    """A Broadlink box, spoken to off the event loop: its library waits on the network."""

    def __init__(self, emitter):
        self.emitter, self.device = emitter, None
        self.lock = asyncio.Lock()

    def _open(self):
        import broadlink

        if self.device is None:
            e = self.emitter
            device = broadlink.gendevice(int(e["type"]), (e["address"], 80), bytes.fromhex(e["mac"]))
            device.auth()
            self.device = device
        return self.device

    async def call(self, name, *args):
        def work():
            return getattr(self._open(), name)(*args)

        async with self.lock:
            try:
                return await asyncio.to_thread(work)
            except Exception:
                self.device = None
                raise


class Infrared(Adapter):
    kind = "ir"
    icon = "remote"

    @property
    def keys(self):
        return tuple(self.device.get("codes") or ())

    @property
    def emitter(self):
        return self.device["emitter"]

    async def run(self):
        while True:
            await self.look()
            await asyncio.sleep(30)

    async def look(self):
        """The device itself never answers: "online" only says that the box or the phone that sends the codes is there."""
        there = await self.hub.emitter_there(self.emitter)
        if there:
            self.online()
        else:
            self.offline("emitter")

    async def press(self, key):
        code = (self.device.get("codes") or {}).get(key)
        if not code:
            raise RuntimeError(self.hub.t("remotes.not_learned"))
        await send(self.hub, self.emitter, code)


async def send(hub, emitter, code):
    if emitter["kind"] == "phone":
        found = to_pulses(code)
        if not found:
            raise RuntimeError(hub.t("remotes.radio_needs_broadlink"))
        await hub.phone_ir(emitter["id"], *found)
        return
    try:
        await hub.box(emitter).call("send_data", to_packet(code))
    except Exception as e:
        raise ConnectionError(hub.t("remotes.emitter_silent")) from e


async def learn(hub, emitter, flow, title, radio=False):
    """Read one button of a real remote with a Broadlink box."""
    from broadlink.exceptions import ReadError, StorageError

    box = hub.box(emitter)
    try:
        if radio:
            await box.call("sweep_frequency")
            flow.tell(title, hub.t("remotes.learn_radio_hold"))
            async with asyncio.timeout(LEARN):
                while True:
                    await asyncio.sleep(1)
                    locked, frequency = await box.call("check_frequency")
                    if locked:
                        break
            flow.tell(title, hub.t("remotes.learn_radio_press"))
            await asyncio.sleep(1)
            await box.call("find_rf_packet", frequency)
        else:
            await box.call("enter_learning")
            flow.tell(title, hub.t("remotes.learn_press"))
        async with asyncio.timeout(LEARN):
            while True:
                await asyncio.sleep(0.6)
                try:
                    data = await box.call("check_data")
                except (ReadError, StorageError):
                    continue
                return {"b64": base64.b64encode(data).decode()}
    except TimeoutError:
        if radio:
            await box.call("cancel_sweep_frequency")
        raise RuntimeError(hub.t("remotes.nothing_learned")) from None
    except (RuntimeError, asyncio.CancelledError):
        raise
    except Exception as e:
        raise ConnectionError(hub.t("remotes.emitter_silent")) from e
