"""The photos and the videos of the folders of this machine that widgets show, subfolders included."""
import asyncio
import hashlib
import os
import threading
import time
from pathlib import Path

from ..dashboard import tiles

MAX_FOLDER, MAX_VISITS, SCAN_SECONDS = 3000, 50_000, 60


class FolderFiles:
    """The files of one type of widget. They get names of 32 hex digits, made from the file's place, size and time, so a
    changed file gets a new name. `exts` gives the type of a file by its extension, `name` the extension it is sent with."""

    def __init__(self, widget, exts, name):
        self.widget, self.exts, self.name = widget, exts, name
        self._scans, self._scanning = {}, threading.Lock()

    def of(self, cfg):
        out = set()
        for w in tiles.every(cfg):
            folder = w.get("folder") if w.get("type") == self.widget and w.get("source") == "folder" else None
            if isinstance(folder, str) and folder.strip():
                out.add(folder.strip())
        return out

    def scan(self, folder):
        """{name: path} of the files in a folder and its subfolders, in folder order. Blocking: call it in a thread."""
        root = os.path.realpath(os.path.expanduser(folder))
        with self._scanning:
            hit = self._scans.get(root)
            if hit and time.monotonic() - hit[0] < SCAN_SECONDS:
                return hit[1]
            found = self._walk(root)
            self._scans[root] = (time.monotonic(), found)
            return found

    def _walk(self, root):
        found, visits = {}, 0
        for top, dirs, files in os.walk(root):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=str.lower)
            visits += len(files) + len(dirs)
            for file in sorted(files, key=str.lower):
                ext = self.exts.get(os.path.splitext(file)[1].lower())
                if not ext or file.startswith("."):
                    continue
                path = os.path.join(top, file)
                try:
                    info = os.stat(path)
                except OSError:
                    continue
                if not info.st_size or not os.path.isfile(path):
                    continue
                mark = f"{root}\0{os.path.relpath(path, root)}\0{info.st_size}\0{info.st_mtime_ns}"
                found[f"{hashlib.sha256(os.fsencode(mark)).hexdigest()[:32]}.{self.name(ext, info.st_size)}"] = path
                if len(found) >= MAX_FOLDER:
                    break
            if len(found) >= MAX_FOLDER or visits >= MAX_VISITS:
                break
        return found

    async def shown(self, widget):
        """The names of the files in the folder of this widget, None when it shows no folder."""
        roots = self.of({"pages": [{"widgets": [widget]}]}) if widget else None
        return list(await asyncio.to_thread(self.scan, roots.pop())) if roots else None

    def path(self, name, roots):
        """The file these folders hold under this name, None when none does. Blocking: call it in a thread."""
        for root in roots:
            path = self.scan(root).get(name)
            if path is None:
                continue
            real = os.path.realpath(os.path.expanduser(root))
            # A link or junction in the folder must not lead to a file outside it.
            try:
                inside = os.path.commonpath([os.path.realpath(path), real]) == real
            except ValueError:
                inside = False
            return Path(path) if inside else None
        return None
