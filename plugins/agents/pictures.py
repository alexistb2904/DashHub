"""The pictures of a conversation: those the agent read, those you sent it, and those its answers name. A screen asks for one by
its place in the transcript, never by a path, so it only ever gets what the conversation already holds."""

import base64
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote

from dashhub.media import photos

MAX_BYTES = 25 << 20
MAX_LINE = 80 << 20
THUMB = 480
PER_MESSAGE = 12
KINDS = ("png", "jpg", "gif", "webp")
EXT = r"\.(?:png|jpe?g|gif|webp)"
NAMED = re.compile(rf"\]\(<?(?P<link>[^()<>\n]+?{EXT})>?(?:\s+\"[^\"\n]*\")?\)|`(?P<code>[^`\n]+?{EXT})`"
                   rf"|(?<![\w/\\.:])(?P<bare>(?:[A-Za-z]:[\\/]|/)[^\s\"'<>|*?`()]+?{EXT})(?![\w.])", re.I)
DATA = re.compile(r"data:image/[\w.+-]+;base64,")


def _file(path, cwd):
    path = str(path)
    if path.lower().startswith("file:"):
        path = unquote(re.sub(r"^file:/*", "" if re.match(r"file:/*[A-Za-z]:", path, re.I) else "/", path, flags=re.I))
    elif "://" in path:
        return None
    full = os.path.join(str(cwd or ""), path)
    # Only looking at \\server\share already signs in to that server.
    if not os.path.isabs(full) or full.replace("\\", "/").startswith("//"):
        return None
    return full


def _embedded(block):
    source = block.get("source") if isinstance(block.get("source"), dict) else {}
    if block.get("type") == "image" and source.get("type") == "base64":
        return source.get("data")
    url = block.get("image_url")
    url = url.get("url") if isinstance(url, dict) else url
    found = DATA.match(url) if isinstance(url, str) else None
    return url[found.end():] if found else None


def _in(content, call=None):
    for block in content if isinstance(content, list) else ():
        if isinstance(block, dict) and isinstance(data := _embedded(block), str):
            yield {"call": call, "data": data}


def _named(text, cwd):
    seen = set()
    for match in NAMED.finditer(str(text)):
        path = _file(match["link"] or match["code"] or match["bare"], cwd)
        if path and os.path.normcase(path) not in seen:
            seen.add(os.path.normcase(path))
            yield {"call": None, "path": path}


def _all(o, cwd):
    """Every picture of one line, always in the same order: its number is what a screen asks for."""
    if o.get("type") == "response_item" and isinstance(p := o.get("payload"), dict):
        output = p.get("output")
        yield from _in(output.get("content") if isinstance(output, dict) else output, p.get("call_id"))
        if p.get("type") == "message" and p.get("role") in ("user", "assistant"):
            yield from _in(p.get("content"))
            if p["role"] == "assistant":
                for block in p.get("content") or []:
                    yield from _named(block.get("text", "") if isinstance(block, dict) else "", cwd)
        return
    message = o.get("message")
    if not isinstance(message, dict) or o.get("isMeta") or o.get("isCompactSummary"):
        return
    cwd = o.get("cwd") if isinstance(o.get("cwd"), str) else cwd
    content = message.get("content")
    yield from _in(content)
    for block in content if isinstance(content, list) else ():
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_result":
            yield from _in(block.get("content"), block.get("tool_use_id"))
        elif block.get("type") == "text" and message.get("role") == "assistant":
            yield from _named(block.get("text", ""), cwd)
        elif block.get("name") == "SendUserFile" and isinstance(block.get("input"), dict):
            files = block["input"].get("files")
            for file in files if isinstance(files, list) else ():
                if re.search(EXT + "$", str(file), re.I) and (path := _file(file, cwd)):
                    yield {"call": block.get("id"), "path": path, "sent": str(block["input"].get("caption") or "")}


def attach(entries, o, at, cwd, local):
    """Adds the pictures of the line at byte `at` to the entries read from it."""
    entries = list(entries)
    shown = 0
    for n, picture in enumerate(_all(o, cwd)):
        path = picture.get("path")
        if shown >= PER_MESSAGE or path and not (local and os.path.isfile(path)):
            continue
        shown += 1
        entry = None
        if "sent" in picture:
            # A file the agent sends is something it says, not one more step.
            i = next((i for i, e in enumerate(entries) if e.get("id") == picture["call"] and e["role"] in ("tool", "assistant")), None)
            entry = entries[i] if i is not None else None
            if entry is None or entry["role"] == "tool":
                entry = {"role": "assistant", "text": picture["sent"][:3000], "id": picture["call"]}
                entries[slice(i, i + 1) if i is not None else slice(len(entries), None)] = [entry]
        elif picture["call"]:
            entry = next((e for e in entries if e.get("id") == picture["call"]), None)
            if entry is None:
                continue
        else:
            entry = next((e for e in reversed(entries) if e["role"] in ("user", "assistant")), None)
            if entry is None:
                role = o["payload"].get("role") if isinstance(o.get("payload"), dict) else o["message"].get("role")
                entry = {"role": "assistant" if role == "assistant" else "user", "text": ""}
                entries.append(entry)
        entry.setdefault("pictures", []).append({"ref": f"{at}.{n}", "name": Path(path).name if path else ""})
    return entries


def _shrunk(data):
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "GIF", "WEBP")) as image:
            if max(image.size) <= THUMB:
                return data
            image.draft("RGB", (THUMB * 2, THUMB * 2))
            image = image.convert("RGBA" if image.mode in ("RGBA", "LA", "PA", "P") else "RGB")
            image.thumbnail((THUMB, THUMB))
            out = io.BytesIO()
            image.save(out, "WEBP", quality=80)
            return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def load(transcript, ref, cwd, local, small=False):
    """(bytes, content type) of a picture, or None when the transcript has no such picture."""
    found = re.fullmatch(r"(\d{1,15})\.(\d{1,4})", str(ref))
    if not found:
        return None
    at, wanted = int(found[1]), int(found[2])
    with open(transcript, "rb") as f:
        if at:
            f.seek(at - 1)
            if f.read(1) != b"\n":
                return None
        line = f.readline(MAX_LINE)
    try:
        o = json.loads(line)
        picture = next((p for n, p in enumerate(_all(o, cwd)) if n == wanted), None) if isinstance(o, dict) else None
        if picture is None:
            return None
        if "path" not in picture:
            data = base64.b64decode(picture["data"])
        elif not local or not os.path.isfile(picture["path"]) or os.path.getsize(picture["path"]) > MAX_BYTES:
            return None
        else:
            data = Path(picture["path"]).read_bytes()
    except ValueError:
        return None
    if photos.kind(data) not in KINDS:
        return None
    if small:
        data = _shrunk(data)
    return (data, photos.TYPES[photos.kind(data)]) if data else None
