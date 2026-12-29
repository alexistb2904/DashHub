"""Collects the licenses of the libraries shipped with DashHub into one folder.

python tools/bundle/licenses.py [folder] [--web apps/ui/] [--no-desktop]

tools/bundle/build.py and the Dockerfile run it, so the list always matches what is installed.
README.md in the folder lists every library, and python.txt, web.txt and desktop.txt hold the texts.
"""
import argparse
import importlib.metadata as metadata
import json
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from pip._vendor.packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[2]
LEGAL = re.compile(r"^(un)?licen[cs]e|^copying|^notice|^copyright", re.I)
MIT = """Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE."""


def read(files):
    return [text for f in sorted(files) if (text := Path(f).read_text("utf-8", errors="replace").strip())]


def legal_files(folder):
    return [f for f in folder.iterdir() if f.is_file() and LEGAL.match(f.name)]


def python_license(info):
    classifiers = [c.split(" :: ")[-1] for c in info.get_all("Classifier") or [] if c.startswith("License ::")]
    named = (info.get("License") or "").strip()
    return info.get("License-Expression") or (named if named and len(named) < 60 else "") or " or ".join(classifiers) or "See the text"


def python_source(info):
    urls = dict(reversed([part.strip() for part in u.split(",", 1)]) for u in info.get_all("Project-URL") or [] if "," in u)
    named = {label.lower(): url for url, label in urls.items()}
    return next((named[k] for k in ("source", "source code", "repository", "github", "homepage") if k in named), info.get("Home-page") or f"https://pypi.org/project/{info['Name']}/")


def python_packages():
    found, todo = {}, [Requirement(line) for line in (ROOT / "apps" / "server" / "requirements.txt").read_text("utf-8").splitlines()
                       if line.strip() and not line.startswith("#")]
    while todo:
        need = todo.pop()
        if need.marker and not need.marker.evaluate({"extra": ""}):
            continue
        dist = metadata.distribution(need.name)
        info, key = dist.metadata, dist.metadata["Name"].lower()
        if key in found:
            continue
        texts = read({dist.locate_file(f) for f in dist.files or [] if LEGAL.match(f.name) and dist.locate_file(f).is_file() and ".." not in f.parts})
        found[key] = {"name": info["Name"], "version": dist.version, "license": python_license(info), "source": python_source(info),
                      "authors": info.get("Author") or info.get("Author-email") or "", "texts": texts}
        todo += [Requirement(r) for r in dist.requires or []]
    own = [Path(sys.base_prefix) / "LICENSE.txt", Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"]
    found["python"] = {"name": "Python", "version": sys.version.split()[0], "license": "PSF-2.0", "source": "https://www.python.org/downloads/source/",
                       "authors": "Python Software Foundation", "texts": read([f for f in own if f.is_file()][:1])}
    return list(found.values())


def web_packages(web):
    # Remix Icon is a dev dependency, but its drawings are copied into the interface.
    names = [*json.loads((web / "package.json").read_text("utf-8"))["dependencies"], "remixicon"]
    out, seen = [], set()
    todo = [web / "node_modules" / name for name in names]
    while todo:
        folder = todo.pop().resolve()
        info = json.loads((folder / "package.json").read_text("utf-8"))
        if info["name"] in seen:
            continue
        seen.add(info["name"])
        repo = info.get("repository") or info.get("homepage") or ""
        author = info.get("author") or ""
        source = re.sub(r"^git\+|\.git$", "", repo if isinstance(repo, str) else repo.get("url", ""))
        texts = read(legal_files(folder))
        # package.json of Remix Icon still says Apache-2.0, while its text is a license of its own since January 2026.
        own = texts and re.match(r"Remix Icon License v[\d.]+", texts[0])
        out.append({"name": info["name"], "version": info["version"], "license": own[0] if own else info.get("license") or "See the text",
                    "source": source if "://" in source else f"https://github.com/{source}",
                    "authors": author if isinstance(author, str) else author.get("name", ""), "texts": texts})
        above = folder.parents[len(Path(info["name"]).parts) - 1]
        todo += [above / name for name in info.get("dependencies") or {}]
    return out


def rust_packages(manifest):
    if not shutil.which("cargo"):
        sys.exit("cargo not found: install Rust, or pass --no-desktop when the desktop app isn't built.")
    host = re.search(r"^host: (.+)$", subprocess.check_output(["rustc", "-vV"], text=True), re.M).group(1)
    data = json.loads(subprocess.check_output(["cargo", "metadata", "--format-version", "1", "--locked", "--filter-platform", host, "--manifest-path", manifest], encoding="utf-8"))
    crates, nodes = {p["id"]: p for p in data["packages"]}, {n["id"]: n for n in data["resolve"]["nodes"]}
    root, seen = data["resolve"]["root"], set()
    todo = [root]
    while todo:
        crate = todo.pop()
        if crate not in seen:
            seen.add(crate)
            todo += [d["pkg"] for d in nodes[crate]["deps"] if any(k["kind"] is None for k in d["dep_kinds"])]
    out = []
    for crate in (crates[i] for i in seen - {root}):
        out.append({"name": crate["name"], "version": crate["version"], "license": crate["license"] or "See the text",
                    "source": crate["repository"] or f"https://crates.io/crates/{crate['name']}",
                    "authors": ", ".join(crate["authors"]), "texts": read(legal_files(Path(crate["manifest_path"]).parent))})
    return out


def fill(packages):
    """A few packages name their license without shipping its text."""
    shared = {key: p["texts"] for p in packages if p["texts"] for key in ((p["source"], p["license"]), p["license"]) if key != p["license"] or key in ("MPL-2.0", "Apache-2.0")}
    for p in packages:
        if not p["texts"]:
            who = f"Copyright (c) {p['authors'] or 'the ' + p['name'] + ' authors'}"
            p["texts"] = shared.get((p["source"], p["license"])) or shared.get(p["license"]) or [f"{who}\n\n{MIT}" if p["license"] in ("MIT", "MIT License") else f"{who}\n\nLicense: {p['license']}. The text is with the source: {p['source']}"]


def write(target, web, desktop=True):
    groups = [("python", "Python libraries", python_packages()), ("web", "Interface libraries and icons", web_packages(web))]
    if desktop:
        groups.append(("desktop", "Desktop app libraries (Rust)", rust_packages(ROOT / "apps" / "desktop" / "src-tauri" / "Cargo.toml")))
    if sys.platform in ("win32", "darwin"):
        groups.append(("clips", "Clip recorder libraries (Rust)", rust_packages(ROOT / "engines" / "clip" / "Cargo.toml")))
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    lines = ["# Third-party licenses", "", "DashHub is under the MIT License and includes the libraries below, unmodified, each under its own license.",
             "The source of DashHub, with what you need to rebuild it with another version of a library, is at https://github.com/alexistb2904/DashHub.", ""]
    for file, title, packages in groups:
        packages.sort(key=lambda p: (p["name"].lower(), p["version"]))
        fill(packages)
        lines += [f"## {title}", "", f"The texts are in [{file}.txt]({file}.txt).", "", "| Library | Version | License | Source |", "| --- | --- | --- | --- |",
                  *(f"| {p['name']} | {p['version']} | {p['license']} | {p['source']} |" for p in packages), ""]
        texts = {}
        for p in packages:
            for text in p["texts"]:
                texts.setdefault(text, []).append(f"{p['name']} {p['version']}")
        rule = "=" * 78
        (target / f"{file}.txt").write_text("\n\n".join(f"{rule}\n{', '.join(names)}\n{rule}\n\n{text}" for text, names in texts.items()) + "\n", encoding="utf-8")
        assert packages and all(p["texts"] for p in packages), f"{title}: a library has no license"
    (target / "README.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Licenses ready: {target} ({sum(len(g[2]) for g in groups)} libraries)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", type=Path, default=ROOT / "tools" / "bundle" / "out" / "licenses")
    parser.add_argument("--web", type=Path, default=ROOT / "apps" / "ui")
    parser.add_argument("--no-desktop", action="store_true", help="leave the Rust libraries out")
    args = parser.parse_args()
    write(args.folder, args.web, not args.no_desktop)
