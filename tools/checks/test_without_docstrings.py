"""What the server image compiles: no docstrings, the asserts kept, and a file edited afterwards is read again."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).resolve().parents[1] / "bundle" / "without_docstrings.py"
SOURCE = '''"""Module."""
from __future__ import annotations


def only_a_docstring():
    """Text."""


def checked(value):
    """Text."""
    assert value, "kept"
    return "before"
'''
READ = """
import sample
try:
    sample.checked(0)
except AssertionError as e:
    print(sample.__doc__, sample.only_a_docstring.__doc__, sample.only_a_docstring(), e, sample.checked(1))
"""

with tempfile.TemporaryDirectory() as folder:
    file = Path(folder, "sample.py")
    file.write_text(SOURCE, "utf-8")
    Path(folder, "test_sample.py").write_text("", "utf-8")

    def read():
        return subprocess.run([sys.executable, "-B", "-c", READ], cwd=folder, capture_output=True, text=True, check=True,
                              env={**os.environ, "PYTHONPATH": folder}).stdout.strip()

    subprocess.run([sys.executable, SCRIPT, folder], check=True)
    assert [f.name for f in Path(folder, "__pycache__").iterdir()] == [f"sample.{sys.implementation.cache_tag}.pyc"]
    assert read() == "None None None kept before"
    file.write_text(SOURCE.replace("before", "after!"), "utf-8")
    assert read() == "Module. Text. None kept after!", "a file edited in the container counts"
print("without docstrings: ok")
