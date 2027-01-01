import asyncio
import gzip
import unicodedata
from array import array
from pathlib import Path

HERE = Path(__file__).resolve().parent / "ear"
RATE = 16_000
HEARD = 15_600  # samples the model hears at once
KINDS = ("speech", "shout", "shout", "shout", "shout", "shout", "laugh", "laugh", "laugh", "laugh", "laugh")


class Model:
    """YAMNet, from engines/ear."""

    def __init__(self):
        import wasmtime

        engine = wasmtime.Engine()
        self.store = wasmtime.Store(engine)
        self.exports = wasmtime.Instance(self.store, wasmtime.Module.from_file(engine, str(HERE / "ear.wasm")), []).exports(self.store)
        self._put(gzip.decompress((HERE / "yamnet.bin.gz").read_bytes()))
        if self.exports["load"](self.store) != len(KINDS):
            raise ValueError("not the expected model")

    def _put(self, data):
        self.exports["memory"].write(self.store, data, self.exports["room"](self.store, len(data)))

    def hear(self, pcm):
        """The strongest score of each kind in 0.975 s of 16 bit sound at 16 kHz."""
        self._put(pcm)
        at = self.exports["hear"](self.store)
        found = memoryview(self.exports["memory"].read(self.store, at, at + 4 * len(KINDS))).cast("f")
        out = dict.fromkeys(KINDS, 0.0)
        for kind, score in zip(KINDS, found):
            out[kind] = max(out[kind], score)
        return out


HOP = HEARD // 2
QUIET = 200  # a peak below it, out of 32767, is the noise of the room
LATE = 5 * RATE  # past this much sound waiting, a busy PC skips what is old
SPEECH = 0.5
LONGEST = 12  # hops, about 6 s: a longer sentence is read in two parts
LIMITS = {"low": {"laugh": 0.5, "shout": 0.5}, "medium": {"laugh": 0.2, "shout": 0.3}, "high": {"laugh": 0.1, "shout": 0.2}}


def plain(text):
    letters = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in letters.replace("'", "").replace("’", "")).split())


def said(text, phrases):
    """The first of the phrases that is in the text, whatever its capitals, accents and punctuation."""
    text = plain(text)
    # Chinese, Japanese and Korean do not put a space between all their words.
    return next((p for p in phrases if (words := plain(p)) and (f" {words} " in f" {text} " or max(words) > "\u10ff" and words in text)), None)


class Ear:
    """Listens to 16 bit mono sound at 16 kHz, and calls `reacted(kind, score)` and `spoke(floats)` with what it hears."""

    def __init__(self, reacted, spoke=None):
        self.reacted, self.spoke = reacted, spoke
        self.sound, self.sentence = bytearray(), bytearray()
        self.laughed = 0.0
        self.model = self.task = None
        self.broken = False

    def feed(self, pcm):
        if self.broken:
            return
        self.sound += pcm
        if len(self.sound) >= HEARD * 2 and (self.task is None or self.task.done()):
            self.task = asyncio.create_task(self._work())

    def close(self):
        if self.task:
            self.task.cancel()

    async def _work(self):
        try:
            while len(self.sound) >= HEARD * 2:
                if len(self.sound) > LATE * 2:
                    del self.sound[:len(self.sound) - HEARD * 2]
                window = bytes(self.sound[:HEARD * 2])
                del self.sound[:HOP * 2]
                await self._hear(window)
        except Exception as e:
            print(f"clips: ear: {e!r}", flush=True)

    def _scores(self, window):
        if max(map(abs, memoryview(window).cast("h"))) < QUIET:
            return dict.fromkeys(KINDS, 0.0)
        self.model = self.model or Model()
        return self.model.hear(window)

    async def _hear(self, window):
        try:
            scores = await asyncio.to_thread(self._scores, window)
        except Exception:
            self.broken = True
            raise
        # A cough can pass for a laugh once, not twice in a row.
        laugh, self.laughed = min(self.laughed, scores["laugh"]), scores["laugh"]
        await self.reacted("laugh", laugh)
        await self.reacted("shout", scores["shout"])
        if self.spoke is None:
            return
        talking = max(scores["speech"], scores["shout"]) >= SPEECH
        if talking:
            self.sentence += window[-HOP * 2:] if self.sentence else window
        if self.sentence and (not talking or len(self.sentence) >= LONGEST * HOP * 2):
            sentence = bytes(self.sentence if talking else self.sentence + window[-HOP * 2:])
            # What is cut in the middle is heard again with what follows.
            self.sentence = bytearray(sentence[-HOP * 4:] if talking else b"")
            await self.spoke(array("f", [s / 32768 for s in memoryview(sentence).cast("h")]).tobytes())
