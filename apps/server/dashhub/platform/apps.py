import os
import sys

if sys.platform == "win32":
    from .windows.builtin import app_icon, browse_program, installed_apps, process_list, running_apps

    def process_for(path):
        return os.path.basename(path) if path and path.lower().endswith(".exe") else ""
elif sys.platform.startswith("linux"):
    from .linux.builtin import app_icon, browse_program, installed_apps, process_list, process_of, running_apps

    def process_for(path):
        return process_of(path) if path else ""
elif sys.platform == "darwin":
    from .macos.builtin import app_icon, browse_program, installed_apps, process_list, process_of, running_apps

    def process_for(path):
        return process_of(path) if path else ""
else:
    def process_for(_):
        return ""

    def app_icon(*_):
        return None

    def browse_program():
        return ""

    def installed_apps():
        return []

    def running_apps():
        return []

    def process_list():
        import psutil

        names = sorted({p.info["name"] for p in psutil.process_iter(["name"]) if p.info["name"]}, key=str.lower)
        return [{"name": n, "count": 1, "exe": ""} for n in names]
