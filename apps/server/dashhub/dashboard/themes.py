import json
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
BUILTIN = json.loads((ASSETS / "themes.json").read_text(encoding="utf-8"))
# No longer offered, but an automation made before may still switch to one.
RETIRED = json.loads((ASSETS / "themes_retired.json").read_text(encoding="utf-8"))
_IDS = {t["id"] for t in BUILTIN}


def every(cfg):
    return [*BUILTIN, *(t for t in (cfg or {}).get("themes") or [] if isinstance(t, dict) and isinstance(t.get("id"), str) and t["id"] not in _IDS)]


def find(cfg, theme_id):
    return next((t for t in [*every(cfg), *RETIRED] if t["id"] == theme_id), None)
