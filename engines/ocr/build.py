"""Install build dependencies, build the native OCR worker, or sign its release manifest."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONF = ROOT / "apps" / "desktop" / "src-tauri" / "tauri.conf.json"
WHEEL = ("https://files.pythonhosted.org/packages/ba/12/"
         "1e5497183bdbe782dbb91bad1d0d2297dba4d2831b2652657f7517bfc6df/"
         "rapidocr_onnxruntime-1.4.4-py3-none-any.whl"
         "#sha256=971d7d5f223a7a808662229df1ef69893809d8457d834e6373d3854bc1782cbf")
# Raw 32-byte Ed25519 public key follows this SubjectPublicKeyInfo header.
ED25519_SPKI = bytes.fromhex("302a300506032b6570032100")
MODEL_HASH = {
    "ch_PP-OCRv4_det_infer.onnx": "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
    "ch_PP-OCRv4_rec_infer.onnx": "48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b",
    "ch_ppocr_mobile_v2.0_cls_infer.onnx": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
}


def version():
    value = json.loads(CONF.read_text(encoding="utf-8"))["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?", value):
        raise SystemExit("DashHub version must be a GitHub release version without build metadata")
    return value


def target():
    systems = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}
    arches = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}
    try:
        return systems[platform.system()], arches[platform.machine().lower()]
    except KeyError:
        raise SystemExit("Unsupported native OCR pack platform") from None


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def install():
    # RapidOCR declares the GUI OpenCV wheel; it imports cv2, supplied by headless here.
    # This interpreter must live in an isolated venv, not the DashHub server venv.
    pyinstaller = ["--no-binary=pyinstaller"] if os.environ.get("PYINSTALLER_COMPILE_BOOTLOADER") else []
    subprocess.run([sys.executable, "-m", "pip", "install", *pyinstaller, "-r", str(HERE / "requirements.txt")], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", WHEEL], check=True)


def runtime_sources():
    import importlib.util
    from importlib.metadata import distributions, version as dist_version

    if dist_version("rapidocr-onnxruntime") != "1.4.4":
        raise RuntimeError("The pinned RapidOCR 1.4.4 runtime was not installed")
    models = Path(importlib.util.find_spec("rapidocr_onnxruntime").origin).parent / "models"
    for filename, digest in MODEL_HASH.items():
        if sha(models / filename) != digest:
            raise RuntimeError(f"Incorrect pinned RapidOCR model: {filename}")
    licenses = {}
    for dist in distributions():
        name = dist.metadata.get("Name", "unknown")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            continue
        for path in dist.files or []:
            if not path.is_absolute() and ".." not in path.parts and ".dist-info" in str(path).lower() and (
                    "license" in path.name.lower() or "copying" in path.name.lower()
                    or "notice" in path.name.lower()):
                local = Path(dist.locate_file(path))
                if local.is_file():
                    relative = "/".join(path.parts[1:])
                    licenses[f"licenses/{name}/{relative}"] = local
    licenses["licenses/DashHub/LICENSE"] = ROOT / "LICENSE"
    licenses["licenses/RapidOCR/LICENSE"] = HERE / "LICENSE-RapidOCR.txt"
    ort = Path(importlib.util.find_spec("onnxruntime").origin).parent
    for name in ("LICENSE", "ThirdPartyNotices.txt"):
        licenses[f"licenses/onnxruntime/{name}"] = ort / name
    return licenses


# Keep the release-side limits in sync with the installer in apps/server/dashhub/screen_vision/packs.py.
MAX_ARCHIVE = 384 * 1024 * 1024
MAX_EXPANDED = 1024 * 1024 * 1024
MAX_FILES = 12_000
MAX_NODES = MAX_FILES * 3  # also bound recursive traversal of empty aliases
WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)),
                   *(f"LPT{i}" for i in range(10))}


def archive_sources(worker, system, licenses):
    """Expand internal framework aliases into regular ZIP files only."""
    worker = worker.resolve(strict=True)
    names = {}
    files = []
    expanded = 0

    def declare(name, directory):
        parts = name.split("/")
        if (len(name) > 350 or parts[0] in (".dashhub-ocr-manifest.json", ".dashhub-ocr-manifest.sig")
                or any(not part or part in (".", "..") or len(part) > 160 or part.endswith((" ", "."))
                       or part.split(".")[0].upper() in WINDOWS_DEVICES
                       or any(ch in '\\<>:"|?*' or ord(ch) < 32 or ord(ch) == 127 for ch in part)
                       for part in parts)):
            raise RuntimeError(f"Invalid portable OCR archive path: {name}")
        previous = names.get(name.casefold())
        if previous is not None and (not directory or previous != (name, True)):
            raise RuntimeError(f"Duplicate OCR archive path: {name}")
        names[name.casefold()] = (name, directory)
        if len(names) > MAX_NODES:
            raise RuntimeError("Expanded OCR bundle has too many paths")

    def add(name, source, size):
        nonlocal expanded
        declare(name, False)
        expanded += size
        if expanded > MAX_EXPANDED:
            raise RuntimeError("Expanded OCR bundle exceeds the installer size limit")
        if len(files) >= MAX_FILES:
            raise RuntimeError("Expanded OCR bundle exceeds the installer file limit")
        files.append((name, source))

    def visit(path, ancestry):
        relative = path.relative_to(worker).as_posix()
        try:
            target = path.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise RuntimeError(f"Broken or cyclic OCR bundle alias: {relative}") from exc
        if not target.is_relative_to(worker):
            raise RuntimeError(f"OCR bundle alias escapes its staging root: {relative}")
        entry = target.stat()
        if stat.S_ISDIR(entry.st_mode):
            if target in ancestry:
                raise RuntimeError(f"Cyclic OCR bundle directory alias: {relative}")
            declare(relative, True)
            for child in sorted(path.iterdir()):
                visit(child, ancestry | {target})
            return
        if not stat.S_ISREG(entry.st_mode):
            raise RuntimeError(f"Special file in OCR bundle: {relative}")
        # Linux wheel dependencies can resolve their own .libs via RPATH.
        # Omit root aliases duplicated there, never their physical targets.
        target_parts = target.relative_to(worker).parts
        if (system == "linux" and path.is_symlink() and path.parent == worker / "_internal"
                and len(target_parts) > 2 and target_parts[1].endswith(".libs")
                and path.name == target_parts[-1]):
            return
        add(relative, target, entry.st_size)

    for path in sorted(worker.iterdir()):
        visit(path, {worker})
    for relative, local in sorted(licenses.items()):
        target = local.resolve(strict=True)
        entry = target.stat()
        if not stat.S_ISREG(entry.st_mode):
            raise RuntimeError(f"Special OCR license file: {relative}")
        parts = relative.split("/")
        for i in range(1, len(parts)):
            declare("/".join(parts[:i]), True)
        add(relative, target, entry.st_size)
    return files


def build(output, *, tag=None):
    if tag and tag != "v" + version():
        raise SystemExit(f"Tag {tag!r} does not match v{version()} in Tauri config")
    system, arch = target()
    base = f"dashhub-ocr-{system}-{arch}"
    licenses = runtime_sources()
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"{base}.zip"
    with tempfile.TemporaryDirectory(prefix="dashhub-ocr-build-") as temp:
        # Compare members and their targets against a canonical root. Native
        # temp paths may use an alias (Windows 8.3 names or macOS /var).
        tmp = Path(temp).resolve()
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                        "--distpath", str(tmp / "dist"), "--workpath", str(tmp / "build"),
                        str(HERE / "dashhub-ocr.spec")], cwd=HERE, check=True)
        worker = tmp / "dist" / "dashhub-ocr"
        executable = worker / ("dashhub-ocr.exe" if system == "windows" else "dashhub-ocr")
        subprocess.run([str(executable), "--self-test"], check=True, timeout=60)
        process = subprocess.run([str(executable)], input=b"{}\n", capture_output=True, check=True, timeout=60)
        result = json.loads(process.stdout)
        if set(result) != {"error"}:
            raise RuntimeError(f"Malformed native OCR protocol: {result!r}")
        files = {}
        sources = archive_sources(worker, system, licenses)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as out:
            for relative, source in sources:
                # The archive keeps the alias name and contains regular bytes
                # only; the installer never has to create a symlink.
                out.write(source, relative)
                files[relative] = sha(source)
        if not 0 < archive.stat().st_size <= MAX_ARCHIVE:
            raise RuntimeError("Compressed OCR archive exceeds the installer size limit")
        if sum(path.endswith(".onnx") for path in files) != 3:
            raise RuntimeError("OCR worker must have exactly the three verified models")
        # Verify the exact ZIP layout as used by the installer, not just
        # PyInstaller's original directory (which may rely on symlinks).
        reconstructed = tmp / "reconstructed"
        with zipfile.ZipFile(archive) as check:
            check.extractall(reconstructed)
        extracted_exe = reconstructed / executable.name
        if system != "windows":
            extracted_exe.chmod(0o700)
        subprocess.run([str(extracted_exe), "--self-test"], check=True, timeout=60)
    manifest = {"schema": 1, "app_version": version(), "platform": system, "arch": arch,
                "archive": archive.name, "size": archive.stat().st_size, "sha256": sha(archive), "files": files}
    (output / f"{base}.json").write_bytes(json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    print(f"{archive.name}: {archive.stat().st_size:,} bytes; {len(files)} verified release entries")


def sign(directory):
    expected = os.environ.get("DASHHUB_OCR_PUBLIC_KEY", "").strip()
    private = os.environ.pop("DASHHUB_OCR_SIGNING_PRIVATE_KEY", "")
    if not expected or not private:
        raise SystemExit("Both OCR signing private PEM and matching public key must be configured")
    wanted = base64.b64decode(expected, validate=True)
    if len(wanted) != 32:
        raise SystemExit("DASHHUB_OCR_PUBLIC_KEY must contain a raw 32-byte Ed25519 key in base64")
    manifests = sorted(directory.glob("dashhub-ocr-*.json"))
    if not manifests:
        raise SystemExit("No OCR release manifests to sign")
    with tempfile.TemporaryDirectory(prefix="dashhub-ocr-key-") as temp:
        key = Path(temp) / "key.pem"
        fd = os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "wb") as target:
            target.write(private.encode("utf-8"))
        actual = subprocess.check_output(["openssl", "pkey", "-in", str(key), "-pubout", "-outform", "DER"])
        if actual != ED25519_SPKI + wanted:
            raise SystemExit("The OCR signing key does not match the key embedded in DashHub")
        for manifest in manifests:
            data = json.loads(manifest.read_bytes())
            archive = manifest.with_suffix(".zip")
            if (data["schema"] != 1 or data["app_version"] != version() or data["archive"] != archive.name
                    or data["size"] != archive.stat().st_size or data["sha256"] != sha(archive)):
                raise SystemExit(f"Invalid release metadata or archive digest: {manifest.name}")
            signature = subprocess.check_output(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(key),
                                                 "-in", str(manifest)])
            if len(signature) != 64:
                raise RuntimeError("Incorrect Ed25519 signature length")
            manifest.with_suffix(".json.sig").write_bytes(base64.b64encode(signature))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["install", "build", "sign"])
    parser.add_argument("--out", type=Path, default=ROOT / "dist-ocr")
    parser.add_argument("--tag", help="When building a tagged release, require an exact tag/version match")
    args = parser.parse_args()
    if args.command == "install":
        install()
    elif args.command == "build":
        build(args.out, tag=args.tag)
    else:
        sign(args.out)
