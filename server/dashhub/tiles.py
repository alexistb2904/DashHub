"""A stack holds widgets of its own in one slot of a page. Whatever reaches a page's widgets reaches these through here."""

STACK = "stack"


def of(page):
    for widget in (page.get("widgets") or ()) if isinstance(page, dict) else ():
        if isinstance(widget, dict):
            yield widget
            if widget.get("type") == STACK and isinstance(widget.get("children"), list):
                yield from (child for child in widget["children"] if isinstance(child, dict))


def pages(cfg):
    """Every page of a deck, the ones of the computer's own desktop included. cfg["pages"] alone is what screens may show."""
    cfg = cfg if isinstance(cfg, dict) else {}
    for kept in (cfg, cfg.get("desktop")):
        found = kept.get("pages") if isinstance(kept, dict) else None
        yield from found if isinstance(found, list) else ()


def every(cfg):
    for page in pages(cfg):
        yield from of(page)
