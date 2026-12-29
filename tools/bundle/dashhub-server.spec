import ast
import base64
import json
import os
import py_compile
import shutil
import subprocess
import sys
from pathlib import Path
from PyInstaller.config import CONF

ROOT = Path(SPECPATH).parents[1]
SERVER = ROOT / "apps" / "server"
PLUGINS = ROOT / "plugins"
WEB = ROOT / "apps" / "ui" / "dist"
ICON = ROOT / "apps" / "desktop" / "src-tauri" / "icons" / "icon.ico"

if not (WEB / "index.html").exists():
    raise SystemExit("apps/ui/dist is missing: run pnpm build in apps/ui/ first (or tools/bundle/build.py without --skip-web).")


def tree(source, target):
    return [(str(f), str(Path(target) / f.parent.relative_to(source)))
            for f in source.rglob("*") if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"]


# Compiled here, the extensions save the server 0.4 s of processor at every start. The hash of the source decides, so a file edited in place still counts.
def compiled(files):
    for source, target in files:
        file = Path(source)
        if file.suffix != ".py" or file.name.startswith("test_") or target.count("/") > 1:
            continue
        out = Path(CONF["workpath"]) / "compiled" / target / f"{file.stem}.{sys.implementation.cache_tag}.pyc"
        py_compile.compile(source, str(out), dfile=f"{target}/{file.name}", doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
        yield str(out), f"{target}/__pycache__"


def without_docstrings(path):
    tree = ast.parse(Path(path).read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node, clean=False) is not None:
            node.body = node.body[1:] or [ast.copy_location(ast.Pass(), node.body[0])]
    return compile(tree, path, "exec", dont_inherit=True)


# shortcut: only finds Python source, list a compiled submodule in `hidden` by hand.
def is_module(name):
    file = name.replace(".", "/")
    return any(Path(root, f"{file}.py").is_file() or Path(root, file, "__init__.py").is_file() for root in (SERVER, *sys.path))


def imports(files):
    found = set()
    for file in files:
        for node in ast.walk(ast.parse(file.read_text("utf-8"), str(file))):
            if isinstance(node, ast.Import):
                found.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                found.add(node.module)
                # `from package import module` needs the module too: PyInstaller only gets the names listed here.
                found.update(name for alias in node.names if is_module(name := f"{node.module}.{alias.name}"))
    return found


def shipped(folder):
    return folder.name == "_shared" or not folder.name.startswith(("_", "."))


sources = [*(f for f in PLUGINS.glob("*/*.py") if shipped(f.parent)), *(SERVER / "dashhub").rglob("*.py")]
hidden = imports(sources) | {
    "aiohttp", "psutil", "PIL.Image", "pychromecast", "pychromecast.controllers.dashcast", "pychromecast.discovery",
    "zeroconf", "zeroconf.asyncio", "hid", "html.parser",
    "_cffi_backend", "nacl._sodium",  # NaCl dynamically loads its CFFI backend when verifying OCR packs.
}
# An installed extension may import any of them, under the name it has now or had before.
hidden |= {".".join(f.relative_to(SERVER).with_suffix("").parts).removesuffix(".__init__") for f in (SERVER / "dashhub").rglob("*.py")}
if sys.platform == "win32":
    hidden |= {"pythoncom", "pywintypes", "win32api", "win32con", "win32gui", "win32ui", "win32process", "win32pdh",
               "win32com", "win32com.client", "win32timezone", "comtypes", "comtypes.client", "pycaw", "pycaw.pycaw"}
    # Compiled, and loaded by Bluetooth itself once it needs them.
    from PyInstaller.utils.hooks import collect_submodules
    hidden |= {"bleak.backends.winrt.scanner", "bleak.backends.winrt.client", *collect_submodules("winrt")}
if sys.platform.startswith("linux"):
    hidden |= {"bleak.backends.bluezdbus.scanner", "bleak.backends.bluezdbus.client", "dbus_fast", "dbus_fast.aio", "dbus_fast.service", "dbus_fast.message", "dbus_fast._private"}
hidden = {name for name in hidden if not name.startswith(("winsdk", "win32", "pythoncom", "pywintypes", "comtypes", "pycaw"))
          or sys.platform == "win32"}
hidden = {name for name in hidden if not name.startswith("dbus_fast") or sys.platform.startswith("linux")}
hidden = {name for name in hidden if name.split(".")[0] not in ("objc", "AppKit", "Foundation", "Quartz", "ApplicationServices", "GameController", "ScreenCaptureKit", "CoreMedia", "IOBluetooth", "PyObjCTools") or sys.platform == "darwin"}
# The optional worker owns its native OCR stack even in a developer venv
# where those packages happen to be installed.
ocr_only = {"cv2", "numpy", "onnxruntime", "rapidocr_onnxruntime"}
hidden = sorted(name for name in hidden if name.split(".")[0] not in ocr_only)

# A locally built native helper (plugins/media/native/*.dylib) is never shipped: the one below is built for this machine.
datas = [d for folder in PLUGINS.iterdir() if folder.is_dir() and shipped(folder)
         for d in tree(folder, f"plugins/{folder.name}") if not d[0].endswith(".dylib")]
datas += [*compiled(datas), *tree(WEB, "web/dist")]
binaries = []
if sys.platform == "darwin":
    # The opt-in MediaRemote Now Playing helper (plugins/media/mediaremote.py), compiled for this build's architecture.
    import importlib.util
    spec_media = importlib.util.spec_from_file_location("dashhub_build_mediaremote", PLUGINS / "media" / "mediaremote.py")
    mediaremote = importlib.util.module_from_spec(spec_media)
    spec_media.loader.exec_module(mediaremote)
    helper = mediaremote.build(Path(CONF["workpath"]) / "mediaremote" / mediaremote.DYLIB_NAME)
    binaries.append((str(helper), "plugins/media/native"))
if sys.platform.startswith("linux"):
    datas.append((str(ROOT / "deploy" / "linux" / "70-dashhub.rules"), "linux"))
datas += tree(SERVER / "dashhub" / "assets", "dashhub/assets")
if (SERVER / "dashhub" / "locales").exists():
    datas += tree(SERVER / "dashhub" / "locales", "dashhub/locales")
# Time zone data for the calendar extension: dateutil's own copy everywhere, tzdata where the OS has none (Windows).
from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata
datas += collect_data_files("dateutil.zoneinfo")
if sys.platform == "win32":
    datas += collect_data_files("tzdata")
# Dictation finds its engine through the metadata of the package that holds it.
if is_module("transcribe_cpp_native"):
    engine_datas, engine_binaries, engine_modules = collect_all("transcribe_cpp_native", include_py_files=False)
    datas += [*engine_datas, *copy_metadata("transcribe_cpp"), *copy_metadata("transcribe_cpp_native")]
    binaries += engine_binaries
    hidden = sorted({*hidden, "transcribe_cpp", *engine_modules})

release_conf = json.loads((ROOT / "apps" / "desktop" / "src-tauri" / "tauri.conf.json").read_text("utf-8"))


def version_info(description, file):
    from PyInstaller.utils.win32 import versioninfo as vi

    numbers = (*map(int, release_conf["version"].split("-")[0].split(".")), 0)
    strings = {"CompanyName": "dashhub", "FileDescription": description, "ProductName": release_conf["productName"],
               "FileVersion": release_conf["version"], "ProductVersion": release_conf["version"], "LegalCopyright": release_conf["bundle"]["copyright"],
               "InternalName": Path(file).stem, "OriginalFilename": file}
    return vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in strings.items()])]),
              vi.VarFileInfo([vi.VarStruct("Translation", [0x0409, 1200])])])


# The engine of the Clips extension (engines/clip). Linux records with GPU Screen Recorder instead.
if sys.platform in ("win32", "darwin"):
    clip = ROOT / "engines" / "clip"
    subprocess.run(["cargo", "build", "--release", "--locked"], cwd=clip, check=True)
    name = "dashhub-clip.exe" if sys.platform == "win32" else "dashhub-clip"
    engine = Path(shutil.copy2(clip / "target" / "release" / name, CONF["workpath"]))
    if sys.platform == "win32":
        from PyInstaller.utils.win32.versioninfo import write_version_info_to_executable
        write_version_info_to_executable(str(engine), version_info("DashHub clip recorder", name))
    binaries.append((str(engine), "plugins/clips/native"))

trust_config = Path(CONF["workpath"]) / "vision-release.json"
trust_config.parent.mkdir(parents=True, exist_ok=True)
ocr_public_key = os.environ.get("DASHHUB_OCR_PUBLIC_KEY", "").strip()
if ocr_public_key and len(base64.b64decode(ocr_public_key, validate=True)) != 32:
    raise SystemExit("DASHHUB_OCR_PUBLIC_KEY must contain a raw 32-byte Ed25519 key in base64")
trust_config.write_text(json.dumps({
    "repo": os.environ.get("DASHHUB_RELEASES_REPO") or "alexistb2904/DashHub",
    "app_version": release_conf["version"],
    "public_key": ocr_public_key,
}), encoding="utf-8")
datas.append((str(trust_config), "."))

a = Analysis(
    [str(ROOT / "tools" / "bundle" / "dashhub_server.py")],
    pathex=[str(SERVER)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    runtime_hooks=[str(ROOT / "tools" / "bundle" / "pyi_rth_script.py")],
    excludes=["tkinter", *sorted(ocr_only)],
    noarchive=False,
)
preview_modules = {"mss", "PIL.JpegImagePlugin"}
missing = preview_modules - {name for name, *_ in a.pure}
if missing:
    raise SystemExit(f"Vision preview dependencies missing from the bundle: {', '.join(sorted(missing))}. "
                     "Install apps/server/requirements.txt in the build environment.")

# Detect accidental reintroduction through native library hooks or extension data.
for entry, *_ in [*a.datas, *a.binaries, *a.pure]:
    normalized = entry.lower().replace("\\", "/")
    module = normalized.replace("/", ".").split(".", 1)[0]
    if (normalized.endswith(".onnx") or module in ocr_only
            or "opencv" in normalized or "onnxruntime" in normalized
            or "engines/ocr/" in normalized or "external-plugins/" in normalized or "dashhub-ocr" in normalized):
        raise SystemExit(f"Base server unexpectedly contains an OCR pack component: {entry}")
version = version_info("DashHub server", "dashhub-server.exe") if sys.platform == "win32" else None

# A running server never reads its docstrings, and they took 1.6 MB of its memory. Its asserts stay: dateutil needs them to refuse a time zone.
CONF["code_cache"][id(a.pure)] = {name: without_docstrings(path) for name, path, _ in a.pure if path and path.endswith(".py")}
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="dashhub-server",
    console=True,
    upx=False,
    version=version,
    icon=str(ICON) if ICON.exists() and sys.platform == "win32" else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="dashhub-server", upx=False)
