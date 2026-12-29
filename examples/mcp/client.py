"""Talks to DashHub as an AI app does, with the standard library only.

Usage: python client.py "<address>" [tool] [arguments as JSON]
The address, with its key, is under the AI assistants extension in Editor > Extensions. It answers this computer only.
Without a tool, it lists those the extension's access setting allows.
"""
import itertools
import json
import sys
import urllib.request

ids = itertools.count(1)


def call(address, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "id": next(ids), "method": method, "params": params or {}}).encode()
    request = urllib.request.Request(address, body, {"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=20) as answer:
        reply = json.load(answer)
    if "error" in reply:
        raise SystemExit(reply["error"]["message"])
    return reply["result"]


def main(address, tool=None, arguments="{}"):
    call(address, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "example", "version": "1"}})
    if not tool:
        for found in call(address, "tools/list")["tools"]:
            print(f"{found['name']}: {found['description'].splitlines()[0]}")
        return
    for part in call(address, "tools/call", {"name": tool, "arguments": json.loads(arguments)})["content"]:
        print(part.get("text", part["type"]))


if __name__ == "__main__":
    main(*sys.argv[1:4])
