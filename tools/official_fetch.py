"""Polite fetching of official pages, shared by law_ingest.py and update_check.py.

- only https pages on *.gov.bd; redirects are followed one by one and checked the same way
- one request at a time, at least 3 seconds apart, robots.txt obeyed, bot named with a contact address
- TLS is always verified. Some BMET hosts do not send their intermediate certificate, so the public
  Sectigo intermediate (checked against the public root store) is in data/official/ca/ as an extra
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

ROOT = Path(__file__).resolve().parent.parent
OFFICIAL = ROOT / "data" / "official"
RAW = OFFICIAL / "raw"
SOURCES = OFFICIAL / "sources.json"
CONTACT = os.getenv("BOT_CONTACT", "https://protishruti.onrender.com")
AGENT = "ProtishrutiBot"
USER_AGENT = f"{AGENT}/1.0 (+{CONTACT}; legal-information prototype, one slow request at a time)"
GAP_S = 3.0
MAX_BYTES = 15 * 1024 * 1024
BD = timezone(timedelta(hours=6))


class FetchError(RuntimeError):
    """The page could not be read. Never to be treated as a change of the page."""


def allowed(url: str) -> bool:
    u = urlparse(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and host.endswith(".gov.bd") and not u.username


def now_iso() -> str:
    return datetime.now(BD).isoformat(timespec="seconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decode(data: bytes) -> str:
    """bdlaws sends UTF-16 with a byte-order mark; the other sites send UTF-8."""
    if data[:2] in (b"\xfe\xff", b"\xff\xfe"):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def tls_context() -> ssl.SSLContext:
    import certifi
    ctx = ssl.create_default_context(cafile=certifi.where())
    for pem in sorted((OFFICIAL / "ca").glob("*.pem")):
        ctx.load_verify_locations(cafile=str(pem))
    return ctx


class Fetcher:
    def __init__(self, gap: float = GAP_S, timeout: float = 45, transport=None, sleep=time.sleep):
        self.gap, self.sleep = max(gap, GAP_S) if transport is None else gap, sleep
        kw = {"transport": transport} if transport is not None else {"verify": tls_context()}
        self.client = httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=False, **kw)
        self._last = 0.0
        self._robots: dict[str, RobotFileParser | None] = {}

    def _get(self, url: str) -> httpx.Response:
        wait = self._last + self.gap - time.monotonic()
        if wait > 0:
            self.sleep(wait)
        try:
            return self.client.get(url)
        except httpx.HTTPError as e:
            raise FetchError(f"{type(e).__name__}: {e}"[:200]) from e
        finally:
            self._last = time.monotonic()

    def _may_fetch(self, url: str) -> bool:
        u = urlparse(url)
        base = f"{u.scheme}://{u.netloc}"
        if base not in self._robots:
            r = self._get(base + "/robots.txt")
            rp = RobotFileParser()
            text = r.text if r.status_code == 200 and "<html" not in r.text[:500].lower() else ""
            if r.status_code >= 500:
                raise FetchError(f"robots.txt answered {r.status_code}")
            rp.parse(text.splitlines())
            self._robots[base] = rp
        return self._robots[base].can_fetch(AGENT, url)

    def get(self, url: str) -> tuple[bytes, str, str]:
        """(body, content type, final URL). Raises FetchError for anything but a real page."""
        for _ in range(5):
            if not allowed(url):
                raise FetchError(f"not an allowed official address: {url}")
            if not self._may_fetch(url):
                raise FetchError(f"robots.txt does not allow {url}")
            r = self._get(url)
            if r.is_redirect:
                url = urljoin(url, r.headers.get("location", ""))
                continue
            if r.status_code != 200:
                raise FetchError(f"HTTP {r.status_code}")
            if len(r.content) > MAX_BYTES:
                raise FetchError("page is larger than the limit")
            if len(r.content) < 200:
                raise FetchError("empty page")
            return r.content, r.headers.get("content-type", ""), url
        raise FetchError("too many redirects")


def save_raw(page_id: str, body: bytes, url: str, content_type: str) -> dict:
    """Keep the page exactly as served, with its address, time and SHA-256."""
    RAW.mkdir(parents=True, exist_ok=True)
    ext = "pdf" if body[:4] == b"%PDF" else "html"
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", page_id)
    (RAW / f"{name}.{ext}").write_bytes(body)
    meta = {"id": page_id, "file": f"{name}.{ext}", "url": url, "content_type": content_type,
            "fetched_at": now_iso(), "sha256": sha256(body), "bytes": len(body)}
    (RAW / f"{name}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return meta


def load_raw(page_id: str) -> tuple[bytes, dict] | None:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", page_id)
    meta_path = RAW / f"{name}.meta.json"
    if not meta_path.exists():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    return (RAW / meta["file"]).read_bytes(), meta


def registry() -> dict:
    return json.loads(SOURCES.read_text(encoding="utf-8"))
