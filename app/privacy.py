"""Wires app/privacy_kit into this app: pseudonyms, consent, clean logs, limits, webhook signature.

Never keeps a phone number, a photo or a voice note: people are known by a keyed hash, files by SHA-256.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import threading

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from . import config
from .privacy_kit import http_guard
from .privacy_kit.pii import (CONSENT_TEXT_BN, CONSENT_TEXT_EN, CONSENT_VERSION, DELETE_WORDS, YES_WORDS,
                              consent_record, pseudonym, scrub)
from .privacy_kit.webhook_sig import require_meta_signature

log = logging.getLogger("protishruti")
WEB_CONSENT_BN = CONSENT_TEXT_BN.split("যেকোনো সময়")[0] + (
    "যেকোনো সময় ফলাফলের নিচের “রেকর্ড মুছুন” চাপলে আপনার রেকর্ড মুছে দেওয়া হবে।")

# ---------------------------------------------------------------- people
_KEY = os.getenv("PSEUDONYM_KEY", "")
if not _KEY:  # still never a phone number; but after a restart the same person gets a new reference
    _KEY = secrets.token_hex(32)


def person(channel_id: str) -> str:
    """The only form in which a WhatsApp number exists in memory, files or logs."""
    return pseudonym(channel_id, _KEY)


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- consent
_lock = threading.Lock()


def _consents_file():
    return config.RECORDS_DIR / "vault" / "consents.json"


def _consents() -> dict:
    try:
        return json.loads(_consents_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_consents(d: dict) -> None:
    p = _consents_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.replace(tmp, p)


def has_consent(ref: str) -> bool:
    return not config.CONSENT_REQUIRED or _consents().get(ref, {}).get("consent_version") == CONSENT_VERSION


def give_consent(ref: str, channel: str) -> None:
    with _lock:
        _save_consents({**_consents(), ref: consent_record(ref, ["check"], channel)})


def withdraw_consent(ref: str) -> None:
    with _lock:
        d = _consents()
        if d.pop(ref, None):
            _save_consents(d)


def _word(text: str) -> str:
    return text.strip().strip("।.!'\"“”").strip().lower()


def says_yes(text: str) -> bool:
    return _word(text) in YES_WORDS


def says_delete(text: str) -> bool:
    return _word(text) in DELETE_WORDS


def require_web_consent(consent: str | None) -> None:
    """Web and app uploads carry consent=<version>. Enforced here, not only by the page."""
    if config.CONSENT_REQUIRED and consent != CONSENT_VERSION:
        raise HTTPException(400, "ভয়েস নোট বা কাগজ দেওয়ার আগে সম্মতি দরকার। “আমি রাজি” ঘরে টিক দিন। Consent is needed first.")


def public_consent() -> dict:
    return {"required": config.CONSENT_REQUIRED, "version": CONSENT_VERSION, "text_bn": WEB_CONSENT_BN, "text_en": CONSENT_TEXT_EN}


# ---------------------------------------------------------------- logs
_TOKENS = re.compile(r"(/api/(?:records|complaint)/)[A-Za-z0-9_-]{12,}")
_IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b")


def clean(text: str) -> str:
    return scrub(_IP.sub("[IP]", _TOKENS.sub(r"\1[RECORD]", text)))


def install_log_scrubber() -> None:
    """Clean every record when it is created. A filter on the root logger would miss child loggers and Uvicorn's."""
    if getattr(logging.getLogRecordFactory(), "scrubs", False):
        return
    make = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        r = make(*args, **kwargs)
        try:
            if r.name == "uvicorn.access" and isinstance(r.args, tuple):  # its formatter needs the five parts
                r.args = tuple(clean(a) if isinstance(a, str) else a for a in r.args)
            else:
                r.msg, r.args = clean(r.getMessage()), ()
            if r.exc_info and r.exc_info[0]:
                r.exc_text = clean(logging.Formatter().formatException(r.exc_info))
        except Exception:  # a log line must never break a request, nor leak because cleaning failed
            r.msg, r.args, r.exc_info, r.exc_text = "[log line removed: could not be cleaned]", (), None, None
        return r

    factory.scrubs = True
    logging.setLogRecordFactory(factory)


# ---------------------------------------------------------------- webhook
async def meta_signature(request: Request) -> None:
    if config.WEBHOOK_SIGNATURE:
        await require_meta_signature(request)


# ---------------------------------------------------------------- limits and headers
def client_ip(request: Request) -> str:
    """Render sits behind Cloudflare, which sets CF-Connecting-IP itself, so a visitor cannot forge it there."""
    if os.getenv("RENDER") and request.headers.get("cf-connecting-ip"):
        return request.headers["cf-connecting-ip"].strip()
    return http_guard.client_ip(request, int(os.getenv("TRUSTED_PROXY_HOPS", "1") or 1))


R = http_guard.Rule
# Judges on one Wi-Fi share one address, so these are for a full room, not for one person.
RULES = [R("/api/check", 60, 60), R("/api/transcribe", 60, 60), R("/api/ask", 240, 60), R("/api/records", 240, 60),
         R("/api/complaint", 120, 60), R("/api/questions", 60, 60), R("/whatsapp", 600, 60), R("/", 3000, 60)]


class Guard(http_guard.GuardMiddleware):
    """The kit's middleware with this app's address rule and on/off setting. Headers and upload cap always apply."""

    def __init__(self, app):
        super().__init__(app, RULES, max_body_bytes=config.MAX_UPLOAD_MB * 1024 * 1024)
        self._all = self.rules

    def _key(self, request, rule):
        digest = hashlib.blake2b(client_ip(request).encode(), key=self._salt, digest_size=12).hexdigest()
        return f"{rule.prefix}|{digest}"

    async def dispatch(self, request, call_next):
        k = config.RATE_LIMIT_SCALE
        self.rules = [R(r.prefix, max(1, int(r.limit * k)), r.window) for r in self._all] if config.RATE_LIMITS else []
        return await super().dispatch(request, call_next)


TOO_BIG = "ফাইলগুলো বেশি বড়। ছোট ছবি দিন, বা কম ফাইল দিন।"


class BodyCap:
    """Stops reading once an upload passes the cap, also when it hides its size (no Content-Length)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        seen, cap, over, answered = 0, config.MAX_UPLOAD_MB * 1024 * 1024, False, False

        async def counted():
            nonlocal seen, over
            m = await receive()
            seen += len(m.get("body", b""))
            if seen > cap:
                over = True
                raise HTTPException(413, TOO_BIG)
            return m

        async def reply(m):  # whatever the form parser made of the broken upload, say the real reason
            nonlocal answered
            if not over:
                return await send(m)
            if not answered:
                answered = True
                await JSONResponse({"detail": TOO_BIG}, status_code=413)(scope, receive, send)

        await self.app(scope, counted, reply)
