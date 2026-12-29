"""Sign in with ChatGPT: the owner's plan pays for the assistant. https://developers.openai.com/siwc/token-sharing-open-source"""
import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from urllib.parse import urlencode

import aiohttp

from . import codex_app
from ..core import i18n

ISSUER = "https://auth.openai.com"
API = "https://api.openai.com/v1"
CALLBACK = "/api/admin/assistant/chatgpt/callback"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
SCOPE = f"openid profile email offline_access resource.invoke {PLAN_SCOPE}"
NEW_CLIENT = "dynamic_agent_client"
ENDED = {"invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused"}
ATTEMPT_TTL = 600
WINDOWS = {300: "five_hour", 10080: "week"}
USAGE_TTL = 60
TOKENS = ("access_token", "refresh_token", "expires_at")


class SignInError(RuntimeError):
    pass


def _decode(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def read_id_token(token, keys, client_id, nonce, now=None):
    """The claims of an ID token OpenAI signed for this client and this attempt."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    from cryptography.hazmat.primitives.hashes import SHA256

    try:
        head, body, signature = token.split(".")
        header, claims = json.loads(_decode(head)), json.loads(_decode(body))
        key = next(k for k in keys if k.get("kid") == header["kid"] and k.get("kty") == "RSA")
        if header["alg"] != "RS256":
            raise ValueError("algorithm")
        public = rsa.RSAPublicNumbers(*(int.from_bytes(_decode(key[n]), "big") for n in "en")).public_key()
        public.verify(_decode(signature), f"{head}.{body}".encode(), padding.PKCS1v15(), SHA256())
        audience = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
        if (claims["iss"] != ISSUER or client_id not in audience or claims["exp"] < (now or time.time()) - 60
                or not hmac.compare_digest(str(claims.get("nonce")), nonce) or not claims["sub"]):
            raise ValueError("claims")
    except (ValueError, KeyError, TypeError, StopIteration, InvalidSignature) as e:
        raise SignInError(i18n.t("core.assistant_sign_in_failed")) from e
    return claims


def read_limits(rows):
    """How much of each window of the plan is used, from (minutes, percent, end) rows."""
    out = {}
    for minutes, percent, ends in rows:
        try:
            if name := WINDOWS.get(int(minutes)):
                out[name] = {"percent": min(100, max(0, round(float(percent)))), "resets_at": int(ends or 0)}
        except (TypeError, ValueError):
            continue
    return out


class ChatGPT:
    """`saved` is its part of the assistant's file, `save` writes that file."""

    def __init__(self, http, saved, save):
        self.http, self.saved, self.save = http, saved, save
        self.attempt = None
        self.finishing = False
        self.error = None
        self.lock = asyncio.Lock()
        self.limits, self.limits_at = {}, 0

    def status(self):
        waiting = self.finishing or bool(self.attempt and time.time() - self.attempt["at"] < ATTEMPT_TTL)
        return {"signed_in": bool(self.saved.get("refresh_token")), "email": self.saved.get("email") or "", "waiting": waiting, "error": self.error,
                "known": bool(self.saved.get("client_id"))}

    def heard(self, headers):
        """The limits an answer of OpenAI carries, when it does."""
        found = read_limits([headers.get(f"x-codex-{slot}-{part}") for part in ("window-minutes", "used-percent", "reset-at")] for slot in ("primary", "secondary"))
        if found:
            self.limits, self.limits_at = found, time.time()

    async def usage(self):
        """The official sign-in gives no usage. Codex on this PC does, and the limits are the account's, so its numbers count when it uses the same one."""
        if self.saved.get("refresh_token") and time.time() - self.limits_at > USAGE_TTL:
            self.limits_at = time.time()
            subject = self.saved.get("subject")
            try:
                who, found = await asyncio.gather(codex_app.call("account/read"), codex_app.call("account/rateLimits/read"))
                email = str((who.get("account") or {}).get("email") or "").lower()
                if email and email == str(self.saved.get("email") or "").lower() and subject == self.saved.get("subject"):
                    slots = found.get("rateLimits") or {}
                    self.limits = read_limits([slot.get(k) for k in ("windowDurationMins", "usedPercent", "resetsAt")]
                                              for slot in (slots.get("primary"), slots.get("secondary")) if isinstance(slot, dict)) or self.limits
            except (OSError, RuntimeError, ValueError, AttributeError, asyncio.TimeoutError):
                pass
        return {name: window for name, window in self.limits.items() if not window["resets_at"] or window["resets_at"] > time.time()}

    def begin(self, port, other=False):
        host = self.saved.setdefault("host_id", f"urn:uuid:{uuid.uuid4()}")
        self.save()
        known, verifier = None if other else self.saved.get("client_id"), secrets.token_urlsafe(64)
        self.error = None
        self.attempt = {"at": time.time(), "state": secrets.token_urlsafe(32), "nonce": secrets.token_urlsafe(32), "verifier": verifier,
                        "client_id": known, "redirect_uri": f"http://127.0.0.1:{port}{CALLBACK}"}
        query = {"client_id": known or NEW_CLIENT, "ext_agent_host_id": host, "response_type": "code", "redirect_uri": self.attempt["redirect_uri"],
                 "scope": SCOPE, "resource": API, "state": self.attempt["state"], "nonce": self.attempt["nonce"], "code_challenge_method": "S256",
                 "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()}
        if not known:
            query["agent_name_hint"] = "DashHub"
        elif self.saved.get("id_token"):
            query["id_token_hint"] = self.saved["id_token"]
        return f"{ISSUER}/api/accounts/authorize?{urlencode(query)}"

    async def finish(self, query):
        attempt = self.attempt
        if not attempt or time.time() - attempt["at"] > ATTEMPT_TTL or not hmac.compare_digest(query.get("state", "").encode(), attempt["state"].encode()):
            raise SignInError(i18n.t("core.assistant_sign_in_failed"))
        self.attempt, self.finishing = None, True
        try:
            await self._exchange(attempt, query)
        except (SignInError, aiohttp.ClientError, TimeoutError, ValueError, KeyError) as e:
            self.error = str(e) if isinstance(e, SignInError) else i18n.t("core.assistant_sign_in_failed")
            raise SignInError(self.error) from e
        finally:
            self.finishing = False

    async def _exchange(self, attempt, query):
        if query.get("error"):
            raise SignInError(i18n.t("core.assistant_sign_in_refused" if query["error"] == "access_denied" else "core.assistant_sign_in_failed"))
        client = query.get("client_id") or attempt["client_id"]
        if not client or client == NEW_CLIENT or (attempt["client_id"] and client != attempt["client_id"]):
            raise SignInError(i18n.t("core.assistant_sign_in_failed"))
        answer = await self._token({"grant_type": "authorization_code", "client_id": client, "code": query.get("code", ""),
                                    "code_verifier": attempt["verifier"], "redirect_uri": attempt["redirect_uri"], "resource": API})
        async with self.http.get((await self._discovery())["jwks_uri"], allow_redirects=False) as res:
            keys = (await res.json())["keys"]
        claims = read_id_token(answer["id_token"], keys, client, attempt["nonce"])
        if attempt["client_id"] and self.saved.get("subject") not in (None, claims["sub"]):
            raise SignInError(i18n.t("core.assistant_other_account"))
        if PLAN_SCOPE not in str(answer.get("scope", "")).split():
            raise SignInError(i18n.t("core.assistant_plan_not_shared"))
        self.limits, self.limits_at = {}, 0
        self.saved.update(client_id=client, subject=claims["sub"], email=str(claims.get("email") or ""), id_token=answer["id_token"])
        self._keep(answer)

    async def _discovery(self):
        async with self.http.get(f"{ISSUER}/.well-known/openid-configuration", allow_redirects=False) as res:
            found = await res.json()
        for name in ("jwks_uri", "revocation_endpoint"):
            if name in found and not str(found[name]).startswith(f"{ISSUER}/"):
                raise SignInError(i18n.t("core.assistant_sign_in_failed"))
        return found

    async def _token(self, form):
        async with self.http.post(f"{ISSUER}/api/accounts/oauth/token", data=form, allow_redirects=False) as res:
            answer = await res.json(content_type=None)
            if res.status == 200 and isinstance(answer, dict) and answer.get("access_token"):
                return answer
        error = answer.get("error") if isinstance(answer, dict) else None
        code = error.get("code") if isinstance(error, dict) else error
        raise SignInError(code if code in ENDED else i18n.t("core.assistant_sign_in_failed"))

    def _keep(self, answer):
        self.saved.update(access_token=answer["access_token"], expires_at=time.time() + float(answer.get("expires_in") or 3600),
                          refresh_token=answer.get("refresh_token") or self.saved.get("refresh_token"))
        self.save()

    async def token(self):
        async with self.lock:
            if not self.saved.get("refresh_token"):
                raise SignInError(i18n.t("core.assistant_sign_in_first"))
            if self.saved.get("expires_at", 0) - 60 < time.time():
                try:
                    self._keep(await self._token({"grant_type": "refresh_token", "client_id": self.saved["client_id"],
                                                  "refresh_token": self.saved["refresh_token"], "resource": API}))
                except SignInError as e:
                    if str(e) not in ENDED:
                        raise
                    self.forget()
                    raise SignInError(i18n.t("core.assistant_sign_in_again")) from e
            return self.saved["access_token"]

    def forget(self):
        self.limits, self.limits_at = {}, 0
        for key in TOKENS:
            self.saved.pop(key, None)
        self.save()

    async def sign_out(self):
        token, self.attempt, self.error = self.saved.get("refresh_token"), None, None
        self.forget()
        for key in ("id_token", "email"):
            self.saved.pop(key, None)
        self.save()
        if token:
            try:
                form = {"token": token, "token_type_hint": "refresh_token", "client_id": self.saved["client_id"]}
                async with self.http.post((await self._discovery())["revocation_endpoint"], data=form, allow_redirects=False):
                    pass
            except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, SignInError):
                pass
