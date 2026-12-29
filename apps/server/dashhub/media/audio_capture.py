import asyncio
from array import array
from contextlib import aclosing, suppress
from functools import cache
import subprocess
import sys

from .audio import ALL, FRAMES, FRAME_TIME, HEARD, RATE
from ..platform.xdg import clean_env

SCALE = 1 / 32768


def _pcm16(data):
    samples = array("h", data)
    if sys.byteorder != "little":
        samples.byteswap()
    return list(zip(map(SCALE.__mul__, samples[0::2]), map(SCALE.__mul__, samples[1::2])))

async def _pulse(size, kind, name):
    if kind == "app":
        from ..platform.pc.controls import _linux_sessions, slug

        found = (await _linux_sessions()).get(slug(name))
        if not found:
            raise LookupError(name)
        device = f"--monitor-stream={found['indexes'][0]}"
    elif name == "default":
        device = "--device=@DEFAULT_SOURCE@" if kind == "input" else "--device=@DEFAULT_MONITOR@"
    else:
        device = f"--device={name}" if kind == "input" else f"--device={name}.monitor"
    proc = await asyncio.create_subprocess_exec(
        "parec", device, "--raw", "--format=s16le", f"--rate={RATE}",
        "--channels=2", f"--latency-msec={min(70, size * 1000 // RATE)}", env=clean_env(),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    try:
        while True:
            yield _pcm16(await asyncio.wait_for(proc.stdout.readexactly(size * 4), 2))
    except (asyncio.TimeoutError, asyncio.IncompleteReadError) as error:
        # Paused, or for an app, closed: it is heard again once it plays.
        if kind == "app" or not isinstance(error, asyncio.IncompleteReadError):
            raise LookupError(name) from error
        raise
    finally:
        with suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()

async def _wasapi(size, kind, name):
    import struct
    from ctypes import byref, c_longlong, c_uint32, string_at

    from ..platform.windows import sound
    from ..platform.windows.sound import P, ask, guid, method, value

    client, gone = await asyncio.to_thread(sound.client_of, kind, name)
    loopback = 0 if kind == "input" else 0x20000
    method(3, c_uint32, c_uint32, c_longlong, c_longlong, P, P)(client, 0, 0x80000000 | loopback, 3_000_000, 0, struct.pack("<HHIIHHH", 1, 2, RATE, RATE * 4, 4, 16, 0), None)
    capture = ask(method(14, P, P), client, guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317"))
    read, let_go, waiting = method(3, P, P, P, P, P), method(4, c_uint32), method(5, P)
    data, count, flags = P(), c_uint32(), c_uint32()
    start, stop = method(10), method(11)
    # The buffer only holds 20 ms when it is not the one of a device, whatever is asked.
    least = .008 if size < FRAMES or kind in ("app", "all") else .018
    loop = asyncio.get_running_loop()
    last_data, check_device, held = loop.time(), loop.time() + 2, 0
    start(client)
    try:
        while True:
            packet = bytearray()
            while value(c_uint32, waiting, capture):
                read(capture, byref(data), byref(count), byref(flags), None, None)
                try:
                    packet.extend(bytes(count.value * 4) if flags.value & 2 else string_at(data, count.value * 4))
                finally:
                    let_go(capture, count.value)
            now = loop.time()
            if packet:
                last_data = now
                held = (held + len(packet) // 4) % size
                yield _pcm16(packet)
            elif now - last_data >= FRAME_TIME:
                last_data = now
                yield [(0.0, 0.0)] * FRAMES
            if now >= check_device:
                if gone():
                    return
                check_device = now + 2
            await asyncio.sleep(least if kind in ("app", "all") else max(least, (size - held) / RATE - .01))
    finally:
        with suppress(OSError):
            stop(client)

@cache
def _mac_output():
    import objc
    import ScreenCaptureKit as sc
    from Foundation import NSObject
    from CoreMedia import (CMAudioFormatDescriptionGetStreamBasicDescription, CMBlockBufferCopyDataBytes,
                           CMSampleBufferGetDataBuffer, CMSampleBufferGetFormatDescription, CMSampleBufferGetNumSamples)

    class DashHubAudioOutput(NSObject, protocols=[objc.protocolNamed("SCStreamOutput")]):
        def stream_didOutputSampleBuffer_ofType_(self, stream, sample, kind):
            count = CMSampleBufferGetNumSamples(sample)
            if kind != sc.SCStreamOutputTypeAudio or not count:
                return
            fmt = CMAudioFormatDescriptionGetStreamBasicDescription(CMSampleBufferGetFormatDescription(sample))
            buf = CMSampleBufferGetDataBuffer(sample)
            if not buf or not fmt:
                return
            # By place: pyobjc gives a plain tuple when its CoreAudio package is not installed, and an exception here ends the server.
            rate, _, flags, _, _, _, channels, *_ = fmt
            if rate != RATE or channels != 2 or not flags & 1:
                return
            error, data = CMBlockBufferCopyDataBytes(buf, 0, count * 8, None)
            if not error:
                samples = array("f", data)
                pair = zip(samples[:count], samples[count:]) if flags & 32 else zip(samples[::2], samples[1::2])
                self.receive(list(pair))

    return DashHubAudioOutput

async def _mac(size, kind, name):
    if (kind, name) != ("output", "default"):
        raise LookupError(name)
    import Quartz
    import ScreenCaptureKit as sc

    if not hasattr(sc.SCStreamConfiguration, "setCapturesAudio_") or not Quartz.CGPreflightScreenCaptureAccess():
        raise PermissionError("Screen & System Audio Recording is unavailable")

    loop = asyncio.get_running_loop()
    packets = asyncio.Queue(maxsize=12)

    def enqueue(samples):
        if packets.full():
            packets.get_nowait()
        packets.put_nowait(samples)

    def receive(samples):
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(enqueue, samples)

    async def completed(start, content=False):
        future = loop.create_future()

        def finish(value, error):
            if not future.done():
                if error is not None:
                    future.set_exception(OSError(str(error)))
                else:
                    future.set_result(value)

        def result(value, error):
            with suppress(RuntimeError):
                loop.call_soon_threadsafe(finish, value, error)

        start(result if content else lambda error: result(None, error))
        return await asyncio.wait_for(future, 5)

    screens = await completed(sc.SCShareableContent.getShareableContentWithCompletionHandler_, content=True)
    if not screens.displays():
        raise OSError("No display for ScreenCaptureKit")
    config = sc.SCStreamConfiguration.alloc().init()
    config.setCapturesAudio_(True)
    config.setExcludesCurrentProcessAudio_(True)
    config.setSampleRate_(RATE)
    config.setChannelCount_(2)
    selected = sc.SCContentFilter.alloc().initWithDisplay_excludingWindows_(screens.displays()[0], [])
    stream = sc.SCStream.alloc().initWithFilter_configuration_delegate_(selected, config, None)
    output = _mac_output().alloc().init()
    output.receive = receive
    added, error = stream.addStreamOutput_type_sampleHandlerQueue_error_(output, sc.SCStreamOutputTypeAudio, None, None)
    if not added:
        raise OSError(str(error))
    try:
        await completed(stream.startCaptureWithCompletionHandler_)
        while True:
            yield await asyncio.wait_for(packets.get(), 2)
    finally:
        with suppress(OSError, asyncio.TimeoutError):
            await completed(stream.stopCaptureWithCompletionHandler_)
        stream.removeStreamOutput_type_error_(output, sc.SCStreamOutputTypeAudio, None)

async def frames(size=FRAMES, source=HEARD):
    capture = {"win32": _wasapi, "darwin": _mac}.get(sys.platform, _pulse)
    kind, _, name = source.partition(":")
    pending = []
    async with aclosing(capture(size, kind, name)) as packets:
        async for packet in packets:
            pending.extend(packet)
            while len(pending) >= size:
                yield pending[:size]
                del pending[:size]

async def sources():
    """What this computer can listen to, as (source, name). A Mac only gives the sound of the whole computer."""
    found = [(ALL, "")]
    if sys.platform == "darwin":
        return found
    if sys.platform == "win32":
        from ..platform.windows.sound import INPUT, OUTPUT, devices, players

        names = {name for _, name in await asyncio.to_thread(players)}
        outputs, inputs = await asyncio.gather(asyncio.to_thread(devices, OUTPUT), asyncio.to_thread(devices, INPUT))
        outputs, inputs = [(d[0], d[1] or d[0]) for d in outputs], [(d[0], d[1] or d[0]) for d in inputs]
    else:
        from ..platform.linux import pulse
        from ..platform.pc.controls import apps

        if not pulse.available():
            return found
        sinks, mics = await asyncio.gather(pulse.nodes("sinks"), pulse.nodes("sources"))
        names = {app["name"] for app in (await apps()).values()}
        outputs, inputs = [(n["name"], n["description"] or n["name"]) for n in sinks], [(n["name"], n["description"] or n["name"]) for n in mics if not n["monitor"]]
    playing = sorted((name for name in names if not name.lower().startswith(("dashhub", "audiodg"))), key=str.lower)
    return [*found, (HEARD, ""), *((f"app:{name}", name) for name in playing), *((f"output:{at}", name) for at, name in outputs),
            ("input:default", ""), *((f"input:{at}", name) for at, name in inputs)]
