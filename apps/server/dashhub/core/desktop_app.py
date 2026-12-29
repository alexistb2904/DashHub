"""What the server tells the desktop app that started it: one line of JSON after a prefix, read by apps/desktop/src-tauri/src/main.rs."""
import json
import sys


def line(event):
    return "DASHHUB " + json.dumps(event)


def tell(event):
    print(line(event), file=sys.__stdout__, flush=True)
