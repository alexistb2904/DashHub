import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core.paths import DATA, read_json, write_json  # noqa: E402
from dashhub.media import videos  # noqa: E402


def report(codec="h264", width=1920, height=1080, rate="5000000", audio="aac", fmt="mov,mp4,m4a,3gp,3g2,mj2", pix="yuv420p"):
    streams = [{"codec_type": "video", "codec_name": codec, "width": width, "height": height, "pix_fmt": pix}]
    if audio:
        streams.append({"codec_type": "audio", "codec_name": audio})
    return {"streams": streams, "format": {"format_name": fmt, "bit_rate": rate}}


def test_plain():
    assert videos.plain(report(), "mp4")
    assert videos.plain(report(width=1080, height=1920, audio=None), "mp4"), "a phone video upright is not too large"
    assert videos.plain(report(codec="vp9", audio="opus", fmt="matroska,webm"), "webm")
    assert videos.plain({**report(rate=None), "format": {"format_name": "mov,mp4", "size": "1000000", "duration": "10"}}, "mp4")
    for converted, ext in ((report(width=3840, height=2160), "mp4"), (report(width=1440, height=1440), "mp4"), (report(rate="20000000"), "mp4"),
                           (report(codec="hevc"), "mp4"), (report(audio="ac3"), "mp4"), (report(pix="yuv420p10le"), "mp4"),
                           (report(), "mov"), (report(), "mkv"), (report(fmt="matroska,webm"), "webm"), (report(fmt="matroska,webm"), "mp4"),
                           (report(rate=None), "mp4"), ({"streams": [], "format": {}}, "mp4")):
        assert not videos.plain(converted, ext), (converted, ext)


def test_names():
    FOLDER = videos.FOLDER
    FOLDER.mkdir(parents=True, exist_ok=True)
    name = "a" * 24 + ".mp4"
    (FOLDER / name).write_bytes(b"x")
    assert videos.find(name) == FOLDER / name
    for forged in ("../deck.json", name.upper(), name + "/", "..\\" + name, "../" + name, "a" * 24 + ".exe", "a" * 32 + ".mp4", None, 3):
        assert videos.find(forged) is None, forged
    write_json(DATA / "deck.json", {"pages": [{"widgets": [{"type": "video", "videos": [name, "b" * 32 + ".mp4"]}]}]})
    assert videos.used() == {name}, "a folder video name is never read as an upload"
    (FOLDER / name).unlink()


def test_folder():
    root = Path(tempfile.mkdtemp()).resolve()
    (root / "trip" / "day 2").mkdir(parents=True)
    (root / ".hidden").mkdir()
    for path in (root / "a.MP4", root / "trip" / "day 2" / "b.webm", root / "notes.txt", root / ".hidden" / "c.mp4", root / "empty.mkv"):
        path.write_bytes(b"" if path.name == "empty.mkv" else b"video")
    found = videos.scan(str(root))
    assert [os.path.basename(p) for p in found.values()] == ["a.MP4", "b.webm"], found
    assert all(videos.FOLDER_NAME.fullmatch(n) for n in found)
    first = next(iter(found))
    assert first.endswith(".mp4")
    roots = videos.folders({"pages": [{"widgets": [{"type": "video", "source": "folder", "folder": str(root)},
                                                   {"type": "gallery", "source": "folder", "folder": "/photos"},
                                                   {"type": "video", "folder": "/elsewhere"}]}]})
    assert roots == {str(root)}
    assert videos.folder_file(first, roots) == root / "a.MP4"
    for forged in (first.upper(), "../" + first, first[:24] + ".mp4", first[:-4] + ".exe"):
        assert videos.folder_file(forged, roots) is None, forged
    assert videos.folder_file(first, {"/elsewhere"}) is None
    outside = Path(tempfile.mkdtemp()).resolve() / "private.mp4"
    outside.write_bytes(b"video")
    try:
        os.symlink(outside, root / "link.mp4")
    except OSError:
        print("skipped: no symlink here")
        return
    videos.in_folders._scans.clear()
    [escaped] = [n for n, p in videos.scan(str(root)).items() if p.endswith("link.mp4")]
    assert videos.folder_file(escaped, roots) is None, "a link must not lead out of the folder"


def test_prune():
    FOLDER, CACHE = videos.FOLDER, videos.CACHE
    FOLDER.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    kept, dropped, back = ("1" * 24 + ".mp4", "2" * 24 + ".mov", "3" * 24 + ".webm")
    for name in (kept, dropped, back):
        (FOLDER / name).write_bytes(b"v")
    (CACHE / ("2" * 24 + ".mp4")).write_bytes(b"c")
    deck_of = lambda *names: write_json(DATA / "deck.json", {"pages": [{"widgets": [{"type": "video", "videos": list(names)}]}]})
    clock, real_time = [time.time()], videos.time.time
    videos.time.time = lambda: clock[0]
    try:
        deck_of(kept, back)
        videos.prune(force=True)
        assert set(read_json(videos.UNUSED, {})) == {dropped}
        deck_of(kept)
        videos.prune(force=True)
        assert set(read_json(videos.UNUSED, {})) == {dropped, back}
        clock[0] += 3 * 86400
        deck_of(kept, back)
        videos.prune(force=True)
        assert set(read_json(videos.UNUSED, {})) == {dropped}, "a name used again leaves the unused list"
        clock[0] += 5 * 86400
        deck_of(kept)
        real = videos.used
        videos.used = lambda: (_ for _ in ()).throw(PermissionError())
        videos.prune(force=True)
        assert videos.find(dropped), "an unreadable deck file must not count as no reference"
        videos.used = real
        videos.prune(force=True)
        assert videos.find(back) and not videos.find(dropped), "a video put back starts its unused time again"
        assert not (CACHE / ("2" * 24 + ".mp4")).exists(), "the converted copy goes with its video"
        clock[0] += 8 * 86400
        videos.prune(force=True)
        assert videos.find(kept) and not videos.find(back)
        assert read_json(videos.UNUSED, {}) == {}
    finally:
        videos.time.time = real_time


def test_cache_cap():
    CACHE = videos.CACHE
    shutil.rmtree(CACHE, ignore_errors=True)
    CACHE.mkdir(parents=True)
    now = time.time()
    used = "1" * 24 + ".mp4"
    write_json(DATA / "deck.json", {"pages": [{"widgets": [{"type": "video", "videos": [used]}]}]})
    (videos.FOLDER / used).write_bytes(b"v")
    for i, age in enumerate((1, 2, 3, 40)):
        path = CACHE / f"{str(i) * 32}.mp4"
        path.write_bytes(b"x" * 100)
        os.utime(path, (now - age * 86400, now - age * 86400))
    old_used = CACHE / ("1" * 24 + ".mp4")
    old_used.write_bytes(b"x" * 10)
    os.utime(old_used, (now - 60 * 86400, now - 60 * 86400))
    cap, videos.MAX_CACHE_BYTES = videos.MAX_CACHE_BYTES, 210
    try:
        videos.prune(force=True)
    finally:
        videos.MAX_CACHE_BYTES = cap
    left = sorted(p.name for p in CACHE.iterdir())
    assert left == ["0" * 32 + ".mp4", "1" * 24 + ".mp4", "1" * 32 + ".mp4"], left


def test_without_ffmpeg():
    real = videos.FFMPEG, videos.FFPROBE
    videos.FFMPEG = videos.FFPROBE = None
    try:
        assert not videos.available()
        try:
            asyncio.run(videos.ready("a" * 24 + ".mp4", Path("x")))
            raise AssertionError("no ffmpeg, no video")
        except videos.Unplayable:
            pass
    finally:
        videos.FFMPEG, videos.FFPROBE = real


def test_decision():
    calls = []

    async def fake_probe(path):
        calls.append(path)
        return reports[path.name]

    async def run():
        real_probe, real_convert = videos.probe, videos._convert
        videos.probe = fake_probe
        started = []

        async def fake_convert(name, src, out):
            started.append(name)
            videos._jobs.pop(name, None)

        videos._convert = fake_convert
        real_tools = videos.FFMPEG, videos.FFPROBE
        videos.FFMPEG = videos.FFPROBE = "ffmpeg"
        try:
            assert await videos.ready(plain, Path(plain)) == Path(plain)
            assert await videos.ready(plain, Path(plain)) == Path(plain) and len(calls) == 1, "a decision is made once"
            assert await videos.ready(heavy, Path(heavy)) is None
            await asyncio.sleep(0)
            assert started == [heavy]
            try:
                await videos.ready(broken, Path(broken))
                raise AssertionError("not a video")
            except videos.Unplayable:
                pass
            calls.clear()
            try:
                await videos.ready(broken, Path(broken))
                raise AssertionError("a failed file stays failed")
            except videos.Unplayable:
                assert not calls
        finally:
            videos.probe, videos._convert = real_probe, real_convert
            videos.FFMPEG, videos.FFPROBE = real_tools

    plain, heavy, broken = "4" * 24 + ".mp4", "5" * 24 + ".mkv", "6" * 24 + ".avi"
    reports = {plain: report(), heavy: report(codec="hevc", fmt="matroska,webm"), broken: None}
    asyncio.run(run())


def test_real():
    if not videos.available():
        print("skipped: ffmpeg is not on this machine")
        return
    folder = Path(tempfile.mkdtemp()).resolve()
    src = folder / "tall.mkv"
    subprocess.run([videos.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1200x2400:rate=10:duration=1", "-c:v", "mpeg4", str(src)], check=True)

    class Stream:
        def __init__(self, data):
            self.data = data

        async def iter_chunked(self, size):
            for at in range(0, len(self.data), size):
                yield self.data[at:at + size]

    async def run():
        name = await videos.receive(Stream(src.read_bytes()), "mkv")
        assert videos.NAME.fullmatch(name) and videos.find(name)
        assert await videos.ready(name, videos.find(name)) is None, "a file to convert is not sent before it is converted"
        await videos._jobs[name]
        out = await videos.ready(name, videos.find(name))
        assert out.parent == videos.CACHE and out.suffix == ".mp4"
        info = await videos.probe(out)
        assert videos.plain(info, "mp4"), info
        assert (info["streams"][0]["width"], info["streams"][0]["height"]) == (960, 1920)
        try:
            await videos.receive(Stream(b"not a video at all"), "mp4")
            raise AssertionError("not a video")
        except ValueError:
            pass
        assert not [p for p in videos.FOLDER.iterdir() if p.suffix == ".part"]
        script = f"ffconcat version 1.0\nfile {src.name}\n".encode()
        try:
            await videos.receive(Stream(script), "mkv")
            raise AssertionError("a concat script named .mkv must not be read")
        except ValueError:
            pass
        (folder / "cat.mkv").write_bytes(script)
        assert (await videos.probe(folder / "cat.mkv"))["format"]["format_name"] == "concat"
        try:
            await videos.ready("b" * 32 + ".mkv", folder / "cat.mkv")
            raise AssertionError("only real video containers are read")
        except videos.Unplayable:
            pass

    asyncio.run(run())
    assert videos.content_type(Path("clips") / "CLIP.MP4") == "video/mp4"


def test_tool_in_current_folder():
    tool = "dashhub-no-such-tool"
    back = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        planted = Path(tmp) / (tool + (".exe" if os.name == "nt" else ""))
        planted.write_bytes(b"x")
        planted.chmod(0o755)
        os.chdir(tmp)
        try:
            assert videos._find(tool) is None, "a file in the current folder is never run as ffmpeg"
        finally:
            os.chdir(back)


def main():
    test_plain()
    test_names()
    test_folder()
    test_prune()
    test_cache_cap()
    test_without_ffmpeg()
    test_tool_in_current_folder()
    test_decision()
    test_real()
    print("Videos: all checks passed.")


if __name__ == "__main__":
    main()
