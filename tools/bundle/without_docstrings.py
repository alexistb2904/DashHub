"""Compiles Python files without their docstrings, which a running server never reads and which took 1.6 MB of its memory.

python tools/bundle/without_docstrings.py <folder>...     writes the .pyc of every file where Python looks for them

The asserts stay: dateutil needs them to refuse a time zone. The bundled server uses the function, the Docker image the command.
"""
import ast
import importlib.util
import marshal
import os
import py_compile
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

LEFT_OUT = re.compile(r"/(ensurepip|idlelib|lib2to3|pydoc_data|tkinter|turtledemo)/|/test_")


def without_docstrings(path):
    tree = ast.parse(Path(path).read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node, clean=False) is not None:
            node.body = node.body[1:] or [ast.copy_location(ast.Pass(), node.body[0])]
    return compile(tree, path, "exec", dont_inherit=True)


def write(path):
    # The hash of the source decides for DashHub, so a file edited in the container still counts. Python's own library is taken as it is.
    checked = Path(sys.prefix) not in Path(path).resolve().parents
    try:
        code = marshal.dumps(without_docstrings(path))
    except Exception:
        mode = py_compile.PycInvalidationMode
        py_compile.compile(path, doraise=True, invalidation_mode=mode.CHECKED_HASH if checked else mode.UNCHECKED_HASH)
        return
    out = Path(importlib.util.cache_from_source(path))
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(importlib.util.MAGIC_NUMBER + (3 if checked else 1).to_bytes(4, "little")
                    + importlib.util.source_hash(Path(path).read_bytes()) + code)


if __name__ == "__main__":
    files = [f"{folder}/{name}" for root in sys.argv[1:] for folder, _, names in os.walk(root) for name in names if name.endswith(".py")]
    with ProcessPoolExecutor() as pool:
        for _ in pool.map(write, [f for f in files if not LEFT_OUT.search(f)], chunksize=40):
            pass
