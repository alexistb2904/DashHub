import asyncio
from array import array
from contextlib import aclosing, suppress
from functools import cache
import subprocess
import sys

from .audio import RATE, FRAMES, FRAME_TIME
from .xdg import clean_env

SCALE = 1 / 32768


def _pcm16(data):
    samples = array("h", data)
    if sys.byteorder != "little":
        samples.byteswap()
    return list(zip(map(SCALE.__mul__, samples[0::2]), map(SCALE.__mul__, samples[1::2])))

async def _pulse():
    proc = await asyncio.create_subprocess_exec(
        "parec", "--device=@DEFAULT_MONITOR@", "--raw", "--format=s16le", f"--rate={RATE}",
        "--channels=2", "--latency-msec=70", env=clean_env(),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    try:
        while True:
            yield _pcm16(await asyncio.wait_for(proc.stdout.readexactly(FRAMES * 4), 2))
    finally:
        with suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()

# comtypes keeps every interface class it ever sees, so this one is made once and not at each capture.
@cache
def _capture_client():
    from ctypes import POINTER, c_ubyte, c_ulonglong
    from ctypes.wintypes import DWORD, UINT
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    class IAudioCaptureClient(IUnknown):
        _iid_ = GUID("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetBuffer",
                      (["out"], POINTER(POINTER(c_ubyte)), "data"),
                      (["out"], POINTER(UINT), "frames"),
                      (["out"], POINTER(DWORD), "flags"),
                      (["in"], POINTER(c_ulonglong), "position"),
                      (["in"], POINTER(c_ulonglong), "timestamp")),
            COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], UINT, "frames")),
            COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], POINTER(UINT), "frames")),
        ]

    return IAudioCaptureClient

async def _wasapi():
    from ctypes import byref, string_at
    import comtypes
    from pycaw.api.audioclient import IAudioClient, WAVEFORMATEX
    from pycaw.api.mmdeviceapi import IMMDeviceEnumerator
    from pycaw.constants import CLSID_MMDeviceEnumerator

    IAudioCaptureClient = _capture_client()
    devices = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)
    endpoint = devices.GetDefaultAudioEndpoint(0, 1)
    endpoint_id = endpoint.GetId()
    client = endpoint.Activate(IAudioClient._iid_, comtypes.CLSCTX_INPROC_SERVER, None).QueryInterface(IAudioClient)
    format = WAVEFORMATEX(1, 2, RATE, RATE * 4, 4, 16, 0)
    client.Initialize(0, 0x80020000, 3_000_000, 0, byref(format), None)
    capture = client.GetService(byref(IAudioCaptureClient._iid_)).QueryInterface(IAudioCaptureClient)
    loop = asyncio.get_running_loop()
    last_data, check_device, held = loop.time(), loop.time() + 2, 0
    client.Start()
    try:
        while True:
            packet = bytearray()
            while capture.GetNextPacketSize():
                data, count, flags = capture.GetBuffer(None, None)
                try:
                    packet.extend(bytes(count * 4) if flags & 2 else string_at(data, count * 4))
                finally:
                    capture.ReleaseBuffer(count)
            now = loop.time()
            if packet:
                last_data = now
                held = (held + len(packet) // 4) % FRAMES
                yield _pcm16(packet)
            elif now - last_data >= FRAME_TIME:
                last_data = now
                yield [(0.0, 0.0)] * FRAMES
            if now >= check_device:
                if devices.GetDefaultAudioEndpoint(0, 1).GetId() != endpoint_id:
                    return
                check_device = now + 2
            await asyncio.sleep(max(.018, (FRAMES - held) / RATE - .01))
    finally:
        with suppress(OSError, comtypes.COMError):
            client.Stop()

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
            if not buf or not fmt or fmt.mSampleRate != RATE or fmt.mChannelsPerFrame != 2 or not (fmt.mFormatFlags & 1):
                return
            error, data = CMBlockBufferCopyDataBytes(buf, 0, count * 8, None)
            if not error:
                samples = array("f", data)
                pair = zip(samples[:count], samples[count:]) if fmt.mFormatFlags & 32 else zip(samples[::2], samples[1::2])
                self.receive(list(pair))

    return DashHubAudioOutput

async def _mac():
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

async def frames():
    capture = {"win32": _wasapi, "darwin": _mac}.get(sys.platform, _pulse)
    pending = []
    async with aclosing(capture()) as source:
        async for packet in source:
            pending.extend(packet)
            while len(pending) >= FRAMES:
                yield pending[:FRAMES]
                del pending[:FRAMES]
