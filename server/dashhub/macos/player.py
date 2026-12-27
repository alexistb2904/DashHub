"""Sound playback with AVFoundation, loaded from the system at run time so no extra package ships.

AVAudioPlayer runs on its own threads. AVPlayer, which streams, only moves forward while the main
run loop turns, so `MainLoop` turns it from the asyncio loop for as long as a stream plays.
"""
import asyncio
import ctypes

import objc
from Foundation import NSURL

FRAMEWORK = "/System/Library/Frameworks/AVFoundation.framework"
COREFOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
WATCH = 0.2
READY, FAILED = 1, 2
_classes = {}


def _class(name):
    if not _classes:
        objc.loadBundle("AVFoundation", {}, bundle_path=FRAMEWORK, scan_classes=False)
        _classes.update((n, objc.lookUpClass(n)) for n in ("AVAudioPlayer", "AVPlayer"))
    return _classes[name]


def _first(result):
    return result[0] if isinstance(result, tuple) else result


class MainLoop:
    """Turns the main run loop while at least one holder needs it."""

    def __init__(self):
        self.users, self.task, self.turn = 0, None, None

    def _turner(self):
        if self.turn is None:
            cf = ctypes.CDLL(COREFOUNDATION)
            cf.CFRunLoopRunInMode.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_bool]
            cf.CFRunLoopRunInMode.restype = ctypes.c_int32
            mode = ctypes.c_void_p.in_dll(cf, "kCFRunLoopDefaultMode")
            self.turn = lambda: cf.CFRunLoopRunInMode(mode, 0, True)
        return self.turn

    async def _run(self):
        turn = self._turner()
        while self.users:
            turn()
            await asyncio.sleep(0.25)

    def hold(self):
        self.users += 1
        if self.task is None or self.task.done():
            self.task = asyncio.ensure_future(self._run())

        def release():
            self.users = max(0, self.users - 1)

        return release


main_loop = MainLoop()


def _finish(done, ok):
    if not done.done():
        done.set_result(ok)


async def play_file(path, device="", volume=1.0, loop=False):
    """Plays a sound file on an output device given by its CoreAudio UID ("" for the default).

    Returns (stop, done) where done resolves to False when the file cannot be decoded."""
    done = asyncio.get_running_loop().create_future()
    with objc.autorelease_pool():
        player = _first(_class("AVAudioPlayer").alloc().initWithContentsOfURL_error_(NSURL.fileURLWithPath_(str(path)), None))
        if player is not None:
            if device:
                player.setCurrentDevice_(device)
            player.setVolume_(min(max(float(volume), 0.0), 1.0))
            player.setNumberOfLoops_(-1 if loop else 0)
    if player is None or not player.play():
        _finish(done, False)
        return lambda: None, done
    holder = [player]

    def stop():
        if holder:
            holder.pop().stop()
        _finish(done, True)

    async def watch():
        while holder and holder[0].isPlaying():
            await asyncio.sleep(WATCH)
        holder.clear()
        _finish(done, True)

    asyncio.ensure_future(watch())
    return stop, done


async def play_stream(url, device="", volume=1.0, timeout=20):
    """Streams an address until stopped. done resolves to False if the stream never starts or breaks."""
    done = asyncio.get_running_loop().create_future()
    with objc.autorelease_pool():
        player = _class("AVPlayer").playerWithURL_(NSURL.URLWithString_(str(url)))
    if player is None:
        _finish(done, False)
        return lambda: None, done
    if device:
        player.setAudioOutputDeviceUniqueID_(device)
    player.setVolume_(min(max(float(volume), 0.0), 1.0))
    release = main_loop.hold()
    player.play()
    holder = [player]

    def stop():
        if holder:
            current = holder.pop()
            current.pause()
            current.replaceCurrentItemWithPlayerItem_(None)
            release()
        _finish(done, True)

    async def watch():
        started, waited = False, 0.0
        while holder:
            item = holder[0].currentItem()
            status = item.status() if item is not None else FAILED
            if status == FAILED or (not started and waited >= timeout):
                _finish(done, False)
                stop()
                return
            started = started or status == READY
            await asyncio.sleep(0.5)
            waited += 0.5

    asyncio.ensure_future(watch())
    return stop, done
