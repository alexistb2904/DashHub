# Independent of the base DashHub server and its dependency graph.
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH)
a = Analysis(
    [str(root / "worker.py")],
    pathex=[str(root.parents[1] / "apps" / "server")],
    datas=collect_data_files("rapidocr_onnxruntime"),
    hiddenimports=[],
    excludes=["tkinter", "torch", "tensorflow", "matplotlib", "pandas", "pytest"],
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="dashhub-ocr", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="dashhub-ocr", upx=False)
