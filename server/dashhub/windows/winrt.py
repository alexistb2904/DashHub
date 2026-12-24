import sys

# Each winsdk namespace imports every namespace its types mention: reading the notifications alone brought in Bluetooth,
# smart cards, e-mail and a hundred more, about 20 MB. winsdk already allows for a missing one, so its own imports only
# get what DashHub reads. A namespace that DashHub or an extension imports by name always loads.
NEEDED = {f"winsdk.windows.{name}" for name in ("foundation", "foundation.collections", "storage", "storage.streams", "applicationmodel",
                                                "media", "data.xml.dom", "devices.enumeration")}


class _Trim:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name.startswith("winsdk.windows.") and name not in NEEDED:
            frame = sys._getframe(1)
            while frame and frame.f_globals.get("__name__", "").startswith("importlib."):
                frame = frame.f_back
            if frame and frame.f_globals.get("__name__", "").startswith("winsdk."):
                raise ImportError(f"{name} is left out")


def _uses_winsdk(folder):
    try:
        return any(b"winsdk" in file.read_bytes() for file in (folder.rglob("*.py") if folder.is_dir() else ()))
    except OSError:
        return True


def trimmed_for(folder):
    """True when winsdk is already trimmed and this extension uses it: only a restart gives it the whole of it."""
    return _Trim in sys.meta_path and _uses_winsdk(folder)


def trim(extensions):
    """Skipped when an installed extension uses winsdk itself: it may handle types DashHub never reads."""
    if _Trim not in sys.meta_path and not _uses_winsdk(extensions):
        sys.meta_path.insert(0, _Trim)
