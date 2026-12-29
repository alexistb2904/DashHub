import asyncio
import contextlib
import functools
import io
import math
import random
import re
import secrets
import struct
import tempfile
import wave
from pathlib import Path

from ..core import i18n
from ..api import Plugin, action, button, field

RATE = 32000
NOTES = "C C# D D# E F F# G G# A A# B".split()

# Instruments as partials: (frequency ratio, loudness, fade time in s). Inharmonic ratios give bells and bars their colour.
VOICES = {
    "celesta": [(1, 1, 0.7), (2, 0.25, 0.5), (3, 0.08, 0.3), (4.01, 0.05, 0.2)],
    "bell": [(1, 1, 1.2), (2.0, 0.45, 0.8), (2.76, 0.3, 0.7), (5.4, 0.12, 0.35), (8.9, 0.05, 0.2)],
    "marimba": [(1, 1, 0.45), (3.93, 0.22, 0.12), (9.2, 0.05, 0.04)],
    "kalimba": [(1, 1, 0.8), (5.94, 0.16, 0.08), (15.6, 0.04, 0.03)],
    "vibes": [(1, 1, 0.9), (4, 0.16, 0.45), (10, 0.03, 0.15)],
    "harp": [(1, 1, 0.7), (2, 0.45, 0.6), (3, 0.25, 0.4), (4, 0.12, 0.25), (5, 0.06, 0.15)],
    "soft": [(1, 1, 0.35), (2, 0.1, 0.25)],
    "wood": [(1, 1, 0.07), (2.5, 0.4, 0.03), (4.1, 0.2, 0.02)],
}
ATTACK = {"soft": 0.02, "vibes": 0.004}

# Each sound: (notes as (start s, voice, note or Hz, loudness), reverb amount).
SOUNDS = {
    "chime": ([(0, "celesta", "C6", 0.8), (0.07, "celesta", "E6", 0.7), (0.14, "celesta", "G6", 0.8)], 0.22),
    "ding": ([(0, "vibes", "E6", 1), (0, "celesta", "E7", 0.18)], 0.25),
    "pop": ([(0, "drop", 620, 1)], 0.12),
    "bubbles": ([(0, "drop", 700, 0.9), (0.09, "drop", 950, 0.8), (0.17, "drop", 1250, 0.7)], 0.15),
    "glass": ([(0, "celesta", "C7", 0.9), (0.035, "celesta", "E7", 0.5)], 0.3),
    "message": ([(0, "harp", "A5", 0.9), (0.09, "harp", "E6", 0.9)], 0.18),
    "kalimba": ([(0, "kalimba", "G5", 0.9), (0.1, "kalimba", "B5", 0.8), (0.2, "kalimba", "D6", 0.9)], 0.2),
    "marimba": ([(0, "marimba", "G5", 0.9), (0.11, "marimba", "E5", 0.8), (0.22, "marimba", "C6", 0.9)], 0.18),
    "soft": ([(0, "soft", "C6", 0.8), (0.16, "soft", "G5", 0.8)], 0.3),
    "tap": ([(0, "wood", 1250, 1)], 0.08),
    "knock": ([(0, "wood", 210, 1), (0.15, "wood", 205, 0.9)], 0.15),
    "doorbell": ([(0, "bell", "E5", 0.9), (0.45, "bell", "C5", 0.9)], 0.25),
    "question": ([(0, "celesta", "A5", 0.8), (0.14, "celesta", "E6", 0.9), (0.14, "soft", "E5", 0.25)], 0.25),
    "nudge": ([(0, "vibes", "A5", 0.9), (0.24, "vibes", "A5", 0.8)], 0.22),
    "success": ([(0, "marimba", "C5", 0.8), (0.07, "marimba", "E5", 0.8), (0.14, "marimba", "G5", 0.8),
                 (0.21, "marimba", "C6", 0.9), (0.21, "celesta", "C7", 0.25)], 0.2),
    "complete": ([(0, "vibes", "G5", 0.7), (0.1, "vibes", "C6", 0.7), (0.2, "vibes", "E6", 0.7), (0.3, "vibes", "G6", 0.8)], 0.28),
    "levelup": ([(i * 0.045, "harp", n, 0.75) for i, n in enumerate(["C5", "E5", "G5", "C6", "E6", "G6"])]
                + [(0.27, "celesta", "C7", 0.5)], 0.25),
    "error": ([(0, "marimba", "E4", 1), (0.16, "marimba", "C4", 1)], 0.15),
    "beep": ([(0, "soft", "A5", 0.8), (0.18, "soft", "A5", 0.8)], 0.15),
    "alert": ([(i * 0.15, "vibes", n, 0.85) for i, n in enumerate(["B5", "E6", "B5", "E6"])], 0.2),
    "timer": ([(i * 0.22, "celesta", "C7", 0.8) for i in range(3)], 0.2),
    "alarm": ([(r * 0.8 + i * 0.12, "vibes", n, 0.85) for r in range(3) for i, n in enumerate(["C6", "E6", "G6"])], 0.22),
    "whoosh": ([(0, "whoosh", 0, 0.7)], 0.1),
}
LABELS = {
    "chime": "core.sound_chime", "ding": "core.sound_ding", "pop": "core.sound_pop", "bubbles": "core.sound_bubbles",
    "glass": "core.sound_glass", "message": "core.sound_message", "kalimba": "core.sound_kalimba", "marimba": "core.sound_marimba",
    "soft": "core.sound_soft", "tap": "core.sound_tap", "knock": "core.sound_knock", "doorbell": "core.sound_doorbell",
    "question": "core.sound_question", "nudge": "core.sound_nudge", "success": "core.sound_success", "complete": "core.sound_complete",
    "levelup": "core.sound_levelup", "error": "core.sound_error", "beep": "core.sound_beep", "alert": "core.sound_alert",
    "timer": "core.sound_timer", "alarm": "core.sound_alarm", "whoosh": "core.sound_whoosh",
}


def hz(note):
    return note if isinstance(note, (int, float)) else 440 * 2 ** ((12 * (int(note[-1]) + 1) + NOTES.index(note[:-1]) - 69) / 12)


def _tone(voice, freq):
    parts = VOICES[voice]
    attack = ATTACK.get(voice, 0.0015)
    count = int(min(max(d for _, _, d in parts) * 3.5, 1.8) * RATE)
    out = []
    for i in range(count):
        t = i / RATE
        s = sum(a * math.exp(-t / d) * math.sin(2 * math.pi * freq * r * t) for r, a, d in parts if freq * r < RATE / 2.2)
        if voice == "vibes":
            s *= 1 - 0.18 * (0.5 + 0.5 * math.sin(2 * math.pi * 5.5 * t))
        out.append(s * (1 - math.exp(-t / attack)) * min(1, (count - i) / (count * 0.3)))
    return out


def _drop(freq):
    out, phase, count = [], 0.0, int(0.3 * RATE)
    for i in range(count):
        t = i / RATE
        phase += 2 * math.pi * freq * (1 + 0.9 * (1 - math.exp(-t / 0.025))) / RATE
        out.append(math.sin(phase) * math.exp(-t / 0.045) * (1 - math.exp(-t / 0.002)) * (1 - i / count))
    return out


def _whoosh(_):
    rand, low, out, count = random.Random(7), 0.0, [], int(0.5 * RATE)
    for i in range(count):
        x = i / count
        cutoff = 300 + 2700 * math.sin(math.pi * x) ** 2
        low += (rand.uniform(-1, 1) - low) * (1 - math.exp(-2 * math.pi * cutoff / RATE))
        out.append(low * math.sin(math.pi * x) ** 2 * 3)
    return out


def _reverb(dry, wet):
    tail = dry + [0.0] * int(0.6 * RATE)
    total = [0.0] * len(tail)
    for delay, feedback in ((1116, 0.8), (1188, 0.79), (1277, 0.78), (1356, 0.77)):
        buf, idx, low, size = [0.0] * int(delay * RATE / 44100), 0, 0.0, int(delay * RATE / 44100)
        for i, s in enumerate(tail):
            o = buf[idx]
            low = o * 0.6 + low * 0.4
            buf[idx] = s + low * feedback
            idx = (idx + 1) % size
            total[i] += o / 4
    for delay in (556, 441):
        size = int(delay * RATE / 44100)
        buf, idx = [0.0] * size, 0
        for i, s in enumerate(total):
            o = buf[idx]
            buf[idx] = s + o * 0.5
            total[i] = o - s * 0.5
            idx = (idx + 1) % size
    return [d + wet * r for d, r in zip(tail, total)]


@functools.cache
def wav(name):
    notes, wet = SOUNDS[name]
    rendered = [(int(start * RATE), gain, {"drop": _drop, "whoosh": _whoosh}.get(voice, functools.partial(_tone, voice))(hz(note)))
                for start, voice, note, gain in notes]
    mix = [0.0] * max(first + len(samples) for first, _, samples in rendered)
    for first, gain, samples in rendered:
        for i, s in enumerate(samples):
            mix[first + i] += s * gain
    mix = _reverb(mix, wet)
    peak = max(abs(s) for s in mix) or 1
    end = max((i for i, s in enumerate(mix) if abs(s) > peak / 200), default=0) + 1
    fade = min(end, int(0.15 * RATE))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(s / peak * 23000 * min(1, (end - i) / fade))) for i, s in enumerate(mix[:end])))
    return out.getvalue()


class Sound(Plugin):
    id = "sound"
    name = "core.sound"
    icon = "speaker"
    description = "core.play_sounds_on_the_hub_screens"
    presets = [button("core.sound_on_the_screens", "bell", "sound.play", speaker="screens", sound="chime")]

    @action("play", "core.play_a_sound", icon="bell", fields=[
        field("speaker", "core.where", kind="remote", url="/api/admin/speakers", default="screens"),
        field("sound", "core.sound", kind="select", default="chime", choices=[*LABELS.items(), ["url", "core.sound_from_an_address"]]),
        field("url", "core.address", help="core.sound_address_help"),
    ])
    async def play(self, speaker="screens", sound="chime", url=""):
        url = str(url or "").strip()
        if sound == "url":
            if not re.fullmatch(r"https?://\S+", url):
                raise ValueError(i18n.t("core.write_the_address_of_a_sound"))
        elif sound in SOUNDS:
            url = f"{self.host.settings['hub_url']}sounds/{sound}.wav"
        else:
            raise ValueError(i18n.t("core.pick_a_sound"))
        # Relative: each screen fetches it from the address it loaded its page from, whatever its network.
        await self._send(speaker, url, {"url": url if sound == "url" else f"/sounds/{sound}.wav"})

    async def _send(self, speaker, url, event):
        owner, _, target = str(speaker or "screens").partition(":")
        if owner in ("screens", "screen"):
            self.host.publish("sound", event, ips=[target] if target else None)
            return
        plugin = self.host.plugins.get(owner)
        if not plugin or not target or not self.host.enabled(plugin):
            raise ValueError(i18n.t("core.this_speaker_is_not_available"))
        await plugin.play_sound(target, url)

    async def start(self):
        self.pages = {}

    async def stop(self):
        for wid in list(self.pages):
            self.stop_page(wid)

    async def play_page(self, wid, speaker, pcm, rate, loop, volume):
        """Plays the sound a Custom HTML page made, as 16-bit mono samples: its owner chose where, the page never does."""
        self.stop_page(wid)
        name, held = f"page-{secrets.token_hex(8)}", io.BytesIO()
        with wave.open(held, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        entry = self.pages[wid] = {"name": name, "wav": held.getvalue(), "stop": None}
        if speaker != "pc":
            path = f"sounds/{name}.wav"
            return await self._send(speaker, f"{self.host.settings['hub_url']}{path}",
                                    {"url": f"/{path}", "channel": wid, "loop": loop, "volume": volume})
        from ..media.player import play

        file = Path(tempfile.gettempdir()) / f"dashhub-{name}.wav"
        file.write_bytes(entry["wav"])
        try:
            entry["stop"], done = await play(file, "", volume, loop)
        except BaseException:
            file.unlink(missing_ok=True)
            raise
        if self.pages.get(wid) is not entry:
            entry["stop"]()
        self.ending = asyncio.ensure_future(self._ended(wid, entry, done, file))

    async def _ended(self, wid, entry, done, file):
        await done
        if self.pages.get(wid) is entry:
            self.stop_page(wid)
        with contextlib.suppress(OSError):
            file.unlink(missing_ok=True)

    def stop_page(self, wid):
        entry = self.pages.pop(wid, None)
        if entry and entry["stop"]:
            entry["stop"]()
        else:
            self.host.publish("sound", {"channel": wid, "stop": True})

    def page_wav(self, name):
        return next((e["wav"] for e in self.pages.values() if e["name"] == name), None)
