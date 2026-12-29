import asyncio
import base64
import os
import sys
import tempfile
import time
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core.paths import DATA, write_json  # noqa: E402
from dashhub.dashboard import deck  # noqa: E402
from dashhub.hosting.mirror import Mirror  # noqa: E402
from dashhub.media import photos  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 40
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"y" * 40


def test_store():
    name = photos.store(PNG)
    assert photos.NAME.fullmatch(name) and name.endswith(".png") and photos.find(name).read_bytes() == PNG
    assert photos.store(PNG) == name
    assert photos.store(WEBP).endswith(".webp")
    font = photos.store(b"wOF2" + b"font-bytes-918273645" * 8)
    assert font.endswith(".woff2") and photos.find(font) and not photos.IMAGE.fullmatch(font), "a theme font is kept, never taken for an image"
    assert photos.store(b"OTTO" + b"x" * 64).endswith(".otf") and photos.store(b"\x00\x01\x00\x00" + b"y" * 64).endswith(".ttf")
    for bad in (b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"", b"GIF8"):
        try:
            photos.store(bad)
            raise AssertionError(bad)
        except photos.TooLarge:
            raise AssertionError(bad)
        except ValueError:
            pass
    try:
        photos.store(PNG + b"z" * photos.MAX_BYTES)
        raise AssertionError("too large")
    except photos.TooLarge:
        pass
    for forged in ("../deck.json", name.upper(), name + "/", "..\\" + name, None):
        assert photos.find(forged) is None, forged


def test_prune():
    kept, dropped, back = photos.store(PNG + b"1"), photos.store(PNG + b"2"), photos.store(PNG + b"3")
    old = time.time() - 90 * 86400
    for name in (kept, dropped, back):
        os.utime(photos.FOLDER / name, (old, old))
    deck_of = lambda *names: write_json(DATA / "deck.json", {"pages": [{"widgets": [{"type": "gallery", "photos": list(names)}]}]})
    clock, real_time = [time.time()], photos.time.time
    photos.time.time = lambda: clock[0]
    try:
        deck_of(kept, back)
        photos.prune(force=True)
        deck_of(kept)
        photos.prune(force=True)
        assert photos.find(back), "a photo uploaded long ago and just removed is not deleted at once"
        clock[0] += 3 * 86400
        deck_of(kept, back)
        photos.prune(force=True)
        clock[0] += 5 * 86400
        deck_of(kept)
        real = photos.used
        photos.used = lambda: (_ for _ in ()).throw(PermissionError())
        photos.prune(force=True)
        assert photos.find(dropped), "an unreadable deck file must not count as no reference"
        photos.used = real
        photos.prune(force=True)
        assert photos.find(back) and not photos.find(dropped), "a photo put back starts its unused time again"
        clock[0] += 8 * 86400
        photos.prune(force=True)
        assert photos.find(kept) and not photos.find(dropped) and not photos.find(back)
        assert kept not in photos.read_json(photos.UNUSED, {}) and back not in photos.read_json(photos.UNUSED, {})
        backup = photos.store(PNG + b"4")
        write_json(DATA / "deck.backup.json", {"theme": {"image": backup}})
        clock[0] += 30 * 86400
        photos.prune(force=True)
        assert photos.find(backup), "a photo only the backup uses is kept"
    finally:
        photos.time.time = real_time
        (DATA / "deck.backup.json").unlink(missing_ok=True)


def test_full():
    cap, photos.MAX_FILES = photos.MAX_FILES, len(list(photos.FOLDER.iterdir()))
    try:
        photos.store(PNG + b"over")
        raise AssertionError("over the cap")
    except photos.Full:
        pass
    finally:
        photos.MAX_FILES = cap


def test_theme():
    page = [{"widgets": []}]
    name = photos.store(PNG)
    assert deck.clean({"pages": page, "theme": {"image": name, "dim": 3}})["theme"] == {"accent": "#86393f", "image": name, "dim": 0.8}
    assert deck.clean({"pages": page, "theme": {"image": name, "dim": "x"}})["theme"]["dim"] == 0.3
    assert deck.clean({"pages": page, "theme": {"image": name, "dim": 10 ** 400}})["theme"]["dim"] == 0.8
    assert "image" not in deck.clean({"pages": page, "theme": {"image": "../x.png", "dim": 0.2}})["theme"]
    assert "dim" not in deck.clean({"pages": page, "theme": {"image": "https://e.com/a.png", "dim": 0.2}})["theme"]


def test_fetch_from_server():
    data = PNG + b"from-server"
    name = photos.name_of(data)
    asked = []

    class Client:
        reply = data

        async def request(self, message, timeout):
            asked.append(message)
            return {"ok": True, "data": base64.b64encode(self.reply).decode()}

    mirror = Mirror.__new__(Mirror)
    mirror.client = Client()
    mirror.server_deck = {"theme": {"image": name}, "pages": []}

    async def run():
        assert await mirror.fetch_photo(photos.name_of(PNG + b"elsewhere")) is None and not asked
        mirror.client.reply = PNG + b"swapped"
        assert await mirror.fetch_photo(name) is None and not photos.find(name)
        mirror.client.reply = data
        assert (await mirror.fetch_photo(name)).read_bytes() == data

    asyncio.run(run())


def test_folder():
    from PIL import Image

    root = Path(tempfile.mkdtemp()).resolve()
    (root / "trip" / "day 2").mkdir(parents=True)
    (root / ".hidden").mkdir()
    Image.new("RGB", (40, 30), "red").save(root / "a.png")
    Image.merge("RGB", [Image.effect_noise((2600, 2000), 120)] * 3).save(root / "trip" / "day 2" / "big.JPG", quality=100, subsampling=0)
    (root / "trip" / "fake.png").write_bytes(b"not a photo")
    (root / "notes.txt").write_text("x")
    Image.new("RGB", (8, 8)).save(root / ".hidden" / "secret.png")
    assert os.path.getsize(root / "trip" / "day 2" / "big.JPG") > photos.MAX_BYTES
    found = photos.scan(str(root))
    assert [os.path.basename(p) for p in found.values()] == ["a.png", "fake.png", "big.JPG"], found
    assert all(photos.FOLDER_NAME.fullmatch(n) for n in found)
    names = list(found)
    small, fake, big = names
    assert small.endswith(".png") and big.endswith(".jpg")
    cfg = {"pages": [{"widgets": [{"type": "gallery", "source": "folder", "folder": str(root)}, {"type": "gallery", "folder": "/elsewhere"}]}]}
    roots = photos.folders(cfg)
    assert roots == {str(root)}
    empty = {"type": "gallery", "source": "folder", "folder": tempfile.mkdtemp()}
    shown = [asyncio.run(photos.in_folders.shown(w)) for w in (*cfg["pages"][0]["widgets"], empty, None)]
    assert shown == [names, None, [], None], "an empty folder is not a gallery without a folder"
    assert photos.folder_file(small, roots) == root / "a.png"
    assert photos.folder_file(fake, roots) is None, "a file whose bytes are not what its name says is never sent"
    shrunk = photos.folder_file(big, roots)
    assert shrunk.parent == photos.CACHE and shrunk.stat().st_size <= photos.MAX_BYTES
    assert max(Image.open(shrunk).size) == 2600, "a photo too heavy keeps its size when a lower quality is enough"
    assert photos.cached(big) == shrunk
    for forged in (big.upper(), "../" + big, small[:-4] + ".svg", names[0][:24] + ".png"):
        assert photos.folder_file(forged, roots) is None, forged
    assert photos.folder_file(small, {"/elsewhere"}) is None
    sent = (root / "a.png").read_bytes()
    assert photos.keep("f" * 32 + ".png", sent) and photos.keep("e" * 32 + ".jpg", sent) is None
    assert photos.keep("d" * 32 + ".png", sent + b"0" * photos.MAX_BYTES) is None
    Image.effect_noise((1800, 1000), 90).convert("RGB").save(root / "trip" / "disguised.jpg", format="BMP")
    bomb = Path(tempfile.mkdtemp()).resolve() / "bomb.png"
    Image.new("L", (8000, 7000)).save(bomb)
    assert photos.shrink(bomb) is None and photos.shrink(root / "trip" / "disguised.jpg") is None
    photos.in_folders._scans.clear()
    disguised = next(n for n, p in photos.scan(str(root)).items() if p.endswith("disguised.jpg"))
    assert photos.folder_file(disguised, roots) is None, "only JPEG, PNG, GIF and WebP are decoded"
    outside = Path(tempfile.mkdtemp()).resolve()
    Image.new("RGB", (9, 9), "blue").save(outside / "private.png")
    try:
        if os.name == "nt":
            import _winapi

            _winapi.CreateJunction(str(outside), str(root / "link"))
        else:
            os.symlink(outside, root / "link")
    except OSError:
        print("skipped: no junction or symlink here")
    else:
        photos.in_folders._scans.clear()
        escaped = [n for n, p in photos.scan(str(root)).items() if p.endswith("private.png")]
        assert all(photos.folder_file(n, roots) is None for n in escaped), "a link must not lead out of the folder"
        os.rmdir(root / "link") if os.name == "nt" else os.unlink(root / "link")
    listing = photos.browse(str(root))
    assert listing["photos"] == 1 and [f["name"] for f in listing["folders"]] == ["trip"]
    assert photos.browse("")["folders"]
    for bad in ("relative/path", str(root / "a.png")):
        try:
            photos.browse(bad)
            raise AssertionError(bad)
        except ValueError:
            pass


def test_folder_photo_type():
    from types import SimpleNamespace

    from dashhub.routes import images

    root = Path(tempfile.mkdtemp()).resolve()
    (root / "IMG_1.JPG").write_bytes(b"\xff\xd8\xff\xe0" + b"j" * 40)
    cfg = {"pages": [{"widgets": [{"type": "gallery", "source": "folder", "folder": str(root)}]}]}
    name = next(iter(photos.scan(str(root))))
    req = SimpleNamespace(match_info={"name": name}, query={}, app={"host": SimpleNamespace(deck=cfg, mirror=None)})
    assert asyncio.run(images.photo(req)).headers["Content-Type"] == "image/jpeg", "a file named .JPG or .jpeg is sent as its checked type"


def test_sized_copy():
    from io import BytesIO
    from types import SimpleNamespace

    from dashhub.routes import images
    from PIL import Image, ImageCms

    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    picture = Image.linear_gradient("L").resize((2400, 1800)).convert("RGB")
    picture.paste("red", (0, 0, 2400, 300))
    turned = Image.Exif()
    turned[0x0112] = 6

    def stored(image, form, **options):
        out = BytesIO()
        image.save(out, form, **options)
        return photos.store(out.getvalue())

    def sent(name, **query):
        req = SimpleNamespace(match_info={"name": name}, query=query, app={"host": SimpleNamespace(deck={}, mirror=None)})
        reply = asyncio.run(images.photo(req))
        assert reply.headers["Content-Type"] == photos.TYPES[photos.kind(reply._path.read_bytes())], "the type is the one of the bytes sent"
        return reply._path

    photo = stored(picture, "JPEG", exif=turned, icc_profile=profile)
    copy = sent(photo, w="640", h="960")
    small = Image.open(copy)
    assert copy.parent == photos.CACHE and small.size == (720, 960), "a turned photo still covers the box it was asked for"
    assert small.info["icc_profile"] == profile and not small.getexif(), "the colours stay, the place it was taken does not travel"
    assert small.getpixel((700, 480))[0] > 200 > 90 > small.getpixel((700, 480))[1], "the top of a turned photo is on its right"
    os.utime(copy, (1, 1))
    assert sent(photo, w="640", h="960") == copy and copy.stat().st_mtime > 1, "a copy still shown is not pruned"
    several = stored(picture, "MPO", save_all=True, append_images=[Image.new("RGB", (40, 30))])
    assert Image.open(sent(several, w="640", h="320")).size == (640, 480)
    assert sent(stored(picture, "PNG"), w="640", h="320").parent == photos.CACHE
    for odd in ({}, {"w": "640"}, {"w": "641", "h": "320"}, {"w": "0640", "h": "320"}, {"w": "99999", "h": "320"}):
        assert sent(photo, **odd) == photos.FOLDER / photo, odd
    clear = picture.convert("RGBA")
    clear.putalpha(120)
    whole = (photos.FOLDER / photo).read_bytes()
    broken = photos.store(whole[:len(whole) // 2])
    frames = {"save_all": True, "append_images": [picture.transpose(Image.Transpose.ROTATE_180)]}
    for name in (stored(clear, "PNG"), stored(picture, "WEBP", quality=40, **frames), stored(picture.convert("P"), "GIF"), stored(picture.convert("L"), "JPEG"),
                 stored(picture.resize((700, 500)), "JPEG"), broken, photos.store(PNG)):
        assert sent(name, w="640", h="320") == photos.FOLDER / name, "sent as it is"


def test_import_carries_photos():
    from types import SimpleNamespace

    from dashhub.routes.editor import _import_photos

    used, unused = PNG + b"used", PNG + b"unused"
    name, other = photos.name_of(used), photos.name_of(unused)
    forged = "a" * 24 + ".png"
    pushed = []

    async def push(data):
        pushed.append(data)

    body = {"pages": [{"widgets": [{"type": "gallery", "photos": [name, forged]}]}],
            "photos": {name: base64.b64encode(used).decode(), other: base64.b64encode(unused).decode(), forged: base64.b64encode(PNG).decode()}}
    asyncio.run(_import_photos(SimpleNamespace(mirror=SimpleNamespace(push_photo=push)), body, True))
    assert "photos" not in body and photos.find(name) and pushed == [used]
    assert not photos.find(other), "only photos the imported pages use are kept"
    assert not photos.find(forged), "bytes that don't hash to their name are dropped"


def main():
    test_store()
    test_prune()
    test_full()
    test_theme()
    test_fetch_from_server()
    test_folder()
    test_folder_photo_type()
    test_sized_copy()
    test_import_carries_photos()
    print("Photos: all checks passed.")


if __name__ == "__main__":
    main()
