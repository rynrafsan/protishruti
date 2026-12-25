"""Rate limits, upload size cap and security headers for a single-process FastAPI app.

No Redis needed: Protishruti runs as one Uvicorn process on Render, so an
in-memory sliding window is enough. If you ever run more than one worker,
swap `RateLimiter` for a shared store.

    from privacy_kit.http_guard import GuardMiddleware, Rule

    app.add_middleware(
        GuardMiddleware,
        rules=[
            Rule("/api/check", limit=6, window=60),        # heavy: OCR + LLM
            Rule("/api/transcribe", limit=6, window=60),   # heavy: Whisper
            Rule("/api/ask", limit=20, window=60),
            Rule("/api/records", limit=30, window=60),     # stops ID guessing
            Rule("/", limit=120, window=60),               # everything else
        ],
        max_body_bytes=12 * 1024 * 1024,
        trusted_hops=1,          # Render puts one proxy in front of the app
        csp_report_only=True,    # flip to False once the page loads cleanly
    )
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import deque
from dataclasses import dataclass

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse


@dataclass(frozen=True)
class Rule:
    prefix: str
    limit: int
    window: float  # seconds


class RateLimiter:
    """Sliding-window counter. `allow` returns (ok, seconds_until_retry)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float, now: float | None = None):
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return False, max(0.0, window - (now - q[0]))
            q.append(now)
            if len(self._hits) > 50_000:  # bound memory under a flood
                for k in [k for k, v in self._hits.items() if not v][:10_000]:
                    self._hits.pop(k, None)
            return True, 0.0


def client_ip(request: Request, trusted_hops: int = 1) -> str:
    """Client address as seen by the last proxy you trust.

    X-Forwarded-For is `client, proxy1, proxy2`. Entries on the LEFT can be
    forged by the caller, so count from the RIGHT: with one trusted proxy the
    real client is the last entry. Never use the first entry for limits.
    """
    xff = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if trusted_hops > 0 and len(xff) >= trusted_hops:
        return xff[-trusted_hops]
    return request.client.host if request.client else "unknown"


SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    # Record links contain the access token; never leak them to other sites.
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
    "Cross-Origin-Opener-Policy": "same-origin",
}

DEFAULT_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; media-src 'self' blob:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)

# Responses that carry personal data must never be cached or indexed.
PRIVATE_PREFIXES = ("/api/", "/whatsapp/", "/docs/admin")


class GuardMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, rules: list[Rule], max_body_bytes: int = 12 * 1024 * 1024,
                 trusted_hops: int = 1, csp: str = DEFAULT_CSP, csp_report_only: bool = True,
                 exempt_prefixes: tuple[str, ...] = ("/health",)):
        super().__init__(app)
        self.rules = sorted(rules, key=lambda r: -len(r.prefix))  # longest prefix wins
        self.max_body = max_body_bytes
        self.hops = trusted_hops
        self.csp, self.csp_report_only = csp, csp_report_only
        self.exempt = exempt_prefixes
        self.limiter = RateLimiter()
        # Salt so raw IP addresses never sit in memory dumps or logs.
        self._salt = os.urandom(16)

    def _key(self, request: Request, rule: Rule) -> str:
        ip = client_ip(request, self.hops)
        digest = hashlib.blake2b(ip.encode(), key=self._salt, digest_size=12).hexdigest()
        return f"{rule.prefix}|{digest}"

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if not path.startswith(self.exempt):
            length = request.headers.get("content-length")
            if length and length.isdigit() and int(length) > self.max_body:
                return self._finish(path, JSONResponse(
                    {"error": "file too large", "detail": "ফাইলগুলো বেশি বড়। ছোট ছবি দিন, বা কম ফাইল দিন।"}, status_code=413))
            rule = next((r for r in self.rules if path.startswith(r.prefix)), None)
            if rule:
                ok, retry = self.limiter.allow(self._key(request, rule), rule.limit, rule.window)
                if not ok:
                    resp = JSONResponse(
                        {"error": "rate limited", "detail": "অনেক বেশি অনুরোধ। একটু পরে আবার চেষ্টা করুন।"}, status_code=429)
                    resp.headers["Retry-After"] = str(int(retry) + 1)
                    return self._finish(path, resp)
        return self._finish(path, await call_next(request))

    def _finish(self, path: str, response):
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        name = "Content-Security-Policy-Report-Only" if self.csp_report_only else "Content-Security-Policy"
        response.headers.setdefault(name, self.csp)
        if path.startswith(PRIVATE_PREFIXES):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response
