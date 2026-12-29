"""Export the texts a language is missing, and merge them back once translated.

    python packaging/translations.py status
    python packaging/translations.py export de out/de.json     # every English text missing in German, with the French as a hint
    python packaging/translations.py merge de out/de.json      # writes the texts into each catalog

English (`en.json`) is the reference everywhere. The catalogs are server/dashhub/locales/, web/src/i18n/<lang>/ and
plugins/*/locales/. The export is one JSON object: {"<file>": {"<key>": {"en": "...", "fr": "..."}}}; the file to merge
is the same object with each value replaced by the translated text. Placeholders such as {n} must stay as they are:
the merge refuses a text that loses or invents one.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from dashhub.i18n import ALL_LANGUAGES  # noqa: E402

PLACEHOLDER = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}")


def references():
    yield ROOT / "server/dashhub/locales/en.json"
    yield from sorted((ROOT / "web/src/i18n/en").glob("*.json"))
    yield from sorted(ROOT.glob("plugins/*/locales/en.json"))
    yield from sorted(ROOT.glob("external-plugins/*/locales/en.json"))


def target(ref, lang):
    return ref.parents[1] / lang / ref.name if ref.parent.name == "en" and ref.parent.parent.name == "i18n" else ref.with_name(f"{lang}.json")


def read(path):
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    indent = "\t" if path.exists() and path.read_text("utf-8").startswith("{\n\t") else 2
    path.write_text(json.dumps(data, ensure_ascii=False, indent=indent) + "\n", "utf-8")


def missing(lang):
    out = {}
    for ref in references():
        en, fr, have = read(ref), read(target(ref, "fr")), read(target(ref, lang))
        todo = {k: {"en": v, "fr": fr.get(k, "")} for k, v in en.items() if k not in have}
        if todo:
            out[str(ref.relative_to(ROOT))] = todo
    return out


def merge(lang, path):
    given = json.loads(Path(path).read_text("utf-8"))
    problems, written = [], 0
    for name, texts in given.items():
        ref = ROOT / name
        if not ref.exists():
            problems.append(f"{name}: no such catalog")
            continue
        en = read(ref)
        dest = target(ref, lang)
        have = read(dest)
        for key, text in texts.items():
            if key not in en:
                problems.append(f"{name}: {key} is not in English")
                continue
            if not isinstance(text, str) or not text.strip():
                problems.append(f"{name}: {key} is empty")
                continue
            if sorted(PLACEHOLDER.findall(text)) != sorted(PLACEHOLDER.findall(en[key])):
                problems.append(f"{name}: {key} changes the placeholders: {text!r}")
                continue
            have[key] = text
            written += 1
        # Keep the English order, so diffs stay readable.
        write(dest, {k: have[k] for k in en if k in have})
    return written, problems


def main(argv):
    if not argv or argv[0] == "status":
        refs = list(references())
        total = sum(len(read(r)) for r in refs)
        for lang in ALL_LANGUAGES:
            if lang == "en":
                continue
            left = sum(len(v) for v in missing(lang).values())
            print(f"{lang}: {total - left}/{total}")
        return 0
    if argv[0] == "export" and len(argv) == 3:
        data = missing(argv[1])
        Path(argv[2]).parent.mkdir(parents=True, exist_ok=True)
        Path(argv[2]).write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
        print(f"{sum(len(v) for v in data.values())} texts in {len(data)} catalogs")
        return 0
    if argv[0] == "merge" and len(argv) == 3:
        written, problems = merge(argv[1], argv[2])
        print(f"{written} texts written")
        for p in problems:
            print("!", p)
        return 1 if problems else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
