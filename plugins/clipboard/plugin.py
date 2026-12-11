import asyncio
import contextlib
import io
import os
import struct
import subprocess
import sys
import time
from pathlib import Path


from dashhub.api import Plugin, action, field
from dashhub.logic import render
from dashhub.xdg import clean_env, which

if sys.platform == "win32":
    import pywintypes
    import win32clipboard as wc

PREVIEW = 40
PRIVATE = ("preview", "vars")
WIN = {1: "text", 7: "text", 13: "text", 2: "image", 8: "image", 17: "image", 15: "files"}
TEXT = ("text/plain;charset=utf-8", "UTF8_STRING", "text/plain", "STRING", "TEXT")
FILES = ("text/uri-list", "x-special/gnome-copied-files")


class Unsupported(Exception):
    pass


def kind(formats):
    found = {WIN.get(f) if isinstance(f, int) else "files" if f in FILES else "text" if f in TEXT
             else "image" if f.startswith("image/") else None for f in formats}
    return next((k for k in ("files", "text", "image") if k in found), "other" if formats else "empty")


def _path(text):
    text = str(text).strip().strip('"')
    if not text or not Path(text).expanduser().exists():
        raise FileNotFoundError
    return str(Path(text).expanduser().resolve())


def _image(path, fmt):
    from PIL import Image

    buf = io.BytesIO()
    with Image.open(path) as img:
        img.convert("RGB" if fmt == "BMP" else "RGBA").save(buf, fmt)
    return buf.getvalue()


# ---- Windows ----

class Windows:
    @contextlib.contextmanager
    def _open(self):
        for attempt in range(20):
            try:
                wc.OpenClipboard()
                break
            except pywintypes.error:
                if attempt == 19:
                    raise
                time.sleep(0.05)
        try:
            yield
        finally:
            wc.CloseClipboard()

    def seq(self):
        return wc.GetClipboardSequenceNumber()

    def formats(self):
        with self._open():
            out, f = [], wc.EnumClipboardFormats(0)
            while f:
                out.append(f)
                f = wc.EnumClipboardFormats(f)
            return out

    def text(self):
        with self._open():
            return wc.GetClipboardData(wc.CF_UNICODETEXT) if wc.IsClipboardFormatAvailable(wc.CF_UNICODETEXT) else None

    def files(self):
        with self._open():
            return list(wc.GetClipboardData(wc.CF_HDROP)) if wc.IsClipboardFormatAvailable(wc.CF_HDROP) else []

    def _set(self, fmt=None, data=None):
        with self._open():
            wc.EmptyClipboard()
            if fmt:
                wc.SetClipboardData(fmt, data)

    def set_text(self, text):
        self._set(wc.CF_UNICODETEXT, text)

    def clear(self):
        self._set()

    def set_image(self, path):
        self._set(wc.CF_DIB, _image(path, "BMP")[14:])

    def set_files(self, paths):
        # DROPFILES header: offset of the list, drop point, non-client flag, wide chars
        self._set(wc.CF_HDROP, struct.pack("IiiII", 20, 0, 0, 0, 1) + ("\0".join(paths) + "\0\0").encode("utf-16-le"))


# ---- Linux ----

X = ["xclip", "-selection", "clipboard"]
TOOLS = {
    "wl-copy": dict(env="WAYLAND_DISPLAY", put=["wl-copy", "--type"], get=["wl-paste", "--no-newline", "--type"],
                    list=["wl-paste", "--list-types"], text=["wl-copy", "--type", TEXT[0]], clear=["wl-copy", "--clear"]),
    "xclip": dict(env="DISPLAY", put=X + ["-i", "-t"], get=X + ["-o", "-t"], list=X + ["-o", "-t", "TARGETS"],
                  text=X + ["-i"], clear=X + ["-i"]),
}


class Linux:
    def __init__(self):
        self.cmd = next((c for tool, c in TOOLS.items() if os.environ.get(c["env"]) and which(tool)), None)

    def _run(self, name, *args, data=None):
        if not self.cmd:
            raise Unsupported
        # the copy tools leave a server holding inherited pipes, so only reads capture output
        out = subprocess.PIPE if data is None else subprocess.DEVNULL
        done = subprocess.run(self.cmd[name] + list(args), input=data, stdout=out, stderr=subprocess.DEVNULL,
                              env=clean_env(), timeout=5)
        if done.returncode and data is not None:
            raise RuntimeError(name)
        return None if done.returncode else done.stdout

    def _read(self, types, formats):
        mime = next((m for m in types if m in formats), None)
        return self._run("get", mime) if mime else None

    def seq(self):
        # shortcut: hashes the offered types and the text, so two images in a row look alike. Use wl-paste --watch or XFixes if that matters.
        formats = self.formats()
        return hash((tuple(formats), self._read(TEXT, formats)))

    def formats(self):
        return (self._run("list") or b"").decode(errors="replace").split()

    def text(self):
        data = self._read(TEXT, self.formats())
        return None if data is None else data.decode(errors="replace")

    def files(self):
        data = self._read(FILES, self.formats()) or b""
        return [line for line in data.decode(errors="replace").splitlines() if line.startswith("file://")]

    def set_text(self, text):
        self._run("text", data=text.encode())

    def clear(self):
        self._run("clear", data=b"")

    def set_image(self, path):
        self._run("put", "image/png", data=_image(path, "PNG"))

    def set_files(self, paths):
        self._run("put", "text/uri-list", data="\r\n".join(Path(p).as_uri() for p in paths).encode())


# ---- macOS ----

class MacOS:
    """Use the native pasteboard; normalize types to the existing widget contract."""

    def __init__(self):
        import objc
        from AppKit import NSPasteboard, NSPasteboardURLReadingFileURLsOnlyKey
        from Foundation import NSURL, NSData

        self.objc, self.NSURL, self.NSData = objc, NSURL, NSData
        self.board = NSPasteboard
        self.file_urls_only = NSPasteboardURLReadingFileURLsOnlyKey

    def seq(self):
        with self.objc.autorelease_pool():
            return int(self.board.generalPasteboard().changeCount())

    def formats(self):
        with self.objc.autorelease_pool():
            native = set(self.board.generalPasteboard().types() or [])
            formats = []
            if "public.file-url" in native or "NSFilenamesPboardType" in native:
                formats.append(FILES[0])
            if "public.utf8-plain-text" in native or "public.utf16-plain-text" in native:
                formats.append(TEXT[0])
            if native.intersection({"public.png", "public.tiff", "public.jpeg"}):
                formats.append("image/png")
            return formats or (["application/octet-stream"] if native else [])

    def text(self):
        with self.objc.autorelease_pool():
            text = self.board.generalPasteboard().stringForType_("public.utf8-plain-text")
            return str(text) if text is not None else None

    def files(self):
        with self.objc.autorelease_pool():
            urls = self.board.generalPasteboard().readObjectsForClasses_options_([self.NSURL], {self.file_urls_only: True}) or []
            return [str(url.path()) for url in urls if url.isFileURL()]

    def set_text(self, text):
        with self.objc.autorelease_pool():
            board = self.board.generalPasteboard()
            board.clearContents()
            if not board.setString_forType_(text, "public.utf8-plain-text"):
                raise RuntimeError("Unable to write clipboard text")

    def clear(self):
        with self.objc.autorelease_pool():
            self.board.generalPasteboard().clearContents()

    def set_image(self, path):
        data = _image(path, "PNG")
        with self.objc.autorelease_pool():
            board = self.board.generalPasteboard()
            board.clearContents()
            if not board.setData_forType_(self.NSData.dataWithBytes_length_(data, len(data)), "public.png"):
                raise RuntimeError("Unable to write clipboard image")

    def set_files(self, paths):
        with self.objc.autorelease_pool():
            board = self.board.generalPasteboard()
            board.clearContents()
            if not board.writeObjects_([self.NSURL.fileURLWithPath_(path) for path in paths]):
                raise RuntimeError("Unable to write clipboard files")


# ---- Plugin ----

class Clipboard(Plugin):
    id = "clipboard"
    name = "clipboard.name"
    description = "clipboard.description"
    icon = "copy"
    category = "windows"
    interval = 1
    settings = [
        field("watch", "clipboard.watch", kind="bool", default=False, help="clipboard.watch_help"),
        field("expose", "clipboard.expose", kind="bool", default=False, help="clipboard.expose_help"),
    ]

    async def start(self):
        self.backend = Windows() if sys.platform == "win32" else MacOS() if sys.platform == "darwin" else Linux()
        self.info, self.vars, self.seq, self.changed, self.time = {}, {}, None, 0, 0
        self._publish()

    async def configure(self):
        self.seq = None
        if not self.config.get("expose"):
            self.info.pop("preview", None)
        self._publish()

    async def poll(self):
        if not self.config.get("watch"):
            return None
        seq = await self._run(self.backend.seq)
        if seq != self.seq:
            if self.seq is not None:
                self.changed += 1
                self.time = time.time()
            self.seq = seq
            await self._check()

    def redact(self, key, value):
        return {k: v for k, v in value.items() if k not in PRIVATE} if isinstance(value, dict) else value

    async def _run(self, fn):
        # errors are replaced so no clipboard content or path ends up in a message or a log
        try:
            return await asyncio.to_thread(fn)
        except Unsupported:
            raise RuntimeError(self.t("clipboard.unsupported")) from None
        except FileNotFoundError:
            raise RuntimeError(self.t("clipboard.file_not_found")) from None
        except Exception as e:
            raise RuntimeError(self.t("clipboard.not_an_image" if type(e).__name__ == "UnidentifiedImageError" else "clipboard.failed")) from None

    def _info(self):
        b = self.backend
        found, length, count, text = kind(b.formats()), 0, 0, None
        if found == "text":
            text = b.text() or ""
            found, length = ("text" if text else "empty"), len(text)
        elif found == "files":
            count = len(b.files())
        out = {"type": found, "length": length, "count": count}
        if self.config.get("expose") and text:
            out["preview"] = " ".join(text.split())[:PREVIEW]
        return out

    async def _check(self):
        self.info = await self._run(self._info)
        self._publish()

    def _publish(self):
        self.publish({**self.info, "changed": self.changed, "time": self.time, "vars": dict(self.vars)})

    @action("copy", "clipboard.copy_text", icon="copy", short="clipboard.copy_text", fields=[
        field("text", "clipboard.text", kind="textarea", help="clipboard.text_help"),
    ])
    async def copy(self, text=""):
        text = render(text or "", self.host.state)
        await self._run(lambda: self.backend.set_text(text))

    @action("read", "clipboard.read_into_a_variable", icon="download", fields=[
        field("name", "clipboard.variable_name", default="text", help="clipboard.read_help"),
    ])
    async def read(self, name="text"):
        self.vars[(name or "").strip() or "text"] = await self._run(self.backend.text) or ""
        self._publish()

    @action("check", "clipboard.check_what_it_holds", icon="eye")
    async def check(self):
        await self._check()

    @action("clear", "clipboard.clear_the_clipboard", icon="trash", short="clipboard.clear_the_clipboard")
    async def clear(self):
        await self._run(self.backend.clear)

    @action("copy_image", "clipboard.copy_an_image", icon="image", fields=[
        field("path", "clipboard.image_file", help="clipboard.image_file_help"),
    ])
    async def copy_image(self, path=""):
        await self._run(lambda: self.backend.set_image(_path(path)))

    @action("copy_files", "clipboard.copy_files", icon="folder", fields=[
        field("paths", "clipboard.files", kind="list", help="clipboard.files_help"),
    ])
    async def copy_files(self, paths=()):
        paths = [p for p in paths or [] if str(p).strip()]
        if not paths:
            raise ValueError(self.t("clipboard.file_not_found"))
        await self._run(lambda: self.backend.set_files([_path(p) for p in paths]))
