"""Native bundle smoke test, no real device actions or production settings."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
exe = ROOT / "apps/desktop/src-tauri/resources/server" / ("dashhub-server.exe" if sys.platform == "win32" else "dashhub-server")
assert exe.is_file(), exe
assert any(exe.parent.rglob("_cffi_backend*")), "OCR signature verifier needs its frozen CFFI backend"
for bundled in exe.parent.rglob("*"):
    name = bundled.relative_to(exe.parent).as_posix().lower()
    parts = name.replace("/", ".").split(".")
    assert not (name.endswith(".onnx") or {"cv2", "onnxruntime", "rapidocr_onnxruntime", "numpy"}.intersection(parts)
                or "opencv" in name or "onnxruntime" in name or "engines/ocr/" in name or "external-plugins/" in name or "dashhub-ocr" in name), f"Unexpected OCR payload: {name}"
assert (exe.parent / "_internal/dashhub/assets/tinyasr/tinyasr-relaxed.wasm").is_file(), "Missing dictation engine"
assert (exe.parent / "_internal" / "vision-release.json").is_file(), "Missing bundled OCR trust configuration"
clip = exe.parent / "_internal/plugins/clips/native" / ("dashhub-clip.exe" if sys.platform == "win32" else "dashhub-clip")
assert clip.is_file() == (sys.platform in ("win32", "darwin")), f"The clip engine belongs to the Windows and macOS bundles only: {clip}"
if clip.is_file():
    # A build server may have no screen to list: an answer in JSON shows that the program loads there.
    json.loads(subprocess.run([clip, "list"], capture_output=True, encoding="utf-8", timeout=60).stdout)
for listed, library in (("python", "zeroconf"), ("web", "preact"), ("desktop", "tauri"), *([("clips", "serde_json")] if clip.is_file() else [])):
    assert library in (exe.parent / "licenses" / f"{listed}.txt").read_text("utf-8"), f"Missing license of {library}"
with tempfile.TemporaryDirectory(prefix="dashhub-bundle-") as data:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    folder = Path(data)
    # No external device is contacted; native media and account usage remain opt-in.
    (folder / "settings.json").write_text(json.dumps({
        "port": port, "pc_ip": "127.0.0.1", "hub_ip": "", "casts": [],
        "onboarded": True, "autostart": False, "language": "en", "opted": []
    }), encoding="utf-8")
    for slug, source in (
        # The remotes, MIDI and Tapo lights load their libraries when they are first used, so a missing part would only show then.
        ("parser_check", "from html.parser import HTMLParser\nimport androidtvremote2, broadlink, pyatv, rtmidi, wasmtime\nfrom cryptography.hazmat.primitives import padding\nfrom dashhub.api import Plugin\n"
         "class ParserCheck(Plugin):\n    id = 'parser_check'\n"),
        ("broken_check", "raise ImportError('test dependency is unavailable')\n"),
    ):
        extension = folder / "extensions" / slug
        extension.mkdir(parents=True)
        (extension / "plugin.py").write_text(source, encoding="utf-8")
    home = folder / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        env.pop(name, None)
    base = f"http://127.0.0.1:{port}"
    with (folder / "stdout.txt").open("w+", encoding="utf-8") as output:
        server = subprocess.Popen([str(exe), "--managed", "--data", data], stdin=subprocess.PIPE,
                                  stdout=output, stderr=subprocess.STDOUT, text=True, env=env)
        try:
            for _ in range(90):
                if server.poll() is not None:
                    raise RuntimeError(f"server exited with {server.returncode}")
                try:
                    with urlopen(base + "/api/ping", timeout=1) as response:
                        if response.read() == b"ok":
                            break
                except OSError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("Bundled server never became ready")
            with urlopen(base + "/api/manifest", timeout=10) as response:
                manifest = json.load(response)
            plugins = {p["id"]: p for p in manifest["plugins"]}
            assert {"windows", "keyboard", "mouse", "system", "clipboard", "agents", "media", "notifications", "battery", "discord"} <= plugins.keys()
            if sys.platform == "win32":
                assert "hwinfo" in plugins and not plugins["hwinfo"]["enabled"], "Bundled Windows sensors are optional"
            else:
                assert "hwinfo" not in plugins
            assert manifest["access"] == "admin"
            assert "windows.app" in {a["id"] for a in plugins["windows"]["actions"]}
            assert plugins["parser_check"]["enabled"] and plugins["parser_check"]["removable"]
            assert plugins["broken_check"]["load_error"] == "test dependency is unavailable"
            assert not plugins["weather"]["removable"]
            with urlopen(base + "/api/admin/logs", timeout=5) as response:
                assert response.headers["Cache-Control"] == "no-store"
                failed = re.findall(r"Extension (\S+) failed to load", json.load(response)["content"])
                # Voicemeeter, Sonar and Wallpaper Engine refuse to load on the systems they do not support.
                refused = {"win32": set(), "darwin": {"sonar", "voicemeeter", "wallpaperengine"}}.get(sys.platform, {"voicemeeter"})
                assert set(failed) == {"broken_check"} | refused, f"Bundled extensions that do not load: {failed}"
            try:
                urlopen(Request(base + "/api/admin/plugin/weather", method="DELETE"), timeout=5)
            except HTTPError as error:
                assert error.code == 403
            else:
                raise AssertionError("A bundled extension must not be removable")
            for slug in ("parser_check", "broken_check"):
                with urlopen(Request(base + f"/api/admin/plugin/{slug}", method="DELETE"), timeout=5) as response:
                    assert json.load(response)["ok"]
                assert not (folder / "extensions" / slug).exists()
            with urlopen(base + "/api/manifest", timeout=5) as response:
                assert not {"parser_check", "broken_check"} & {p["id"] for p in json.load(response)["plugins"]}
            for route in ("/", "/edit", "/setup"):
                with urlopen(base + route, timeout=5) as response:
                    assert response.status == 200 and b"<html" in response.read().lower()
            with urlopen(base + "/api/admin/macos/permissions", timeout=5) as response:
                assert json.load(response)["macos"] == (sys.platform == "darwin")
            assert not (folder / "vision").exists(), "idle startup must not download OCR models"
            server.stdin.write("quit\n")
            server.stdin.flush()
            assert server.wait(timeout=20) == 0
            print("Bundled server: startup, manifest, UI, permissions route and quit ok")
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
            output.seek(0)
            print(output.read())
            log = folder / "dashhub.log"
            if log.exists():
                print(log.read_text(encoding="utf-8", errors="replace")[-12000:])
