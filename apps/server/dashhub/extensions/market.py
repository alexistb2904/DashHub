import io
import json
import os
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from ..dashboard import tiles
from ..core.paths import BUNDLE, USER_PLUGINS, bundled, read_json

# shortcut: placeholder domain, set the real marketplace address before the release that ships this.
MARKET = os.environ.get("DASHHUB_MARKET", "https://dashhub.alexistb.com").rstrip("/")
SLUG = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
TAG = re.compile(r"^[A-Za-z0-9._\-/+]{1,100}$")
HOSTS = {"codeload.github.com", "gitlab.com", "github.com"}
MAX_ZIP = 20_000_000
MAX_FILES = 2000
MAX_UNPACKED = 80_000_000
RELEASE = ".dashhub-release.json"
SHARE_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


class Refused(Exception):
    pass


def app_version(updates_state):
    # A server's "current" is its own release number, extensions are matched against the engine's.
    current = updates_state.get("current") if isinstance(updates_state, dict) and not updates_state.get("server") else None
    if current:
        return str(current)
    return str(read_json(BUNDLE / "apps" / "desktop" / "src-tauri" / "tauri.conf.json", {}).get("version") or "")


def check_slug(slug):
    if not isinstance(slug, str) or not SLUG.fullmatch(slug):
        raise Refused("bad_name")
    if bundled(slug).exists():
        raise Refused("builtin")
    return slug


def unpack(data, slug=None):
    import zipfile

    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Refused("bad_archive") from None
    entries = [i for i in archive.infolist() if not i.is_dir()]
    if not entries or len(entries) > MAX_FILES or sum(i.file_size for i in entries) > MAX_UNPACKED:
        raise Refused("bad_archive")
    paths = [PurePosixPath(i.filename.replace("\\", "/")) for i in entries]
    if any(p.is_absolute() or ".." in p.parts or ":" in p.parts[0] for p in paths):
        raise Refused("bad_archive")
    tops = {p.parts[0] for p in paths}
    if len(tops) != 1 or any(len(p.parts) < 2 for p in paths):
        raise Refused("bad_archive")
    files = {str(PurePosixPath(*p.parts[1:])): archive.read(i) for p, i in zip(paths, entries)}
    if "plugin.py" not in files or "dashhub.json" not in files:
        raise Refused("not_an_extension")
    try:
        manifest = json.loads(files["dashhub.json"])
    except ValueError:
        raise Refused("not_an_extension") from None
    if not isinstance(manifest, dict):
        raise Refused("not_an_extension")
    if slug is None:
        check_slug(manifest.get("id"))
    elif manifest.get("id") != slug:
        raise Refused("wrong_id")
    return files


def installed_tag(folder):
    record = read_json(folder / RELEASE, {})
    tag = record.get("tag") if isinstance(record, dict) else None
    return tag if isinstance(tag, str) and TAG.match(tag) else None


def installed_tags(root=USER_PLUGINS):
    folders = sorted(root.iterdir()) if root.exists() else ()
    return {f.name: tag for f in folders if SLUG.match(f.name) and (tag := installed_tag(f))}


def install(files, slug, root=USER_PLUGINS, tag=None):
    if tag:
        files = {**files, RELEASE: json.dumps({"tag": tag}).encode()}
    root.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=f".{slug}-", dir=root))
    try:
        for name, content in files.items():
            target = temp / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        final, old = root / slug, root / f".{slug}-old"
        shutil.rmtree(old, ignore_errors=True)
        replaced = final.exists()
        if replaced:
            final.rename(old)
        try:
            temp.rename(final)
        except OSError:
            if replaced:
                old.rename(final)
            raise
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(temp, ignore_errors=True)


# ---- Widgets and themes added from the market's shares: each keeps {"share": {"slug", "revision"}}.

def _origin(item):
    share = item.get("share") if isinstance(item, dict) else None
    slug, revision = (share.get("slug"), share.get("revision")) if isinstance(share, dict) else (None, None)
    ok = isinstance(slug, str) and SHARE_SLUG.fullmatch(slug) and type(revision) is int and revision > 0
    return (slug, revision) if ok else None


def _shared(cfg):
    themes = cfg.get("themes") if isinstance(cfg, dict) else None
    for kind, items in (("widget", tiles.every(cfg)), ("theme", themes if isinstance(themes, list) else ())):
        for item in items:
            origin = _origin(item)
            if origin and isinstance(item.get("id"), str):
                yield kind, item["id"], *origin


def share_origins(cfg):
    lowest = {}
    for _, _, slug, revision in _shared(cfg):
        lowest[slug] = min(revision, lowest.get(slug, revision))
    return lowest


def share_updates(cfg, found):
    out = []
    for u in found:
        targets = [iid for kind, iid, slug, revision in _shared(cfg) if kind == u["kind"] and slug == u["slug"] and revision < u["to"]]
        if targets:
            out.append({**u, "targets": targets})
    return out
