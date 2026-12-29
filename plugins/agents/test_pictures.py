import base64
import io
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
from PIL import Image  # noqa: E402

from agents import conversation, pictures  # noqa: E402

work = Path(tempfile.mkdtemp())


def png(size=(900, 600), color="red"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


RED, BLUE = png(), png((40, 40), "blue")
(work / "out").mkdir()
(work / "out" / "shot one.png").write_bytes(RED)
(work / "blue.png").write_bytes(BLUE)
(work / "fake.png").write_text("secret")
image = lambda data: {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(data).decode()}}


def row(role, *content, **more):
    return json.dumps({"type": role, "cwd": str(work), "message": {"role": role, "content": list(content)}, **more}, ensure_ascii=False)


def said(text):
    return row("assistant", {"type": "text", "text": text})


talk = work / "talk.jsonl"
talk.write_bytes(("\n".join([
    row("user", {"type": "text", "text": "Regarde ça, é"}, image(BLUE)),
    row("assistant", {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": str(work / "blue.png")}}),
    row("user", {"type": "tool_result", "tool_use_id": "t1", "content": [image(RED)]}),
    row("assistant", {"type": "tool_use", "id": "t2", "name": "SendUserFile", "input": {"files": ["blue.png", "notes.txt"], "caption": "Voilà"}}),
    said("See [the shot](<out/shot one.png>), `blue.png`, `gone.png`, https://x.y/a.png, `//host/share/a.png` and `\\\\host\\share\\b.png`"),
    said("`fake.png`"),
    row("user", image(BLUE)),
]) + "\n").encode())

messages, _ = conversation.read(str(talk), "", True)
assert [(m["role"], [p["name"] for p in m.get("pictures", [])]) for m in messages] == [
    ("user", [""]), ("actions", ["Reads blue.png"]), ("assistant", ["blue.png"]), ("assistant", ["shot one.png", "blue.png"]),
    ("assistant", ["fake.png"]), ("user", [""])], messages
assert messages[2]["text"] == "Voilà"
load = lambda ref, **more: pictures.load(str(talk), ref, "", **{"local": True, **more})
refs = [p["ref"] for m in messages for p in m.get("pictures", [])]
assert [found and found[0] for found in map(load, refs)] == [BLUE, RED, BLUE, RED, BLUE, None, BLUE], "a file that is not a picture is never served"
small, kind = load(refs[1], small=True)
assert kind == "image/webp" and max(Image.open(io.BytesIO(small)).size) == 480
assert load(refs[0], small=True) == (BLUE, "image/png")
for bad in ("", "x", "1.0", "0.9", "999999999.0", "../a.0", "0.-1"):
    assert load(bad) is None, bad
assert load(refs[2], local=False) is None and load(refs[1], local=False)[0] == RED, "in WSL only what the conversation holds"
apart = conversation.read(str(talk), "", True, False)[0]
assert [p["ref"] for m in apart for p in m.get("pictures", [])] == [refs[0], refs[1], refs[-1]]

conversation.MAX_BYTES = 700
tail, cut = conversation.read(str(talk), "", True)
found = [p["ref"] for m in tail for p in m.get("pictures", [])]
assert cut and len(found) > 1 and all(ref in refs for ref in found), "a long conversation is read from its end, and its pictures stay the same"

codex = work / "codex.jsonl"
url = "data:image/png;base64," + base64.b64encode(BLUE).decode()
item = lambda **payload: json.dumps({"type": "response_item", "payload": payload})
codex.write_text("\n".join([
    item(type="message", role="user", content=[{"type": "input_text", "text": "Look"}, {"type": "input_image", "image_url": url}]),
    item(type="function_call", name="view_image", arguments=json.dumps({"path": "blue.png"}), call_id="c1"),
    item(type="function_call_output", call_id="c1", output=[{"type": "input_image", "image_url": url}]),
]) + "\n", "utf-8")
conversation.MAX_BYTES = 6 << 20
messages, _ = conversation.read(str(codex), str(work), True)
assert [len(m.get("pictures", [])) for m in messages] == [1, 1], messages
assert all(pictures.load(str(codex), p["ref"], "", True)[0] == BLUE for m in messages for p in m["pictures"])
print("pictures ok")
