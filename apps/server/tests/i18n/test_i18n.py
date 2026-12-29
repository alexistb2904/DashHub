import json
import re
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))
ROOT = SERVER.parents[1]
LIT = re.compile(r'''"((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)'|`([^`$\\\n]*)`''')
CALL = re.compile(r"\bt\(([^()]*)")
SOURCE = "en"
# The experimental companion ships a smaller set of desktop translations; others use the English fallback.
PARTIAL_WEB = {"android"}

from dashhub.core.i18n import LANGUAGES  # noqa: E402
from dashhub.core.paths import FOLDERS  # noqa: E402

OTHERS = tuple(code for code in LANGUAGES if code != SOURCE)

web = sorted((ROOT / "apps/ui/src/i18n" / SOURCE).glob("*.json"))
groups = [([ROOT / "apps/server/dashhub/locales"], list((ROOT / "apps/server/dashhub").rglob("*.py")))]
groups += [([p / "locales"], list(p.rglob("*.py")) + list(p.rglob("*.js"))) for p in sorted((ROOT / "plugins").iterdir()) if (p / "locales").is_dir()]
errors = []
warnings = []
# An extension without a catalog of its own (the Stream Deck) cannot clash with a web namespace.
for ns in {f.stem for f in web} & ({p.name for p in (ROOT / "plugins").iterdir() if (p / "locales").is_dir()} | {"core", *FOLDERS}):
    errors.append(f"apps/ui/src/i18n/*/{ns}.json uses the prefix of an extension or of the server")


def read(path):
    return json.loads(path.read_text("utf-8"))


def literals(files):
    for f in files:
        src = f.read_text("utf-8")
        yield f, [next(g for g in m.groups() if g is not None) for m in LIT.finditer(src)], CALL.findall(src)


catalogs = {}
for ref in web + [ROOT / f"apps/server/dashhub/locales/{SOURCE}.json"] + sorted(ROOT.glob(f"plugins/*/locales/{SOURCE}.json")):
    keys = read(ref)
    ns = ref.stem if ref.parent.name == SOURCE else ("core" if ref.parts[-3] == "dashhub" else ref.parts[-3].lstrip("_"))
    # a folder that holds several extensions takes the keys of each
    held = tuple(f"{pid}." for pid, folder in FOLDERS.items() if folder == ref.parts[-3]) if "plugins" in ref.parts else ()
    catalogs[ref] = set(keys)
    for k in keys:
        if not k.startswith(held or ns + "."):
            errors.append(f"{ref.relative_to(ROOT)}: {k} should start with {' or '.join(held) or ns + '.'}")
    langs = [ref.parents[1] / lang / ref.name for lang in OTHERS] if ref.parent.name == SOURCE else [ref.with_name(f"{lang}.json") for lang in OTHERS]
    for other in langs:
        partial = ref in web and ns in PARTIAL_WEB and other.parent.name != "fr"
        if partial and not other.exists():
            continue
        if not other.exists():
            errors.append(f"{other.relative_to(ROOT)} is missing")
            continue
        theirs = set(read(other))
        for k in sorted(set(keys) - theirs) if not partial else []:
            errors.append(f"{other.relative_to(ROOT)}: missing {k}")
        for k in sorted(theirs - set(keys)):
            errors.append(f"{other.relative_to(ROOT)}: {k} is not in English")

web_keys = set().union(*(catalogs[f] for f in web))
core_keys = catalogs[ROOT / f"apps/server/dashhub/locales/{SOURCE}.json"]
plugin_keys = set().union(*(k for f, k in catalogs.items() if "plugins" in f.parts))
scopes = [(list((ROOT / "apps/ui/src").rglob("*.ts*")), web_keys | plugin_keys), (list((ROOT / "apps/server/dashhub").rglob("*.py")), core_keys)]
scopes += [(files, set(read(folders[0] / f"{SOURCE}.json")) | core_keys | web_keys) for folders, files in groups[1:]]

sources = ""
for files, known in scopes:
    for f, lits, calls in literals(files):
        sources += f.read_text("utf-8")
        if f.name in ("i18n.ts", "i18n.py"):
            continue
        for call in calls:
            for m in LIT.finditer(call):
                s = next(g for g in m.groups() if g is not None)
                if re.fullmatch(r"[a-z]+\.[a-z0-9_]+", s) and s not in known:
                    errors.append(f"{f.relative_to(ROOT)}: unknown key {s}")
                elif re.search(r"[À-ÿ]|[A-Za-z]\s+[A-Za-z]", s) and not s.startswith(("http", "{")):
                    errors.append(f"{f.relative_to(ROOT)}: text instead of a key in t(): {s!r}")

dynamic = tuple(set(re.findall(r"`([a-z]+\.[a-z0-9_]+_)\$\{", sources)))
quoted = set(re.findall(r"(?<=[\"'`])[^\"'`\s]+(?=[\"'`])", sources))
for ref, keys in catalogs.items():
    for k in sorted(k for k in keys if not k.startswith(dynamic) and k not in quoted):
        warnings.append(f"{ref.relative_to(ROOT)}: {k} is never used")

for warning in warnings:
    print(f"warning: {warning}")

if errors:
    print("\n".join(errors))
else:
    print(f"ok: {sum(len(k) for k in catalogs.values())} keys ({len(warnings)} warnings)")
sys.exit(1 if errors else 0)
