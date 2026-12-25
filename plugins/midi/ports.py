"""The MIDI ports of this machine. The library is optional: without it the extension says so and DashHub runs as usual."""
import asyncio
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

VIRTUAL = "DashHub"
SEQUENCER = "/dev/snd/seq"
# A Mac only tells the thread that made the first port what was plugged in since, so every call comes from the same one.
THREAD = ThreadPoolExecutor(1, "midi")


def call(work, *args):
    return asyncio.get_running_loop().run_in_executor(THREAD, work, *args)


def library():
    try:
        import rtmidi
    except ImportError:
        return None
    return rtmidi


def bare(name):
    """A port's name without what changes from one plug to the next: its rank on Windows, its client number on Linux."""
    name = str(name)
    if sys.platform == "win32":
        head, _, tail = name.rpartition(" ")
        return head if tail.isdigit() and head else name
    head, _, tail = name.rpartition(" ")
    if ":" in tail and tail.replace(":", "").isdigit():
        name = head
    client, _, port = name.partition(":")
    return client if port.startswith(client) and port[len(client):].strip().upper() in ("", "MIDI 1") else name


class Ports:
    """Every call can wait on a driver, so they all go through call()."""

    def __init__(self, take):
        self.take, self.lock = take, threading.Lock()
        self.midi, self.probe_in, self.probe_out = library(), None, None
        self.open_in, self.open_out = {}, {}

    def _names(self):
        if sys.platform.startswith("linux") and not os.path.exists(SEQUENCER):
            # ALSA writes a line in the log at each try, and this runs every few seconds.
            raise OSError(f"{SEQUENCER} is missing")
        # A new object each time leaks on some systems: these two only read the list.
        if self.probe_in is None:
            self.probe_in, self.probe_out = self.midi.MidiIn(name="DashHub list"), self.midi.MidiOut(name="DashHub list")
        return self.probe_in.get_ports(), self.probe_out.get_ports()

    def sync(self, wanted):
        """Open what is wanted and there, close what left. Returns (every name found, inputs open, outputs open, what refused to open)."""
        with self.lock:
            ins, outs = self._names()
            failed = {}
            for side, names, opened in (("in", ins, self.open_in), ("out", outs, self.open_out)):
                there = {}
                for i, name in enumerate(names):
                    if "DashHub list" not in name and bare(name) != VIRTUAL:
                        there.setdefault(bare(name), i)
                for name in [n for n in opened if n not in wanted or n not in there and n != VIRTUAL]:
                    self._close(opened.pop(name))
                for name in wanted:
                    if name in opened or name not in there and name != VIRTUAL or name == VIRTUAL and sys.platform == "win32":
                        continue
                    port = None
                    try:
                        port = self.midi.MidiIn(name=VIRTUAL) if side == "in" else self.midi.MidiOut(name=VIRTUAL)
                        port.open_virtual_port(VIRTUAL) if name == VIRTUAL else port.open_port(there[name], VIRTUAL)
                        if side == "in":
                            # SysEx, clock and active sensing say nothing DashHub shows.
                            port.ignore_types(sysex=True, timing=True, active_sense=True)
                            port.set_callback(lambda event, name=name: self.take(name, event[0]))
                        opened[name] = port
                    except Exception as e:
                        failed[name] = str(e)
                        if port:
                            self._close(port)
            found = [n for n in dict.fromkeys(bare(x) for x in [*ins, *outs]) if n != VIRTUAL and "DashHub list" not in n]
            return found, set(self.open_in), set(self.open_out), failed

    @staticmethod
    def _close(port):
        try:
            port.close_port()
            port.delete()
        except Exception:
            pass

    def send(self, name, message):
        with self.lock:
            port = self.open_out.get(name)
            if not port:
                return False
            port.send_message(message)
            return True

    def close(self):
        with self.lock:
            for port in [*self.open_in.values(), *self.open_out.values(), self.probe_in, self.probe_out]:
                if port:
                    self._close(port)
            self.open_in, self.open_out, self.probe_in, self.probe_out = {}, {}, None, None
