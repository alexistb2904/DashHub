"""Sound through a loopback device, when the runner has one (test-macos.yml installs BlackHole). Changes no default device."""
import asyncio
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

if sys.platform != "darwin":
    print("loopback: skipped on this platform")
    raise SystemExit(0)


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform.macos import activity, coreaudio as ca, player
from dashhub.platform.pc import sensors

loopback = next((d for d in ca.devices() if "blackhole" in d["name"].lower() and d["output"] and d["input"]), None)
if loopback is None:
    print("loopback: skipped, no loopback device")
    raise SystemExit(0)

RECORD = """
import time, objc
from Foundation import NSURL
objc.loadBundle("AVFoundation", {}, bundle_path="/System/Library/Frameworks/AVFoundation.framework", scan_classes=False)
recorder = objc.lookUpClass("AVAudioRecorder").alloc().initWithURL_settings_error_(NSURL.fileURLWithPath_(%r), {}, None)
recorder = recorder[0] if isinstance(recorder, tuple) else recorder
print("recording" if recorder.record() else "refused", flush=True)
time.sleep(6)
recorder.stop()
"""


async def main():
    with tempfile.TemporaryDirectory() as temp:
        tone = Path(temp) / "tone.wav"
        with wave.open(str(tone), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x10\x00" * 22050 * 2)
        h = ca.hal()
        stop, done = await player.play_file(tone, loopback["uid"], 0.2)
        await asyncio.sleep(0.5)
        assert h.u32(loopback["id"], ca.RUNNING_SOMEWHERE) == 1, "the loopback device is not playing"
        assert os.getpid() in ca.process_pids(ca.PLAYING), "CoreAudio does not list this process as playing"
        stop()
        assert await asyncio.wait_for(done, 2) is True

        child = subprocess.Popen([sys.executable, "-c", RECORD % str(Path(temp) / "take.caf")], stdout=subprocess.PIPE, text=True)
        try:
            started = child.stdout.readline().strip()
            if started != "recording":
                print("loopback: recording refused on this runner, microphone naming not checked")
                return
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and child.pid not in (ca.process_pids(ca.RECORDING) or []):
                await asyncio.sleep(0.2)
            assert child.pid in ca.process_pids(ca.RECORDING), "CoreAudio does not list the recording process"
            names = await sensors.microphone()
            assert names and all(names), f"no app named for the microphone: {names!r}"
            assert activity.app_name(child.pid), "the recording process has no name"
        finally:
            child.kill()
            child.wait()


asyncio.run(main())
print("loopback: ok")
