"""Measure what the keyboard and mouse trigger listener costs on Windows.

A child process injects mouse moves of one pixel right then left, at the rate of a fast mouse,
then one F24 key press. The CPU time is the listener thread's own, in processor cycles, setup left out.
"""
import argparse
import ctypes
import subprocess
import sys
import time
import winreg
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashhub.platform.windows.input import Watch

kernel32 = ctypes.WinDLL("kernel32")
kernel32.OpenThread.restype = wintypes.HANDLE
kernel32.QueryThreadCycleTime.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_uint64)]
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
    MHZ = winreg.QueryValueEx(key, "~MHz")[0]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("mi", _MOUSEINPUT)]


def inject(rate, seconds):
    user32 = ctypes.windll.user32
    moves = [_INPUT(0, _MOUSEINPUT(step, 0, 0, 0x0001, 0, 0)) for step in (1, -1)]
    time.sleep(1)
    start, sent = time.perf_counter(), 0
    while (now := time.perf_counter()) < start + seconds:
        if now >= start + sent / rate:
            sent += user32.SendInput(1, ctypes.byref(moves[sent % 2]), ctypes.sizeof(_INPUT))
    for flags in (0, 2):
        user32.keybd_event(0x87, 0, flags, 0)
    print(sent)


class Counted(Watch):
    seen = 0

    def _event(self, buf, at=0):
        self.seen += 1
        super()._event(buf, at)


def cpu_seconds(thread):
    cycles = ctypes.c_uint64()
    kernel32.QueryThreadCycleTime(thread, ctypes.byref(cycles))
    return cycles.value / MHZ / 1e6


def measure(rate, seconds):
    presses = []
    watch = Counted(lambda mods, main, down=True: down and presses.append(main), lambda: sys.exit("Raw Input refused"), True, injected=True)
    watch.ready.wait(2)
    thread = kernel32.OpenThread(0x0800, False, watch.tid)
    child = subprocess.Popen([sys.executable, __file__, "--inject", str(rate), str(seconds)], stdout=subprocess.PIPE, text=True) if rate else None
    time.sleep(0.9)
    before, seen = cpu_seconds(thread), watch.seen
    time.sleep(seconds + 0.2)
    cpu, seen = cpu_seconds(thread) - before, watch.seen - seen
    sent = int(child.communicate()[0]) if child else 0
    time.sleep(0.2)
    watch.stop()
    print(f"{rate:>5} Hz: {sent} moves sent, {cpu * 1000:.1f} ms of CPU in {seconds} s = {cpu / seconds * 100:.2f}% of one core, "
          f"{seen} events looked at one by one, {len(presses)} presses seen")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--inject", nargs=2, type=int)
    args = parser.parse_args()
    if args.inject:
        inject(*args.inject)
    else:
        for rate in (0, 1000, 8000):
            measure(rate, 4)
