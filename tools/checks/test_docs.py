"""Checks the documentation: front matter and titles in docs/, links and anchors in every Markdown file, old addresses."""
from collections import Counter
from pathlib import Path
import posixpath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = re.compile(r"https://github\.com/alexistb2904/DashHub/(?:blob|tree)/main/(.*)")
LINK = re.compile(r"\]\(([^)\s]+)\)|(?:href|src)=\"([^\"]+)\"")
# Released apps, scripts and other sites link to these addresses, and to these headings.
LANDING = {"SERVER": ["update"], "LOGIC": ["api-requests"], "LINUX": [], "SETUP": [], "BUILD": [], "PLUGINS": [], "PLUGIN_API": [], "INTEGRATIONS": [],
           "PRIVACY": [], "AI_AGENTS": [], "ACTIVITY": [], "STREAMDECK": [], "ANDROID": ["keyboard-and-mouse"]}
FIXED = ["HUB_CREATOR.md", "THEME_CREATOR.md", "docs/ai/custom-html-widget.md", "docs/plugin-api-breaks.json", "docs/media/logo.svg"]


def tracked():
    names = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT).decode("utf-8").split("\0")
    return {name for name in names if name and (ROOT / name).is_file()}


def slug(heading):
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    return re.sub(r"[^\w\s-]", "", text.lower()).strip().replace(" ", "-")


def prose(text):
    """The lines outside code blocks, with their number."""
    fence = None
    for number, line in enumerate(text.split("\n"), 1):
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if mark and (fence is None or mark[1].startswith(fence)):
            fence = mark[1] if fence is None else None
        elif fence is None:
            yield number, line


def anchors(text):
    seen, found = Counter(), set()
    for _, line in prose(text):
        heading = re.match(r"#{1,6} (.+)", line)
        if heading:
            name = slug(heading[1])
            found.add(f"{name}-{seen[name]}" if seen[name] else name)
            seen[name] += 1
    return found


def front_matter(text):
    block = re.match(r"---\n(.*?)\n---\n\n", text, re.S)
    pairs = (line.partition(": ") for line in block[1].split("\n")) if block else ()
    return {key: value[1:-1] if value.startswith('"') else value for key, _, value in pairs}


files = tracked()
folders = {parent.as_posix() for name in files for parent in Path(name).parents}
texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in files if name.endswith(".md")}
headings = {name: anchors(text) for name, text in texts.items()}
errors = []

for name, text in texts.items():
    for number, line in prose(text):
        for found in LINK.finditer(re.sub(r"`[^`]*`", "", line)):
            url = found[1] or found[2]
            ours = REPOSITORY.fullmatch(url)
            if not ours and (re.match(r"[a-z]+:", url) or url.startswith("/")):
                continue
            path, _, anchor = (ours[1] if ours else url).partition("#")
            target = posixpath.normpath(path if ours else posixpath.join(posixpath.dirname(name), path)) if path else name
            if target not in files and target not in folders:
                errors.append(f"{name}:{number} no such file: {url}")
            elif anchor and target in headings and anchor not in headings[target]:
                errors.append(f"{name}:{number} no such heading: {url}")

pages = {name for name in texts if name.startswith("docs/") and name.count("/") > 1}
index = texts["docs/README.md"]
orders = Counter()
for name in sorted(pages):
    fields = front_matter(texts[name])
    if set(fields) != {"title", "description", "order"} or not fields["order"].isdigit():
        errors.append(f"{name}: the front matter needs title, description and order")
        continue
    titles = [line[2:] for _, line in prose(texts[name]) if line.startswith("# ")]
    orders[posixpath.dirname(name), fields["order"]] += 1
    if titles != [fields["title"]]:
        errors.append(f"{name}: needs one H1, equal to the title")
    if not 0 < len(fields["description"]) < 160:
        errors.append(f"{name}: the description needs 1 to 159 characters")
    if not re.fullmatch(r"[a-z0-9-]+\.md", posixpath.basename(name)):
        errors.append(f"{name}: the file name must be in kebab-case")
    if f"]({name.removeprefix('docs/')})" not in index:
        errors.append(f"{name}: not listed in docs/README.md")
errors += [f"{folder}: two pages have the order {order}" for (folder, order), count in orders.items() if count > 1]

for name, wanted in LANDING.items():
    page = f"docs/{name}.md"
    if page not in texts:
        errors.append(f"{page}: must stay, released apps link to it")
    else:
        errors += [f"{page}: must keep the heading #{anchor}" for anchor in wanted if anchor not in headings[page]]
errors += [f"{name}: must stay, released apps or the website read it at this address" for name in FIXED if name not in files]
errors += [f"{name}: only README.md and the old addresses live at the root of docs/" for name in texts if re.fullmatch(r"docs/[^/]+", name) and name != "docs/README.md" and name[5:-3] not in LANDING]

assert len(pages) > 100, "The documentation was not found"
assert slug("`GET /api` & [more](x.md), it's") == "get-api--more-its"
for error in errors:
    print(error)
if errors:
    sys.exit(f"{len(errors)} problems in the documentation")
print(f"{len(texts)} Markdown files, {len(pages)} pages: links, anchors and front matter are right.")
