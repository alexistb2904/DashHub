"""Install and resolve the official versioned OCR component; no I/O on app startup."""
import asyncio
import base64
import hashlib
import json
import os
import platform
import re
import stat
import tempfile
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import aiohttp
from yarl import URL

from ..core.paths import BUNDLE, FROZEN

_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_HASH = re.compile(r"[a-f0-9]{64}")
_PUBLIC_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
                 "github-releases.githubusercontent.com"}
_MAX_MANIFEST = 2 * 1024 * 1024
_MAX_ARCHIVE = 384 * 1024 * 1024
_MAX_EXTRACTED = 1024 * 1024 * 1024
_MAX_FILES = 12000
_META = ".dashhub-ocr-manifest.json"
_SIG = ".dashhub-ocr-manifest.sig"
_RESERVED_WIN = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}


class PackError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class OCRPackRequired(PackError):
    def __init__(self):
        super().__init__("ocr_pack_required")


@dataclass(frozen=True)
class Release:
    repo: str
    version: str
    public_key: bytes
    platform: str
    arch: str

    @property
    def stem(self):
        return f"dashhub-ocr-{self.platform}-{self.arch}"

    @property
    def executable(self):
        return "dashhub-ocr.exe" if self.platform == "windows" else "dashhub-ocr"

    @property
    def url(self):
        return URL(f"https://github.com/{self.repo}/releases/download/v{self.version}/")

    def target(self, data):
        return Path(data) / "external-plugins" / "ocr" / self.version / f"{self.platform}-{self.arch}"


def _target():
    os_name = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(platform.system())
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(platform.machine().lower())
    return os_name, arch


@lru_cache(maxsize=1)
def release_config():
    os_name, arch = _target()
    mac_version = platform.mac_ver()[0] if os_name == "macos" else ""
    if not os_name or not arch or (mac_version and int(mac_version.split(".")[0]) < 13):
        return None, "unsupported"
    try:
        if FROZEN:
            data = json.loads((BUNDLE / "vision-release.json").read_text("utf-8"))
        else:
            conf = json.loads((BUNDLE / "apps/desktop/src-tauri/tauri.conf.json").read_text("utf-8"))
            data = {"app_version": conf["version"], "repo": os.getenv("DASHHUB_RELEASES_REPO", "alexistb2904/DashHub"),
                    "public_key": os.getenv("DASHHUB_OCR_PUBLIC_KEY", "")}
        version, repo = data["app_version"], data["repo"]
        key = base64.b64decode(data["public_key"], validate=True)
        if not _VERSION.fullmatch(version) or not _REPO.fullmatch(repo) or any(
                p in (".", "..") for p in repo.split("/")) or len(key) != 32:
            raise ValueError("invalid release config")
    except (OSError, ValueError, TypeError, KeyError):
        return None, "not_configured"
    return Release(repo, version, key, os_name, arch), None


def _parts(name):
    if not isinstance(name, str) or not name or len(name) > 350:
        raise PackError("invalid_archive")
    parts = name.split("/")
    for p in parts:
        if (not p or len(p) > 160 or p in (".", "..") or p.endswith((" ", "."))
                or any(c in '\\<>:"|?*' or ord(c) < 32 or ord(c) == 127 for c in p)
                or p.split(".")[0].upper() in _RESERVED_WIN):
            raise PackError("invalid_archive")
    if parts[0] in (_META, _SIG):
        raise PackError("invalid_archive")
    return parts


def _manifest(release, payload, signature):
    from nacl.exceptions import BadSignatureError
    from nacl.signing import VerifyKey

    try:
        raw = base64.b64decode(signature.strip(), validate=True)
        VerifyKey(release.public_key).verify(payload, raw)
    except (ValueError, BadSignatureError) as exc:
        raise PackError("invalid_signature") from exc
    try:
        doc = json.loads(payload)
        if not isinstance(doc, dict):
            raise ValueError("manifest object expected")
        if (type(doc.get("schema")) is not int or doc["schema"] != 1
                or doc.get("app_version") != release.version or doc.get("platform") != release.platform
                or doc.get("arch") != release.arch or doc.get("archive") != release.stem+".zip"):
            raise PackError("incompatible_pack")
        if not (type(doc.get("size")) is int and 0 < doc["size"] <= _MAX_ARCHIVE
                and isinstance(doc.get("sha256"), str) and _HASH.fullmatch(doc["sha256"])):
            raise ValueError("invalid archive checksum or size")
        files = doc["files"]
        if not isinstance(files, dict) or not 1 <= len(files) <= _MAX_FILES or release.executable not in files:
            raise ValueError("missing executable/files")
        names = set()
        for name, digest in files.items():
            _parts(name)
            folded = name.casefold()
            if folded in names or not isinstance(digest, str) or not _HASH.fullmatch(digest):
                raise ValueError("duplicate or invalid file")
            names.add(folded)
    except (ValueError, KeyError, TypeError) as exc:
        raise PackError("invalid_manifest") from exc
    return doc


def _regular(path):
    if path.is_symlink():
        raise PackError("damaged_installation")
    s = path.stat()
    if getattr(s, "st_file_attributes", 0) & 0x400 or not stat.S_ISREG(s.st_mode):
        raise PackError("damaged_installation")
    return s


def _small_file(path, limit):
    if _regular(path).st_size > limit:
        raise PackError("damaged_installation")
    with path.open("rb") as f:
        out = f.read(limit+1)
    if len(out) > limit:
        raise PackError("damaged_installation")
    return out


def _check_path(path):
    if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400:
        raise PackError("damaged_installation")


def _hash_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _verify_tree(release, folder):
    try:
        _check_path(folder)
        payload = _small_file(folder / _META, _MAX_MANIFEST)
        signature = _small_file(folder / _SIG, 512)
        files = _manifest(release, payload, signature)["files"]
        seen = set()
        for root, dirs, names in os.walk(folder):
            for d in dirs:
                _check_path(Path(root) / d)
            for name in names:
                path = Path(root) / name
                rel = path.relative_to(folder).as_posix()
                if rel in (_META, _SIG):
                    continue
                if rel not in files:
                    raise PackError("damaged_installation")
                _regular(path)
                if _hash_file(path) != files[rel]:
                    raise PackError("damaged_installation")
                seen.add(rel)
        if seen != files.keys():
            raise PackError("damaged_installation")
    except (OSError, PackError) as exc:
        raise OCRPackRequired() from exc


def ocr_command(data):
    """Call only when starting the worker, never during frame processing."""
    release, _ = release_config()
    if release is None:
        raise OCRPackRequired()
    folder = release.target(data)
    _verify_tree(release, folder)
    return [str((folder / release.executable).absolute())]


@asynccontextmanager
async def _response(http, url):
    for _ in range(5):
        if url.scheme != "https" or url.host not in _PUBLIC_HOSTS or url.port != 443 or url.user is not None:
            raise PackError("invalid_download_origin")
        async with http.get(url, allow_redirects=False) as res:
            if res.status in {301, 302, 303, 307, 308}:
                dest = res.headers.get("Location")
                if not dest:
                    raise PackError("download_failed")
                url = url.join(URL(dest))
                continue
            if res.status == 404:
                raise PackError("pack_not_published")
            if res.status != 200:
                raise PackError("download_failed")
            yield res
            return
    raise PackError("download_failed")


async def _read_limited(http, url, limit):
    out = bytearray()
    async with _response(http, url) as res:
        async for chunk in res.content.iter_chunked(64*1024):
            out.extend(chunk)
            if len(out) > limit:
                raise PackError("invalid_manifest")
    return bytes(out)


async def remote_metadata(http, release):
    name = release.stem + ".json"
    manifest, signature = await asyncio.gather(
        _read_limited(http, release.url / name, _MAX_MANIFEST),
        _read_limited(http, release.url / (name+".sig"), 512),
    )
    return _manifest(release, manifest, signature), manifest, signature


def _install_archive(archive, stage, target, doc, payload, signature):
    import zipfile

    files = doc["files"]
    total = 0
    seen = set()
    try:
        with zipfile.ZipFile(archive) as z:
            entries = z.infolist()
            if len(entries) != len(files):
                raise PackError("invalid_archive")
            for item in entries:
                name = item.filename
                _parts(name)
                mode = (item.external_attr >> 16) & 0xFFFF
                if (name not in files or name in seen or item.is_dir()
                        or stat.S_IFMT(mode) not in (0, stat.S_IFREG)):
                    raise PackError("invalid_archive")
                seen.add(name)
                total += item.file_size
                if total > _MAX_EXTRACTED:
                    raise PackError("invalid_archive")
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                hashed = hashlib.sha256()
                count = 0
                with z.open(item) as src, path.open("xb") as dst:
                    while chunk := src.read(256*1024):
                        count += len(chunk)
                        if count > item.file_size:
                            raise PackError("invalid_archive")
                        hashed.update(chunk)
                        dst.write(chunk)
                if count != item.file_size or hashed.hexdigest() != files[name]:
                    raise PackError("invalid_archive")
                if os.name != "nt":
                    path.chmod(0o700 if mode & 0o111 or name == "dashhub-ocr" else 0o600)
        (stage / _META).write_bytes(payload)
        (stage / _SIG).write_bytes(signature)
        backup = stage.parent / "previous"
        if target.exists() or target.is_symlink():
            os.replace(target, backup)
        try:
            os.replace(stage, target)
        except OSError:
            if backup.exists() or backup.is_symlink():
                os.replace(backup, target)
            raise
    except (ValueError, zipfile.BadZipFile, NotImplementedError) as exc:
        raise PackError("invalid_archive") from exc


class OCRInstall:
    def __init__(self, data):
        self.data = Path(data)
        self.release, self.reason = release_config()
        self.task = None
        self.error = None
        self.size = None
        self.downloaded = 0
        self._selected = None
        self._checked = None
        self._check_lock = asyncio.Lock()
        self._damaged = False

    @staticmethod
    def http():
        return aiohttp.ClientSession(trust_env=True, auto_decompress=False, headers={"Accept-Encoding": "identity"},
            timeout=aiohttp.ClientTimeout(total=600, connect=15, sock_read=30))

    def status(self):
        if not self.release:
            os_name, arch = _target()
            return {"status": self.reason, "version": None, "platform": os_name, "arch": arch}
        target = self.release.target(self.data)
        present = (target / self.release.executable).is_file() and (target / _META).is_file() and (target / _SIG).is_file()
        status = "installing" if self.task and not self.task.done() else ("installed" if present and not self._damaged else "missing")
        return {"status": status, "version": self.release.version, "platform": self.release.platform,
                "arch": self.release.arch, "size": self.size, "downloaded": self.downloaded, "error": self.error}

    async def check(self):
        local = self.status()
        if local["status"] not in ("missing", "installed"):
            return local
        if local["status"] == "installed":
            try:
                await asyncio.to_thread(_verify_tree, self.release, self.release.target(self.data))
                return local
            except OCRPackRequired:
                self.error = "damaged_installation"
                self._damaged = True
        async with self._check_lock:
            now = asyncio.get_running_loop().time()
            if self._checked is not None and now - self._checked < 30:
                if self._selected is not None:
                    return {**self.status(), "status": "available", "size": self._selected[0]["size"]}
                return {**self.status(), "status": "unavailable"}
            try:
                async with self.http() as http:
                    self._selected = await remote_metadata(http, self.release)
                self.size = self._selected[0]["size"]
                self.error = None
                return {**self.status(), "status": "available"}
            except PackError as e:
                self._selected = None
                self.error = e.code
            except (aiohttp.ClientError, TimeoutError, ValueError):
                self._selected = None
                self.error = "download_failed"
            finally:
                self._checked = now
            return {**self.status(), "status": "unavailable"}

    def begin(self):
        if not self.release:
            return self.status()
        if self.task and not self.task.done():
            return self.status()
        self.error, self.downloaded = None, 0
        self.task = asyncio.create_task(self._run())
        return self.status()

    async def _run(self):
        release = self.release
        target = release.target(self.data)
        try:
            if target.is_dir():
                try:
                    await asyncio.to_thread(_verify_tree, release, target)
                    self._damaged = False
                    return
                except OCRPackRequired:
                    self._damaged = True
            async with self.http() as http:
                info = self._selected
                if info is None:
                    info = await remote_metadata(http, release)
                doc, payload, signature = info
                self.size = doc["size"]
                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(prefix=".install-", dir=target.parent) as temp:
                    archive, stage = Path(temp)/"archive.zip", Path(temp)/"stage"
                    stage.mkdir()
                    digest = hashlib.sha256()
                    with archive.open("xb") as dst:
                        async with _response(http, release.url / doc["archive"]) as res:
                            if res.content_length is not None and res.content_length != self.size:
                                raise PackError("invalid_archive")
                            async for chunk in res.content.iter_chunked(256*1024):
                                self.downloaded += len(chunk)
                                if self.downloaded > self.size:
                                    raise PackError("invalid_archive")
                                digest.update(chunk)
                                dst.write(chunk)
                    if self.downloaded != self.size or digest.hexdigest() != doc["sha256"]:
                        raise PackError("invalid_archive")
                    extraction = asyncio.create_task(asyncio.to_thread(
                        _install_archive, archive, stage, target, doc, payload, signature))
                    try:
                        await asyncio.shield(extraction)
                        self._damaged = False
                    except asyncio.CancelledError:
                        with suppress(Exception):
                            await extraction
                        raise
        except PackError as e:
            self.error = e.code
        except (aiohttp.ClientError, TimeoutError):
            self.error = "download_failed"
        except OSError:
            self.error = "install_failed"
        except ValueError:
            self.error = "invalid_archive"

    async def close(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
