"""Sends several values and a banner to DashHub, with the standard library only.

Usage: python push.py http://127.0.0.1:<port> [webhook key]
The key is only needed from another machine.
"""
import json
import sys
import urllib.request


def post(url, body, key=None):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    request = urllib.request.Request(url, json.dumps(body).encode(), headers, method="POST")
    with urllib.request.urlopen(request, timeout=10) as answer:
        return json.load(answer)


def main(address, key=None):
    values = {"cpu": 41, "ram": {"value": 63, "unit": "%", "progress": 63}, "visitors": {"add": 1}}
    print(post(f"{address}/api/push", values, key))
    print(post(f"{address}/api/notify", {"title": "Backup", "text": "Finished", "level": "ok"}, key))


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), *sys.argv[2:3])
