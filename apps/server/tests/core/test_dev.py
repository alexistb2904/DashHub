import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

import dev

with tempfile.TemporaryDirectory() as tmp:
    dev.ROOT = Path(tmp).resolve()
    plugin = dev.ROOT / "plugins" / "demo" / "plugin.py"
    plugin.parent.mkdir(parents=True)
    plugin.write_text("a = 1", encoding="utf-8")
    before = dev.sources()
    assert list(before) == [plugin], before
    (plugin.parent / "test_demo.py").write_text("", encoding="utf-8")
    (plugin.parent / "widget.js").write_text("", encoding="utf-8")
    assert dev.sources() == before, "a test or a widget must not restart the server"
    os.utime(plugin, (1, 1))
    assert dev.sources() != before, "an edited extension must restart the server"

with socket.socket() as busy:
    busy.bind(("127.0.0.1", 0))
    busy.listen()
    assert dev.taken(busy.getsockname()[1])

process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
dev.stop(process)
assert process.poll() is not None

print("dev: ok")
