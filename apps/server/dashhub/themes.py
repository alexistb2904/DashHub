import json
from pathlib import Path

BUILTIN = json.loads(Path(__file__).with_name("themes.json").read_text(encoding="utf-8"))
# No longer offered, but an automation made before may still switch to one.
RETIRED = json.loads(Path(__file__).with_name("themes_retired.json").read_text(encoding="utf-8"))
_IDS = {t["id"] for t in BUILTIN}


def every(cfg):
    return [*BUILTIN, *(t for t in (cfg or {}).get("themes") or [] if isinstance(t, dict) and isinstance(t.get("id"), str) and t["id"] not in _IDS)]


def find(cfg, theme_id):
    return next((t for t in [*every(cfg), *RETIRED] if t["id"] == theme_id), None)
