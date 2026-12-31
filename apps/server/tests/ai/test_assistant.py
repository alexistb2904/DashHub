import asyncio
import base64
import copy
import hashlib
import json
import os
import stat
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402
from cryptography.hazmat.primitives.hashes import SHA256  # noqa: E402

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.ai import chatgpt, dictation  # noqa: E402
from dashhub.ai.assistant import PROVIDERS, Assistant, address  # noqa: E402
from dashhub.dashboard import deck  # noqa: E402
from dashhub.routes.assistant import routes  # noqa: E402

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def b64(raw):
    return base64.urlsafe_b64encode(raw if isinstance(raw, bytes) else json.dumps(raw).encode()).rstrip(b"=").decode()


def signed(claims, key=KEY, alg="RS256"):
    head = f"{b64({'alg': alg, 'kid': 'k1'})}.{b64(claims)}"
    return f"{head}.{b64(key.sign(head.encode(), padding.PKCS1v15(), SHA256()))}"


def jwks():
    n = KEY.public_key().public_numbers()
    return [{"kid": "k1", "kty": "RSA", "n": b64(n.n.to_bytes(256, "big")), "e": b64(n.e.to_bytes(3, "big"))}]


class Host:
    def __init__(self, http):
        self.http, self.data, self.settings = http, Path(tempfile.mkdtemp()), {"port": 4321}
        self.deck = deck.clean({"pages": [{"id": "p1", "name": "Main", "widgets": [{"id": "w1", "type": "clock", "x": 0, "y": 0, "w": 4, "h": 2}]}]})
        self.state, self.actions, self.controls, self.plugins, self.ran = {}, {"media.play": None}, {}, {}, []

    def manifest(self, admin):
        return {"plugins": []}

    def visible(self, state, role):
        return state

    def set_deck(self, cfg):
        self.deck = deck.clean(cfg)

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}


class Provider:
    """An OpenAI compatible server that plays the answers it is given and keeps what it was asked."""

    def __init__(self):
        self.asked, self.answers, self.headers, self.app = [], [], {}, web.Application()
        self.app.add_routes([web.get("/v1/models", self.models), web.post("/v1/chat/completions", self.answer), web.post("/v1/responses", self.answer)])

    async def models(self, req):
        self.asked.append((req.headers.get("Authorization"), None))
        return web.json_response({"data": [{"id": "small"}, {"id": "no-tools", "supported_parameters": ["temperature"]}, {"id": "big", "name": "Big", "supported_parameters": ["tools"], "reasoning": {"supported_efforts": ["high", "ultra", "low"], "default_effort": "low"}},
                                           {"id": "plain", "supported_parameters": ["tools"]}],
                                  "models": [{"slug": "gpt-a", "display_name": "GPT A", "description": "Fast", "visibility": "list", "default_reasoning_level": "medium",
                                              "supported_reasoning_levels": [{"effort": "medium"}, {"effort": "ultra"}, {"effort": "low"}]}, {"slug": "gpt-b", "visibility": "hide"}]})

    async def answer(self, req):
        self.asked.append((req.headers.get("Authorization"), await req.json()))
        answer = self.answers.pop(0)
        if isinstance(answer, tuple):
            return web.json_response(answer[1], status=answer[0])
        out = web.StreamResponse(headers={"Content-Type": "text/event-stream", **self.headers})
        await out.prepare(req)
        raw = b": keep-alive\n\n" + b"".join(f"data: {json.dumps(e, ensure_ascii=False)}\n\n".encode() for e in answer) + b"data: [DONE]\n\n"
        for i in range(0, len(raw), 7):
            await out.write(raw[i:i + 7])
        return out


def says(text):
    return [{"choices": [{"delta": {"content": part}}]} for part in text]


def calls(*wanted):
    out = []
    for i, (name, arguments) in enumerate(wanted):
        raw = json.dumps(arguments)
        out += [{"choices": [{"delta": {"tool_calls": [{"index": i, "id": f"c{i}", "function": {"name": name, "arguments": ""}}]}}]},
                *({"choices": [{"delta": {"tool_calls": [{"index": i, "function": {"arguments": raw[k:k + 5]}}]}}]} for k in range(0, len(raw), 5))]
    return [*out, {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}]


async def ask(client, text, on_ask=None, **more):
    seen = []
    async with client.post("/api/admin/assistant/chat", json={"text": text, "page": "p1", **more}) as res:
        assert res.status == 200
        async for line in res.content:
            seen.append(json.loads(line))
            if seen[-1].get("state") == "ask" and on_ask is not None:
                if callable(on_ask):
                    on_ask = on_ask()
                assert (await client.post("/api/admin/assistant/answer", json={"id": seen[-1]["id"], "yes": on_ask})).status == 200
    return seen


async def talk(host, assistant, client, provider, base):
    status = await (await client.get("/api/admin/assistant")).json()
    assert status["provider"] is None and not status["connected"] and (await ask(client, "Hi"))[0]["action"] == "settings"
    put = lambda **body: client.put("/api/admin/assistant", json=body)  # noqa: E731
    for bad in ({"provider": "nope"}, {"access": "full"}, {"url": "http://x"}, {"provider": "openrouter", "url": "http://evil.example"}, {"provider": "custom", "url": "file:///etc"},
                {"provider": "custom", "url": "http://a:b@x"}, {"provider": 1}, {"provider": "custom", "effort": "ultra"}, {"secret": "x"}):
        assert (await put(**bad)).status == 400, bad
    status = await (await put(provider="custom", url=f"{base}/v1/chat/completions/", key="sk-secret")).json()
    assert status["providers"]["custom"] == {"url": f"{base}/v1", "model": "", "effort": "", "key": True} and status["connected"] and "sk-secret" not in json.dumps(status)
    assert "sk-secret" in assistant.file.read_text() and (os.name == "nt" or stat.S_IMODE(assistant.file.stat().st_mode) == 0o600)
    assert await (await client.get("/api/admin/assistant/models")).json() == [
        {"value": "small", "label": "small", "about": "", "efforts": ["low", "medium", "high"], "effort": ""},
        {"value": "big", "label": "Big", "about": "", "efforts": ["low", "high"], "effort": "low"}, {"value": "plain", "label": "plain", "about": "", "efforts": [], "effort": ""}]
    assert provider.asked[-1][0] == "Bearer sk-secret" and not assistant.status()["providers"]["custom"]["model"], "the owner picks the model"
    assert (await ask(client, "Hi"))[0]["action"] == "settings"
    await put(model="small", effort="high")
    provider.answers = [says("Hi")]
    await ask(client, "Hi")
    assert provider.asked[-1][1]["reasoning_effort"] == "high" and provider.asked[-1][1]["model"] == "small"
    await put(effort="")
    provider.answers = [says("Hi")]
    await ask(client, "Hi")
    assert "reasoning_effort" not in provider.asked[-1][1]
    assistant.history.clear()

    assert status["access"] == "manual", "nothing changes without a yes until the owner says so"
    first = host.deck
    provider.answers = [calls(("add_widgets", {"page": "p1", "replace": True, "widgets": [{"type": "text", "text": "A"}]}), ("add_widgets", {"page": "p1", "widgets": [{"type": "nope"}]}),
                              ("remove_page", {"page": "p1"}), ("get_deck", {})), says("ok")]
    seen = [e for e in await ask(client, "Redo this page", on_ask=False) if e["type"] == "step"]
    assert host.deck is first and not assistant.undone and [e["state"] for e in seen] == ["ask", "refused", "error", "error", "run", "done"], "a call that can't work asks nobody"
    shown = seen[0]["preview"]
    assert shown["kind"] == "pages" and [w["type"] for w in shown["before"]["widgets"]] == ["clock"] and [w["type"] for w in shown["after"]["widgets"]] == ["text"]
    assert "waits for the owner's yes" in provider.asked[-1][1]["messages"][0]["content"]
    def edited(own):
        def edit():
            cfg = copy.deepcopy(host.deck)
            if own:
                cfg["pages"][0]["widgets"] = []
            else:
                cfg["pages"].append({"id": "p9", "name": "Mine", "widgets": []})
            host.set_deck(cfg)
            return True
        return edit

    for own in (False, True):
        host.deck = first
        provider.answers = [calls(("update_widget", {"id": "w1", "changes": {"x": 6}})), says("ok")]
        seen = [e["state"] for e in await ask(client, "Move it", on_ask=edited(own)) if e["type"] == "step"]
        assert seen == (["ask", "error"] if own else ["ask", "run", "done"]), "a yes is worth nothing once the owner changed what the card shows"
    assert host.deck["pages"][0]["widgets"] == [] and "Nothing was changed" in provider.asked[-1][1]["messages"][-1]["content"]
    host.deck = first
    assistant.undone.clear()
    provider.answers = [[{"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c0", "function": {"name": "add_page", "arguments": '{"name": "Cu'}}]}}]}], says("ok")]
    await ask(client, "Cut", on_ask=True)
    assert host.deck is first and provider.asked[-1][1]["messages"][-2]["tool_calls"][0]["function"]["arguments"] == "{}", "half an argument is not sent back"
    provider.answers = [calls(("add_page", {"name": "Asked"})), says("ok")]
    await ask(client, "A page", on_ask=True)
    provider.answers = [calls(("undo", {})), says("ok")]
    await ask(client, "Undo", on_ask=True)
    assert [p["name"] for p in host.deck["pages"]] == ["Main"]
    assert (await (await put(access="auto")).json())["access"] == "auto"

    provider.answers = [calls(("add_widgets", {"page": "p1", "replace": True, "widgets": [{"type": "text", "text": "Été"}]}), ("add_page", {"name": "Two"})), says("Fait")]
    seen = await ask(client, "Redo this page", selected="w1", fresh=True)
    assert [w["type"] for w in host.deck["pages"][0]["widgets"]] == ["text"] and [p["name"] for p in host.deck["pages"]] == ["Main", "Two"]
    assert [(e["type"], e.get("state")) for e in seen] == [("step", "run"), ("step", "done"), ("step", "run"), ("step", "done"), *[("text", None)] * 4, ("done", None)] and seen[-1]["changed"]
    system, asked = provider.asked[-2][1]["messages"]
    assert system["role"] == "system" and '"id":"w1"' in asked["content"] and "The widget selected on it: w1" in asked["content"] and asked["content"].endswith("The owner asks:\nRedo this page")
    assert '{"name": "DashHub", "mode": "dark"' in system["content"], "the style to follow"
    roles = [m["role"] for m in provider.asked[-1][1]["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "tool"] and "sk-secret" not in json.dumps(provider.asked[-1][1])

    run = ("run_actions", {"actions": [{"do": "media.play"}]})
    provider.answers = [calls(run), says("ok")]
    assert [e.get("state") for e in await ask(client, "Play") if e["type"] == "step"] == ["run", "done"] and len(host.ran) == 1
    host.ran.clear()
    await put(access="manual")
    for yes, ran, state in ((False, 0, "refused"), (True, 1, "done")):
        provider.answers = [calls(run), says("ok")]
        seen = await ask(client, "Play", on_ask=yes)
        assert len(host.ran) == ran and [e.get("state") for e in seen if e["type"] == "step"] == ["ask", *(["run"] if yes else []), state] and not seen[-1]["changed"]
    provider.answers = [calls(("save_automation", {"name": "A", "trigger": {"kind": "start"}, "actions": [{"do": "media.play"}]})), says("ok")]
    seen = await ask(client, "Automate", on_ask=False)
    assert not host.deck["automations"] and seen[0]["preview"]["kind"] == "automations" and seen[0]["preview"]["after"]["actions"] == [{"do": "media.play"}]
    assert (await client.post("/api/admin/assistant/answer", json={"id": "c0", "yes": True})).status == 404

    provider.answers = [calls(("run_actions", {"actions": [{"do": "nope.x"}]})), says("ok")]
    assert [e.get("state") for e in await ask(client, "Play")][:1] == ["error"], "nobody is asked about an action that doesn't exist"

    provider.answers = [calls(run)]
    waiting = asyncio.create_task(ask(client, "Play"))
    for _ in range(200):
        await asyncio.sleep(0.01)
        if assistant.waiting:
            break
    assert (await client.post("/api/admin/assistant/stop")).status == 200
    await asyncio.gather(waiting, return_exceptions=True)
    assert len(host.ran) == 1 and assistant.history[-1]["content"] == "Stopped by the owner." and not assistant.waiting

    provider.answers = [says("Hi")]
    await ask(client, "Hello", fresh=True)
    before = len(assistant.history)
    for answer in ((401, {"error": {"message": "bad key"}}), (404, {"error": "model not found"}), [{"error": {"message": "overloaded"}}], [{"choices": []}], ["nonsense"]):
        provider.answers = [answer]
        seen = await ask(client, "Hello")
        assert seen[0]["type"] == "error" and seen[0]["message"] and seen[-1]["type"] == "done" and len(assistant.history) == before, answer
    provider.answers = [says("Hi")]
    await ask(client, "Hello", fresh=True)
    assert len(assistant.history) == 2
    assistant.history = [{"role": "user", "content": "x" * 100_000}, {"role": "assistant", "content": "a"}] * 3
    provider.answers = [says("Hi")]
    await ask(client, "Hello")
    assert len(assistant.history) == 2 and assistant.history[0]["role"] == "user"
    await sparing(host, assistant, client, provider, put)

    await put(url=f"{base}/other")
    assert not assistant.status()["providers"]["custom"]["key"], "a key never follows to another address"


async def sparing(host, assistant, client, provider, put):
    """What a conversation costs: a start that never changes, no lookup paid twice, and the count of all of it."""
    spent = lambda read, cached, written: [{"choices": [], "usage": {"prompt_tokens": read, "completion_tokens": written, "prompt_tokens_details": {"cached_tokens": cached}}}]  # noqa: E731
    sent = lambda: provider.asked[-1][1]  # noqa: E731
    await put(access="auto")
    provider.answers = [[*calls(("get_deck", {})), *spent(1000, 0, 20)], [*says("Which?"), *spent(1200, 1000, 5)]]
    seen = await ask(client, "Help", fresh=True)
    assert [e for e in seen if e["type"] == "usage"] == [{"type": "usage", "input": 1000, "cached": 0, "output": 20}, {"type": "usage", "input": 1200, "cached": 1000, "output": 25}]
    first = sent()["messages"]
    provider.answers = [calls(("add_page", {"name": "Spare"})), says("Done")]
    await ask(client, "The first")
    assert sent()["messages"][:4] == first and sent()["messages"][5]["content"] == "The pages have not changed.\n\nThe owner asks:\nThe first", "a question of the AI keeps what led to it"
    provider.answers = [says("Hi")]
    await ask(client, "Thanks")
    system, *told, last = sent()["messages"]
    assert system == first[0] and "Spare (" in last["content"], "the start stays the same while the pages change"
    assert told == [{"role": "user", "content": "Help"}, {"role": "assistant", "content": "Which?"}, {"role": "user", "content": "The first"}, {"role": "assistant", "content": "Done"}]
    assert assistant.used == {"input": 1200, "cached": 1000, "output": 25}

    provider.answers = [calls(("get_page", {"page": f"none{n}"})) for n in range(9)]
    seen = await ask(client, "Loop", fresh=True)
    assert len(provider.answers) == 4 and seen[-2]["type"] == "error" and assistant.used["input"] == 0, "calls that keep failing stop"
    provider.answers = [(400, {"error": {"message": "stream_options is not supported"}}), says("Hi"), says("Hi")]
    assert (await ask(client, "Hi", fresh=True))[0]["type"] == "text" and "stream_options" not in sent()
    await ask(client, "Hi")
    assert "stream_options" not in sent() and not provider.answers

    PROVIDERS["openrouter"]["url"] = PROVIDERS["custom"]["url"] or assistant.cfg["providers"]["custom"]["url"]
    await put(provider="openrouter", key="k", model="anthropic/claude")
    thoughts = [{"type": "reasoning.text", "index": 0, "text": "a", "signature": None}, {"type": "reasoning.text", "index": 0, "text": "b", "signature": "s"}, {"type": "reasoning.encrypted", "index": 1, "data": "x"}]
    provider.answers = [[{"choices": [{"delta": {"reasoning_details": [t]}}]} for t in thoughts] + calls(("get_deck", {})), says("Hi")]
    await ask(client, "Hi", fresh=True)
    assert sent()["cache_control"] == {"type": "ephemeral"} and sent()["session_id"] == assistant.thread and "stream_options" not in sent()
    assert sent()["messages"][2]["reasoning_details"] == [{"type": "reasoning.text", "index": 0, "text": "ab", "signature": "s"}, thoughts[2]]
    await put(model="openai/gpt")
    provider.answers = [says("Hi")]
    await ask(client, "Hi")
    assert "cache_control" not in sent()
    await put(provider="custom", access="manual")


async def plan(host, assistant, client, provider, base):
    tokens, claims, form, waiting = [], {}, [], []

    async def token(req):
        form.append(dict(await req.post()))
        waiting.append(assistant.status()["chatgpt"]["waiting"])
        answer = tokens.pop(0)
        return web.json_response(answer[1], status=answer[0])

    async def well_known(_):
        return web.json_response({"jwks_uri": f"{chatgpt.ISSUER}/jwks", "revocation_endpoint": f"{chatgpt.ISSUER}/revoke"})

    async def keys(_):
        return web.json_response({"keys": jwks()})

    async def revoke(req):
        form.append(dict(await req.post()))
        return web.json_response({})

    issuer = web.Application()
    issuer.add_routes([web.post("/api/accounts/oauth/token", token), web.get("/.well-known/openid-configuration", well_known), web.get("/jwks", keys), web.post("/revoke", revoke)])
    async with TestServer(issuer) as server:
        chatgpt.ISSUER = str(server.make_url("")).rstrip("/")
        PROVIDERS["chatgpt"]["url"] = f"{base}/v1"

        async def attempt(change=None, scope=chatgpt.SCOPE, other=False, **query):
            asked = parse_qs(urlsplit((await (await client.post("/api/admin/assistant/chatgpt", json={"other": other})).json())["url"]).query)
            now = {"iss": chatgpt.ISSUER, "aud": "oaiapp_1", "exp": time.time() + 600, "nonce": asked["nonce"][0], "sub": "u1", "email": "a@b.c", **(change or {})}
            claims.update(now)
            tokens[:] = [(200, {"access_token": "at1", "refresh_token": "rt1", "id_token": signed(now), "expires_in": 3600, "scope": scope})]
            answer = {k: v for k, v in {"code": "c", "state": asked["state"][0], "client_id": "oaiapp_1", **query}.items() if v is not None}
            res = await client.get(chatgpt.CALLBACK, params=answer)
            return res.status, asked

        for change, more in (({"nonce": "x"}, {}), ({"aud": "other"}, {}), ({"iss": "https://evil.example"}, {}), ({"exp": 1}, {}), (None, {"state": "x"}), (None, {"client_id": None}),
                             (None, {"client_id": "dynamic_agent_client"}), (None, {"scope": "openid"}), (None, {"error": "access_denied", "code": None})):
            assert (await attempt(change, **more))[0] == 400 and not assistant.status()["chatgpt"]["signed_in"], (change, more)
        forged = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        for token_ in (signed(claims, forged), signed(claims, alg="none"), "a.b", ""):
            try:
                chatgpt.read_id_token(token_, jwks(), "oaiapp_1", claims["nonce"])
                raise AssertionError("a token OpenAI did not sign was accepted")
            except chatgpt.SignInError:
                pass

        code, asked = await attempt()
        assert waiting[-1] and not assistant.status()["chatgpt"]["waiting"], "the page keeps looking until the sign-in is over"
        assert code == 200 and asked["client_id"] == ["dynamic_agent_client"] and asked["agent_name_hint"] == ["DashHub"] and asked["redirect_uri"] == [f"http://127.0.0.1:4321{chatgpt.CALLBACK}"]
        assert b64(hashlib.sha256(form[-1]["code_verifier"].encode()).digest()) == asked["code_challenge"][0] and form[-1]["client_id"] == "oaiapp_1"
        assert (await client.get(chatgpt.CALLBACK, params={"code": "c", "state": asked["state"][0], "client_id": "oaiapp_1"})).status == 400, "a callback works once"
        shown = json.dumps(assistant.status())
        assert assistant.status()["chatgpt"]["signed_in"] and not any(secret in shown for secret in ("at1", "rt1", "oaiapp_1"))

        await client.put("/api/admin/assistant", json={"provider": "chatgpt"})
        assert await (await client.get("/api/admin/assistant/models")).json() == [{"value": "gpt-a", "label": "GPT A", "about": "Fast", "efforts": ["low", "medium"], "effort": "medium"}] and provider.asked[-1][0] == "Bearer at1"
        await client.put("/api/admin/assistant", json={"access": "auto", "model": "gpt-a", "effort": "low"})
        reasoning = {"type": "reasoning", "id": "r1", "encrypted_content": "zz"}
        call = {"type": "function_call", "name": "add_page", "namespace": "dashhub", "call_id": "k1", "arguments": '{"name": "Plan"}'}
        paid = {"input_tokens": 50, "input_tokens_details": {"cached_tokens": 40}, "output_tokens": 7}
        done = lambda *items: [*({"type": "response.output_item.done", "item": i} for i in items), {"type": "response.completed", "response": {"usage": paid}}]  # noqa: E731
        provider.answers = [done(reasoning, call), [{"type": "response.output_text.delta", "delta": "Done"}, *done({"type": "message", "role": "assistant", "content": []})]]
        assistant.chatgpt.saved["expires_at"] = 0
        tokens[:] = [(200, {"access_token": "at2", "refresh_token": "rt2", "expires_in": 3600})]
        seen = await ask(client, "A page")
        assert host.deck["pages"][-1]["name"] == "Plan" and seen[-1]["changed"] and form[-1]["refresh_token"] == "rt1" and assistant.chatgpt.saved["refresh_token"] == "rt2"
        auth, body = provider.asked[-1]
        assert auth == "Bearer at2" and body["store"] is False and body["input"][2:4] == [reasoning, call] and body["input"][4]["type"] == "function_call_output"
        assert body["input"][0]["role"] == "developer" and "instructions" not in body and body["prompt_cache_key"] == assistant.thread
        assert [e for e in seen if e["type"] == "usage"][-1] == {"type": "usage", "input": 20, "cached": 80, "output": 14}
        assert body["model"] == "gpt-a" and body["reasoning"] == {"effort": "low"}
        assert body["tools"][0]["type"] == "namespace" and all(t["strict"] is False for t in body["tools"][0]["tools"]) and not any(i.get("role") == "system" for i in body["input"])

        provider.answers = [(429, {"error": {"code": "subscription_sharing_usage_limit_exceeded", "message": "limit"}})]
        assert (await ask(client, "More"))[0]["action"] == "usage"
        provider.answers = [[{"type": "response.failed", "response": {"error": {"code": "server_error", "message": "broken"}}}]]
        assert "broken" in (await ask(client, "More"))[0]["message"]
        provider.answers = [[{"type": "response.output_item.done", "item": call}]]
        assert (await ask(client, "More"))[0]["type"] == "error" and host.deck["pages"][-1]["name"] == "Plan" and len(host.deck["pages"]) == 4, "a cut answer runs nothing"

        usage = lambda: client.get("/api/admin/assistant/chatgpt/usage")  # noqa: E731
        soon, account = int(time.time()) + 900, {"email": "A@b.c"}

        async def codex(method):
            if method == "account/read":
                return {"account": account and {"type": "chatgpt", **account}}
            return {"rateLimits": {"primary": {"usedPercent": 34, "windowDurationMins": 300, "resetsAt": soon}, "secondary": {"usedPercent": 12.6, "windowDurationMins": 10080, "resetsAt": 1}}}

        real, chatgpt.codex_app.call = chatgpt.codex_app.call, codex
        for account, wanted in (({"email": "other@b.c"}, {}), (None, {}), ({"email": "A@b.c"}, {"five_hour": {"percent": 34, "resets_at": soon}})):
            assistant.chatgpt.limits_at = 0
            assert await (await usage()).json() == wanted, "only the limits of the same account, in a window that still runs"
        chatgpt.codex_app.call = real
        provider.headers = {"x-codex-primary-used-percent": "41.2", "x-codex-primary-window-minutes": "10080", "x-codex-primary-reset-at": str(soon), "x-codex-secondary-used-percent": "x"}
        provider.answers = [done({"type": "message", "role": "assistant", "content": []})]
        await ask(client, "More")
        assert await (await usage()).json() == {"week": {"percent": 41, "resets_at": soon}}

        assert (await attempt({"sub": "someone"}))[0] == 400 and (await attempt(client_id="oaiapp_2"))[0] == 400 and (await attempt(client_id=None))[0] == 200
        assistant.chatgpt.saved["expires_at"] = 0
        tokens[:] = [(500, {})]
        assert (await ask(client, "More"))[0]["type"] == "error" and assistant.status()["chatgpt"]["signed_in"], "a passing failure keeps the sign-in"
        tokens[:] = [(400, {"error": "invalid_grant"})]
        assert (await ask(client, "More"))[0]["type"] == "error" and not assistant.status()["chatgpt"]["signed_in"]
        assert (await attempt())[0] == 200
        assert not (await (await client.delete("/api/admin/assistant/chatgpt")).json())["chatgpt"]["signed_in"] and form[-1]["token"] == "rt1"
        assert not {"access_token", "refresh_token", "id_token", "email"} & set(json.loads(assistant.file.read_text())["chatgpt"]) and assistant.chatgpt.saved["host_id"] == asked["ext_agent_host_id"][0]
        code, asked = await attempt({"sub": "u2", "aud": "oaiapp_2"}, other=True, client_id="oaiapp_2")
        assert code == 200 and asked["client_id"] == ["dynamic_agent_client"] and assistant.chatgpt.saved["subject"] == "u2"

        PROVIDERS["openai"]["url"] = f"{base}/v1"
        await client.put("/api/admin/assistant", json={"provider": "openai", "key": "sk-o", "model": "gpt-a"})
        provider.answers = [done({**call, "namespace": None, "arguments": '{"name": "Key"}'}), done({"type": "message", "role": "assistant", "content": []})]
        await ask(client, "A page")
        auth, body = provider.asked[-1]
        assert auth == "Bearer sk-o" and host.deck["pages"][-1]["name"] == "Key" and body["input"][-1]["type"] == "function_call_output"
        assert "reasoning" not in body and all(t["type"] == "function" for t in body["tools"])
        await client.put("/api/admin/assistant", json={"provider": "chatgpt"})

        client.app["settings"]["_server"] = True
        assert (await client.post("/api/admin/assistant/chatgpt", json={})).status == 403
        del client.app["settings"]["_server"]


async def speech(assistant, client):
    good, files = b"model" * 1000, web.Application()

    async def send(req):
        return web.Response(body=good)

    files.add_routes([web.get("/{name}", send)])
    async with TestServer(files) as server:
        real = dict(dictation.MODELS)
        for name, sha in (("nemotron", hashlib.sha256(good).hexdigest()), ("whisper-base", hashlib.sha256(good).hexdigest()), ("whisper-small", "0" * 64), ("tinyasr-fr", hashlib.sha256(good).hexdigest())):
            dictation.MODELS[name] = {**real[name], "url": str(server.make_url(f"/{name}")), "size": len(good), "sha256": sha}

        async def install(name):
            res = await client.post("/api/admin/assistant/dictation", json={"model": name, "confirmed": True})
            await assistant.dictation.task
            return res.status

        assert (await client.post("/api/admin/assistant/dictation", json={"model": "nemotron"})).status == 400, "nothing downloads without a yes"
        assert (await client.post("/api/admin/assistant/dictation", json={"model": "../x", "confirmed": True})).status == 400
        assert (await client.post("/api/admin/assistant/dictation/text", data=b"\0" * 16)).status == 409
        assert await install("nemotron") == 200 and assistant.dictation.installed() == "nemotron"
        await install("whisper-small")
        assert assistant.dictation.installed() == "nemotron" and assistant.dictation.error, "a wrong file never replaces the model in use"
        await install("tinyasr-fr")
        assert [f.name for f in assistant.dictation.folder.iterdir()] == ["tinyasr-fr.tzf.gz"]
        assert (await client.post("/api/admin/assistant/dictation/text", data=b"\0" * 16)).status == 409 and assistant.dictation.model is None, "a broken model fails and is let go"
        await install("whisper-base")
        assert [f.name for f in assistant.dictation.folder.iterdir()] == ["whisper-base.gguf"]
        assistant.dictation._transcribe = lambda name, pcm: f"{name} {len(pcm)}"
        assert await (await client.post("/api/admin/assistant/dictation/text", data=b"\0" * 3_000_000)).json() == {"text": "whisper-base 3000000"}
        assert (await client.post("/api/admin/assistant/dictation/text", data=b"\0" * 5)).status == 400
        assert (await client.post("/api/admin/assistant/dictation/text", data=b"\0" * (dictation.MAX_SECONDS * dictation.RATE * 4 + 4))).status == 413
        assert (await (await client.delete("/api/admin/assistant/dictation")).json())["dictation"]["installed"] is None and not list(assistant.dictation.folder.iterdir())
        dictation.MODELS.update(real)


async def main():
    assert address(" http://127.0.0.1:8080/v1/ ") == "http://127.0.0.1:8080/v1"
    provider = Provider()
    async with aiohttp.ClientSession() as http, TestServer(provider.app) as server:
        host, app = Host(http), web.Application()
        assistant = app["assistant"] = Assistant(host)
        app["settings"] = host.settings
        app.add_routes(routes)
        base = str(server.make_url("")).rstrip("/")
        async with TestClient(TestServer(app)) as client:
            await talk(host, assistant, client, provider, base)
            await plan(host, assistant, client, provider, base)
            await speech(assistant, client)
        again = Assistant(SimpleNamespace(data=host.data, settings=host.settings, http=http))
        assert again.cfg == assistant.cfg
        await assistant.close()
    print("assistant ok")


asyncio.run(main())
