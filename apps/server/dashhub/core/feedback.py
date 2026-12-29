"""Private feedback receipts belong to the desktop installation, not its screens."""
import asyncio
import json
import os
import re
import sys
import time
import webbrowser

import aiohttp

from . import i18n
from ..platform import overlay
from ..extensions.market import MARKET
from .paths import DATA, read_json

FILE = DATA / "feedback-inbox.json"
KEEP = 60
LIFETIME = 90 * 86400
MAX_REPLIES = 20
POLL = 10 * 60
CLICKABLE = 24 * 3600
MAX_REPLY_BODY = 4 * 1024 * 1024
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
TIMEOUT = aiohttp.ClientTimeout(total=15)


def valid_ticket(ticket):
    return (isinstance(ticket, dict) and type(ticket.get("id")) is int and ticket["id"] > 0
            and isinstance(ticket.get("token"), str) and TOKEN.fullmatch(ticket["token"]))


def local_tickets():
    rows = read_json(FILE, [])
    if not isinstance(rows, list):
        return []
    cutoff = time.time() - LIFETIME
    return [row for row in rows[:KEEP] if valid_ticket(row) and isinstance(row.get("sent"), (int, float))
            and row["sent"] >= cutoff]


def save(rows):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), "w", encoding="utf-8") as writer:
        json.dump(rows[:KEEP], writer, ensure_ascii=False)
    tmp.replace(FILE)


def remember(ticket, text):
    if not valid_ticket(ticket):
        return False
    rows = local_tickets()
    if any(row["id"] == ticket["id"] for row in rows):
        return True
    save([{"id": ticket["id"], "token": ticket["token"], "text": text, "sent": time.time(), "seen": 0}, *rows])
    return True


async def request(path, payload):
    async with aiohttp.ClientSession(timeout=TIMEOUT) as http:
        async with http.post(f"{MARKET}/api/v1/feedback{path}", json=payload, allow_redirects=False) as response:
            if response.status != 200:
                return response.status, {}
            limit = 0
            chunks = []
            async for chunk in response.content.iter_chunked(64 * 1024):
                limit += len(chunk)
                if limit > MAX_REPLY_BODY:
                    return 502, {}
                chunks.append(chunk)
            try:
                result = json.loads(b"".join(chunks))
            except (ValueError, UnicodeError):
                return 502, {}
            return (200, result) if isinstance(result, dict) else (502, {})


async def send(payload):
    status, data = await request("", {**payload, "receipt": True})
    if status != 200:
        return status, False
    try:
        return status, remember(data.get("ticket"), payload["text"])
    except OSError:
        # The site already accepted the suggestion; don't invite a duplicate send.
        return status, False


async def inbox(rows, detail=False):
    if not rows:
        return {"tickets": [], "replies": []}
    status, body = await request("/inbox", {"receipts": [row["token"] for row in rows], "detail": detail, "conversation": True})
    if status != 200 or not isinstance(body.get("tickets"), list):
        raise OSError("feedback inbox unavailable")
    return body


async def listing():
    rows = local_tickets()
    data = await inbox(rows)
    totals = {ticket.get("id"): ticket for ticket in data["tickets"] if isinstance(ticket, dict) and type(ticket.get("id")) is int}
    returned = []
    for row in rows:
        remote = totals.get(row["id"])
        if not remote:
            continue
        count = remote.get("count")
        if type(count) is not int or not 0 <= count <= MAX_REPLIES:
            continue
        returned.append({"id": row["id"], "text": row["text"], "sent": row["sent"], "count": count,
                         "status": remote.get("status"), "open": remote.get("open") is True, "unread": count > row.get("seen", 0)})
    return {"tickets": returned, "unread": sum(1 for row in returned if row["unread"])}


async def thread(ticket_id):
    row = next((row for row in local_tickets() if row["id"] == ticket_id), None)
    if row is None:
        return None
    data = await inbox([row], detail=True)
    if not data["tickets"] or not isinstance(data["tickets"][0], dict) or data["tickets"][0].get("id") != ticket_id:
        return None
    replies = data.get("replies") or []
    if not isinstance(replies, list) or not all(isinstance(reply, dict) for reply in replies) or len(replies) > 2 * MAX_REPLIES:
        raise OSError("invalid feedback replies")
    received = sum(1 for reply in replies if not reply.get("mine"))
    rows = local_tickets()
    for entry in rows:
        if entry["id"] == ticket_id and received > entry.get("seen", 0):
            entry["seen"] = received
            save(rows)
            break
    ticket = data["tickets"][0]
    return {"text": row["text"], "sent": row["sent"], "status": ticket.get("status"), "open": ticket.get("open") is True,
            "closesAt": ticket.get("closesAt"), "replies": replies}


async def answer(ticket_id, text):
    row = next((row for row in local_tickets() if row["id"] == ticket_id), None)
    if row is None:
        return 409
    status, _ = await request("/reply", {"receipt": row["token"], "text": text})
    return status


async def unannounced():
    """The replies nobody was told about yet, each one returned a single time, even across restarts."""
    rows = local_tickets()
    counts = {ticket.get("id"): ticket.get("count") for ticket in (await inbox(rows))["tickets"] if isinstance(ticket, dict)}
    found = []
    for row in rows:
        count = counts.get(row["id"])
        if type(count) is not int or count <= max(row.get("seen", 0), row.get("told", 0)):
            continue
        replies = [reply for reply in (await inbox([row], detail=True)).get("replies") or [] if isinstance(reply, dict) and not reply.get("mine")]
        latest = local_tickets()
        entry = next((entry for entry in latest if entry["id"] == row["id"]), None)
        if not replies or entry is None or entry.get("seen", 0) >= count:
            continue
        entry["told"] = count
        save(latest)
        text = " ".join(str(replies[-1].get("text") or row["text"]).split())
        found.append(text if len(text) <= 200 else text[:199] + "…")
    return found


def show_inbox(host):
    if host.managed:
        print("DASHHUB " + json.dumps({"event": "feedback"}), file=sys.__stdout__, flush=True)
    else:
        webbrowser.open(f"http://127.0.0.1:{host.settings['port']}/edit#feedback")


async def announce(host, body, desktop):
    title = i18n.t("core.feedback_new_reply")
    # The text is only for screens that may control the PC. The others just learn that a reply came.
    host.notify("DashHub", title, body, safe="")
    if not desktop:
        return
    try:
        await overlay.notify(title, body, on_answer=lambda _: show_inbox(host), seconds=CLICKABLE,
                             port=host.settings["port"] if host.managed else None, tap=i18n.t("core.feedback_read_reply"))
    except Exception as e:
        print(f"Feedback notification: {e!r}", flush=True)


async def watch(host, desktop):
    await asyncio.sleep(20)
    while True:
        try:
            for body in await unannounced():
                await announce(host, body, desktop)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            pass
        await asyncio.sleep(POLL)
