"""Verify that a WhatsApp Cloud API webhook POST really came from Meta.

Meta signs every webhook payload with your app secret and sends the result in
the `X-Hub-Signature-256: sha256=<hex>` header. Without this check anyone who
finds /whatsapp/webhook can inject fake messages, burn your AI quota, or make
the bot reply to a number of their choice.

    from fastapi import Depends
    from privacy_kit.webhook_sig import require_meta_signature

    @app.post("/whatsapp/webhook", dependencies=[Depends(require_meta_signature)])
    async def webhook(request: Request):
        payload = await request.json()   # body is cached, safe to read again

Set META_APP_SECRET (Meta app dashboard > App settings > Basic > App secret).
This is NOT the verify token and NOT the access token.
"""
from __future__ import annotations

import hashlib
import hmac
import os

from fastapi import HTTPException, Request


def verify_meta_signature(app_secret: str, raw_body: bytes, header: str | None) -> bool:
    """True only if `header` is the HMAC-SHA256 of the exact raw body."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256="):].strip().lower())


async def require_meta_signature(request: Request) -> None:
    secret = os.environ.get("META_APP_SECRET", "")
    if not secret:
        # Fail closed: a webhook with no secret configured must not accept traffic.
        raise HTTPException(status_code=503, detail="webhook signing secret not configured")
    raw = await request.body()  # raw bytes, before any JSON parsing
    if not verify_meta_signature(secret, raw, request.headers.get("x-hub-signature-256")):
        raise HTTPException(status_code=401, detail="bad signature")
