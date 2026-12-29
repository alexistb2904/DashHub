import asyncio
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import sys

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.core import feedback


async def run():
    token = "A" * 43
    other = "B" * 43
    with tempfile.TemporaryDirectory() as temp, patch.object(feedback, "FILE", Path(temp) / "feedback.json"):
        remote = AsyncMock(side_effect=[
            (200, {"ok": True, "ticket": {"id": 13, "token": token}}),
            (200, {"tickets": [{"id": 13, "status": "already_available", "count": 1}]}),
            (200, {"tickets": [{"id": 13, "status": "already_available", "count": 1}],
                   "replies": [{"id": 3, "text": "Open settings", "links": ["https://example.com/help"], "images": ["data"]}]}),
            (200, {"tickets": [{"id": 13, "status": "already_available", "count": 1}]}),
            (200, {"ok": True}),  # Older marketplace.
        ])
        with patch.object(feedback, "request", remote):
            assert await feedback.listing() == {"tickets": [], "unread": 0}
            remote.assert_not_called()
            assert await feedback.send({"text": "Can this be done?"}) == (200, True)
            assert feedback.local_tickets()[0]["token"] == token
            listing = await feedback.listing()
            assert listing["unread"] == 1 and token not in str(listing)
            assert await feedback.thread(32) is None
            thread = await feedback.thread(13)
            assert thread["replies"][0]["links"] == ["https://example.com/help"]
            assert token not in str(thread) and other not in str(thread)
            assert await feedback.listing() == {"tickets": [{**listing["tickets"][0], "unread": False}], "unread": 0}
            assert await feedback.send({"text": "Old market"}) == (200, False)
            assert remote.await_args_list[0].args[1]["receipt"] is True
            assert remote.await_args_list[2].args[1] == {"receipts": [token], "detail": True, "conversation": True}
            assert thread["open"] is False
        talk = AsyncMock(side_effect=[
            (200, {"ok": True}),
            (200, {"tickets": [{"id": 13, "status": "open", "count": 2, "open": True, "closesAt": "2027-01-20T10:00:00Z"}],
                   "replies": [{"id": 3, "text": "Open settings"}, {"id": 4, "mine": True, "text": "Which one?"}, {"id": 5, "text": "Display"}]}),
            (200, {"tickets": [{"id": 13, "status": "replied", "count": 3, "open": True}]}),
            (409, {}),
        ])
        with patch.object(feedback, "request", talk):
            assert await feedback.answer(13, "Which one?") == 200
            assert talk.await_args_list[0].args == ("/reply", {"receipt": token, "text": "Which one?"})
            thread = await feedback.thread(13)
            assert thread["open"] and thread["closesAt"] and [bool(r.get("mine")) for r in thread["replies"]] == [False, True, False]
            assert feedback.local_tickets()[0]["seen"] == 2, "their own message is not an unread reply"
            assert (await feedback.listing())["unread"] == 1
            assert await feedback.answer(13, "Too late") == 409
            assert await feedback.answer(32, "Not mine") == 409 and talk.await_count == 4
        shown, toasts = [], []
        host = SimpleNamespace(managed=False, settings={"port": 4000}, notify=lambda *a, **k: shown.append((a, k)))

        async def toast(*a, **k):
            toasts.append((a, k))

        fresh = {"tickets": [{"id": 13, "status": "replied", "count": 3, "open": True}]}
        news = AsyncMock(side_effect=[(200, fresh), (200, {**fresh, "replies": [{"text": "Old"}, {"text": "New\n" + "x" * 300}, {"mine": True, "text": "Mine"}]}), (200, fresh)])
        with patch.object(feedback, "request", news), patch.object(feedback.overlay, "notify", toast):
            for body in await feedback.unannounced():
                await feedback.announce(host, body, desktop=True)
            assert len(shown) == len(toasts) == 1 and shown[0][0][2].startswith("New x") and len(shown[0][0][2]) == 200
            assert shown[0][1] == {"safe": ""}, "a view-only screen does not show the text"
            assert await feedback.unannounced() == [], "a reply is announced once"
            await feedback.announce(host, "On a server", desktop=False)
            assert len(shown) == 2 and len(toasts) == 1
        with patch.object(feedback.webbrowser, "open") as browser:
            toasts[0][1]["on_answer"](0)
            browser.assert_called_once_with("http://127.0.0.1:4000/edit#feedback")
        assert not feedback.remember({"id": 99, "token": "short"}, "Invalid")
        with patch.object(feedback.time, "time", return_value=feedback.time.time() + feedback.LIFETIME + 1):
            assert feedback.local_tickets() == []
    print("Feedback inbox: receipt isolation, reply, unread tracking, conversation, notifications, older-market fallback and expiry pass")


asyncio.run(run())
