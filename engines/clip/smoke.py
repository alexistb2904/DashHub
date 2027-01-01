"""Records this screen for a few seconds with the built engine and checks the file it writes.

    python engines/clip/smoke.py <dashhub-clip> [seconds] [json merged into the settings]

Prints what the engine says, its cost, and where the clip is. Exits with 0 when macOS refuses the screen, as on a build server.
"""
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path


def boxes(data, start=0, end=None):
    end = len(data) if end is None else end
    while start + 8 <= end:
        size, kind = int.from_bytes(data[start:start + 4], "big"), data[start + 4:start + 8].decode("latin-1")
        head = 8
        if size == 1:
            size, head = int.from_bytes(data[start + 8:start + 16], "big"), 16
        yield kind, start + head, start + (size or end - start)
        start += size or end - start


def tracks(data):
    moov = next((a, b) for kind, a, b in boxes(data) if kind == "moov")
    return sum(kind == "trak" for kind, *_ in boxes(data, *moov))


def main():
    exe = str(Path(sys.argv[1]).resolve())
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 5
    extra = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    found = json.loads(subprocess.run([exe, "list"], capture_output=True, encoding="utf-8", timeout=30, check=True).stdout)
    print("list:", json.dumps({**found, "audio": len(found["audio"])}))
    assert found["monitors"] and {"id": "default", "name": "", "kind": "output"} in found["audio"]
    config = {"height": 1080, "fps": 60, "bitrate": 12_000_000, "seconds": 30, "sources": [{"id": "default", "kind": "output", "level": 1}], **extra}
    # Every screen of this computer, as when the owner picks them all.
    screens = [{**config, "monitor": m["id"], "strict": True} for m in found["monitors"]]
    target = Path(tempfile.mkdtemp(prefix="dashhub-clip-")) / "clip é.mp4"
    engine = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
    events, changed = [], threading.Condition()

    def read():
        for line in engine.stdout:
            with changed:
                events.append(json.loads(line))
                print(" ", line.strip())
                changed.notify_all()

    def wait(*kinds, **more):
        def found():
            return next((e for e in events if e["event"] in kinds and more.items() <= e.items()), None)

        with changed:
            assert changed.wait_for(found, 20), f"no {kinds} in 20 s"
            return found()

    def send(order):
        engine.stdin.write(json.dumps(order) + "\n")
        engine.stdin.flush()

    threading.Thread(target=read, daemon=True).start()
    try:
        send(screens)
        first = wait("ready", "error")
        if first.get("code") == "permission":
            print("The system refuses screen recording here: nothing more to check")
            return
        assert first["event"] == "ready" or first.get("source") is not None, first
        try:
            import psutil

            process = psutil.Process(engine.pid)
            before, since = sum(process.cpu_times()[:2]), time.time()
            time.sleep(seconds)
            cost = (sum(process.cpu_times()[:2]) - before) / (time.time() - since)
            print(f"cost: {cost:.1%} of one core, {process.memory_info().rss / 1e6:.0f} MB")
        except ImportError:
            time.sleep(seconds)
        for number in range(len(screens)):
            clip = target.with_stem(f"{target.stem} {number + 1}")
            send({"do": "save", "id": number, "path": str(clip), "seconds": 3, "screen": number})
            saved = wait("saved", "failed", id=number)
            assert saved["event"] == "saved" and 2.5 <= saved["seconds"] <= 6, saved
            assert tracks(clip.read_bytes()) == 2 and not list(target.parent.glob("*.part"))
            print("clip:", clip)
        send({"do": "look", "id": 50, "seconds": 5})
        assert len(wait("looked", id=50)["motion"]) == 5
        video = target.with_stem("video é")
        send({"do": "record", "id": 100, "path": str(video), "screen": 0})
        for on in (True, False):
            time.sleep(3)
            send({"do": "pause", "id": 100, "on": on})
        time.sleep(4)
        send({"do": "finish", "id": 100})
        made = wait("recorded", "failed", id=100)
        assert made["event"] == "recorded" and 4 <= made["seconds"] <= 9.5, made
        assert tracks(video.read_bytes()) == 2 and not list(target.parent.glob("*.part"))
        print("video:", video)
    finally:
        engine.stdin.close()
        assert engine.wait(5) in (0, 77)


main()
