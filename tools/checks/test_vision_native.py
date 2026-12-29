"""Vision checks used by native runner jobs; no real release or production key."""
import argparse
import asyncio
import base64
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "apps/server"), str(ROOT / "apps/server/tests/screen_vision")]
STATUS_PATH = "/api/admin/vision/ocr"
HTTP = build_opener(ProxyHandler({}))


def report(text):
    print(text, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(f"- {text}\n")


def keygen(path):
    from nacl.signing import SigningKey

    key = SigningKey.generate()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(bytes(key))
    public = base64.b64encode(bytes(key.verify_key)).decode("ascii")
    if os.environ.get("GITHUB_ENV"):
        with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
            env.write(f"DASHHUB_OCR_PUBLIC_KEY={public}\n")
    else:
        print(public)


def sign(path, assets):
    from nacl.signing import SigningKey

    files = list(assets.glob("dashhub-ocr-*.json"))
    if len(files) != 1:
        raise AssertionError(f"Expected just the native pack manifest: {files}")
    key = SigningKey(path.read_bytes())
    manifest = files[0]
    signature = key.sign(manifest.read_bytes()).signature
    manifest.with_suffix(".json.sig").write_bytes(base64.b64encode(signature))
    path.unlink()


def verify_base_payload(executable):
    assert executable.is_file(), executable
    assert (executable.parent / "_internal" / "vision-release.json").is_file(), "missing OCR trust config"
    assert any(executable.parent.rglob("_cffi_backend*")), "missing Ed25519 CFFI"
    for path in executable.parent.rglob("*"):
        rel = path.relative_to(executable.parent).as_posix().lower()
        parts = rel.replace("/", ".").split(".")
        assert not (rel.endswith(".onnx") or {"cv2", "onnxruntime", "rapidocr_onnxruntime", "numpy"}.intersection(parts)
                    or "opencv" in rel or "onnxruntime" in rel or "engines/ocr/" in rel or "external-plugins/" in rel
                    or "dashhub-ocr" in rel), f"Heavy OCR component in lean base: {rel}"


def request(base, path, *, data=None):
    if data is not None:
        data = json.dumps(data).encode()
    req = Request(base + path, data=data, headers={"Content-Type": "application/json"} if data else {})
    with HTTP.open(req, timeout=5) as response:
        return response.read()


@contextmanager
def server(executable, data, port):
    log = data / "launcher.log"
    home = data / "home"
    home.mkdir(exist_ok=True)
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        env.pop(name, None)
    with log.open("wb") as output:
        child = subprocess.Popen([str(executable), "--managed", "--data", str(data)],
                                 stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT, env=env)
        try:
            base = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline and child.poll() is None:
                try:
                    if request(base, "/api/ping") == b"ok":
                        break
                except (URLError, OSError):
                    pass
                time.sleep(.2)
            else:
                raise RuntimeError(f"Packaged server never became ready (exit {child.poll()})")
            yield base
            child.communicate(input=b"quit\n", timeout=20)
            assert child.returncode == 0, f"server shutdown exited {child.returncode}"
        except BaseException:
            for path in (log, data / "dashhub.log"):
                if path.is_file():
                    print(f"{path.name}:\n{path.read_text(encoding='utf-8', errors='replace')[-16000:]}", flush=True)
            raise
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=10)


def smoke(executable, assets):
    from dashhub.screen_vision import packs
    from vision_test_fixture import seed_signed_pack

    verify_base_payload(executable)
    release, reason = packs.release_config()
    assert release, reason
    with tempfile.TemporaryDirectory(prefix="dashhub-native-ci-") as work:
        data = Path(work)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        (data / "settings.json").write_text(json.dumps({
            "port": port, "pc_ip": "127.0.0.1", "hub_ip": "", "casts": [],
            "onboarded": True, "autostart": False, "language": "en", "opted": []
        }), encoding="utf-8")
        with server(executable, data, port) as base:
            assert b"<html" in request(base, "/edit").lower()
            status = json.loads(request(base, STATUS_PATH))
            assert status["status"] == "missing" and status["version"] == release.version, status
            assert not (data / "external-plugins").exists(), "unexpected startup install"
            try:
                request(base, STATUS_PATH, data={"confirmed": False})
            except HTTPError as exc:
                assert exc.code == 400
            else:
                raise AssertionError("Server accepted unconfirmed OCR installation")
            assert not (data / "external-plugins").exists(), "unconfirmed install wrote data"
            marker = seed_signed_pack(data, assets)
            assert json.loads(request(base, STATUS_PATH))["status"] == "installed"
            assert json.loads(request(base, STATUS_PATH + "?check=1"))["status"] == "installed"
            assert marker.is_file() and len(list(marker.parent.rglob("*.onnx"))) == 3
            # This invokes the same executable resolved by the server, no screen capture needed.
            subprocess.run([*packs.ocr_command(data), "--self-test"], check=True, timeout=60)
            # A signed artifact enables local runtime only. Never fetch actual release data.
            with marker.open("ab") as manifest:
                manifest.write(b"\n")
            try:
                packs.ocr_command(data)
            except packs.OCRPackRequired:
                pass
            else:
                raise AssertionError("Tampered local manifest was accepted")
        report(f"PASS: {executable.name} lean startup, installed status, signed ZIP, native OCR fixture and tamper rejection.")


def capture(executable, assets):
    import mss
    from mss.exception import ScreenShotError

    if sys.platform == "darwin":
        from Quartz import CGPreflightScreenCaptureAccess
        if not CGPreflightScreenCaptureAccess():
            report("SKIP real HUD capture: macOS has not granted Screen Recording; no permissions changed.")
            return

    if sys.platform == "win32":
        # Establish native DPI coordinates before creating a synthetic window.
        import ctypes
        with suppress(OSError, AttributeError):
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)

    try:
        import tkinter
        from verify_vision_bundle import HUD, run
    except ImportError as exc:
        report(f"SKIP real HUD capture: could not initialize the runner's Tk display ({exc}).")
        return

    try:
        hud = HUD()
    except tkinter.TclError as exc:
        report(f"SKIP real HUD capture: no interactive desktop ({exc}).")
        return

    try:
        hud.root.attributes("-topmost", True)
        hud.root.lift()
        hud.root.update()
        time.sleep(.20)
        hud.root.update()
        # Verify the exact private, synthetic red square before letting either
        # compiled worker capture anything. Never persist a screenshot.
        x = hud.canvas.winfo_rootx() + 24
        y = hud.canvas.winfo_rooty() + 166
        try:
            with mss.MSS() as capture_tool:
                width, height = hud.dims
                monitor = next((i for i, d in enumerate(capture_tool.monitors[1:], 1)
                                if (d["left"], d["top"], d["width"], d["height"]) == (0, 0, width, height)), None)
                if monitor is None:
                    report("SKIP real HUD capture: runner desktop coordinates do not match the test window.")
                    return
                sample = capture_tool.grab({"left": x, "top": y, "width": 4, "height": 4}).rgb
                if not all(sample[i:i+3] == b"\xff\0\0" for i in range(0, 48, 3)):
                    report("SKIP real HUD capture: interactive runner cannot see the synthetic red square.")
                    return
        except (ScreenShotError, OSError, IndexError) as exc:
            report(f"SKIP real HUD capture: capture backend unavailable ({exc}).")
            return

        with tempfile.TemporaryDirectory(prefix="dashhub-hud-ci-") as work:
            try:
                asyncio.run(run([str(executable)], Path(work), hud, str(assets), monitor))
            except Exception:
                log = Path(work) / "dashhub.log"
                if log.is_file():
                    print("Synthetic native-capture server log:", flush=True)
                    print(log.read_text(encoding="utf-8", errors="replace")[-6000:], flush=True)
                raise
        report("PASS: live synthetic HUD: preview, colors, templates, two extensions, OCR, automation, offline restart, worker idle/shutdown.")
    finally:
        hud.root.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("keys").add_argument("key", type=Path)
    signer = sub.add_parser("sign")
    signer.add_argument("key", type=Path)
    signer.add_argument("assets", type=Path)
    for action in ("smoke", "capture"):
        check = sub.add_parser(action)
        check.add_argument("executable", type=Path)
        check.add_argument("assets", type=Path)
    args = parser.parse_args()
    if args.action == "keys":
        keygen(args.key)
    elif args.action == "sign":
        sign(args.key, args.assets)
    elif args.action == "smoke":
        smoke(args.executable.resolve(), args.assets)
    elif args.action == "capture":
        capture(args.executable.resolve(), args.assets)
