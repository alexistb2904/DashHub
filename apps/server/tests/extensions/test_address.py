import sys
from pathlib import Path
from urllib.parse import urlsplit

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.toolkit.address import local, server_url  # noqa: E402

# Address, accepted by the strict rule (local), accepted by the loose one (server_url).
RULES = [
    ("http://nas:8080", True, True),
    ("http://nas.lan", True, True),
    ("http://192.168.1.10:3000", True, True),
    ("http://[fd00::2]:8096", True, True),
    ("http://nas.tail1234.ts.net", True, True),
    ("http://100.101.102.103", True, False),
    ("http://100.128.0.1", False, False),
    ("http://8.8.8.8", False, False),
    ("http://a.example.com", False, True),
]
for url, strict, loose in RULES:
    assert (local(urlsplit(url).hostname), bool(server_url(url))) == (strict, loose), url

assert server_url(" https://a.example.com/base/ ") == "https://a.example.com/base"
assert not any(map(server_url, (None, "", "nas:80", "ftp://nas", "https://u:p@nas", "https://nas?a=1", "https://nas#a", "https://[bad")))
print("ok")
