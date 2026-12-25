"""When were the law and the fees last checked, and is a change waiting for a person?

tools/update_check.py writes status.json once a day (GitHub Action, or a computer in Bangladesh) and
puts it on a separate branch. The site reads it from OFFICIAL_STATUS_URL at most every 15 minutes, so
no redeploy is needed. Without that address, or when it does not answer, the copy in the repository is
used. The age is worked out when a person asks, so the "over 7 days" note works even if the job stops.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

import httpx

from . import config, official

log = logging.getLogger("protishruti")
BUNDLED = official.OFFICIAL / "status.json"
BD = timezone(timedelta(hours=6))
REFRESH_S, STALE_DAYS, DEMO_S = 15 * 60, 7, 15 * 60
MAX_BYTES = 2_000_000
CHANGE_BN = "এই তথ্যে পরিবর্তন এসেছে, যাচাই চলছে। টাকা দেওয়ার আগে ১৬১৩৫ নম্বরে ফোন করুন।"
STALE_BN = "এই তথ্য ৭ দিনের বেশি আগে মিলিয়ে দেখা হয়েছে। টাকা দেওয়ার আগে ১৬১৩৫ নম্বরে ফোন করে নিশ্চিত হোন।"
STATE_BN = {"ok": "আগের মতোই আছে", "waiting": "পরিবর্তন এসেছে, যাচাই চলছে", "unreachable": "পাতাটি খোলা যায়নি, আগের যাচাই করা কপি রাখা হয়েছে"}
KIND_BN = {"index": "আইনের সূচি", "act": "সংশোধনী আইন", "section": "আইনের ধারা", "notice": "সরকারি নোটিশ", "list": "নোটিশের তালিকা"}
NAMES_BN = {"act-1131": "বৈদেশিক কর্মসংস্থান ও অভিবাসী আইন, ২০১৩", "act-1459": "সংশোধনী আইন, ২০২৩", "act-1671": "সংশোধনী আইন, ২০২৬",
            "notice/fee-caps": "অভিবাসন ব্যয়ের বিজ্ঞপ্তি (বিএমইটি)", "notice/fee-order-2017": "অভিবাসন ব্যয় নির্ধারণের আদেশ, ২০১৭",
            "notice/saudi-skill-test": "সৌদি দক্ষতা পরীক্ষার বিজ্ঞপ্তি", "list/ministry-notices": "মন্ত্রণালয়ের নোটিশ", "list/bmet-home": "বিএমইটির নোটিশ"}
FEE_SOURCES = ("notice/fee-caps",)

_lock = threading.Lock()
_remote: dict | None = None
_next_try = 0.0


def _valid(d) -> bool:
    return isinstance(d, dict) and isinstance(d.get("sources"), dict) and isinstance(d.get("pending"), list) and isinstance(d.get("checked_at"), str)


def _bundled() -> dict:
    try:
        d = json.loads(BUNDLED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return d if _valid(d) else {"checked_at": "", "last_ok": None, "sources": {}, "pending": []}


def _fetch() -> None:
    global _remote
    try:
        r = httpx.get(config.OFFICIAL_STATUS_URL, timeout=8, follow_redirects=False)
        r.raise_for_status()
        d = json.loads(r.content) if len(r.content) <= MAX_BYTES else None
        if _valid(d):
            _remote = d
        else:
            log.warning("Official status file is not in the expected form; keeping the last one")
    except (httpx.HTTPError, ValueError) as e:
        log.warning("Official status could not be read: %s", type(e).__name__)


def data() -> dict:
    """The newest status we have. Never waits for the network."""
    global _next_try
    if config.OFFICIAL_STATUS_URL.startswith("https://") and time.monotonic() >= _next_try:
        with _lock:
            if time.monotonic() >= _next_try:
                _next_try = time.monotonic() + REFRESH_S
                threading.Thread(target=_fetch, daemon=True).start()
    b = _bundled()
    return _remote if _remote and _remote["checked_at"] >= b["checked_at"] else b


def _settled(p: dict) -> bool:
    """The change is already in the approved copy this server runs with."""
    if p.get("kind") == "section":
        s = official.sections().get(str(p.get("source", "")).split("/")[-1])
        return bool(s and s["content_hash"] == p.get("new_hash"))
    try:
        ok = json.loads((official.OFFICIAL / "approved.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if p.get("kind") == "new_notice":
        return any(str(p.get("new_hash")) in x["url"] for x in ok["links"])
    return ok["pages"].get(p.get("source"), {}).get("hash") == p.get("new_hash")


def pending() -> list[dict]:
    out = [p for p in data()["pending"] if isinstance(p, dict) and not _settled(p)]
    d = demo()
    return [d, *out] if d else out


def _age_days(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return None
    return (datetime.now(BD) - (t if t.tzinfo else t.replace(tzinfo=BD))).total_seconds() / 86400


def note(topic: str, sections: list[str] | tuple = ()) -> dict | None:
    """What to show beside a fee or law answer: date of the last good check, change warning, age warning.

    topic: "fees" or "law". With `sections` only those sections count."""
    if not config.FEATURE_UPDATE_NOTICE:
        return None
    src = data()["sources"]
    ids = list(FEE_SOURCES) if topic == "fees" else [f"{official.ACT}/{s}" for s in sections] or [official.ACT]
    seen = [src.get(i, {}).get("last_ok") for i in ids]
    if topic == "law":  # a section never seen by the daily check was still read once, when it was copied
        seen = [d or (official.section(s) or {}).get("fetched_at") for d, s in zip(seen, sections)] if sections else seen
    known = [s for s in seen if s]
    last = min(known) if known and len(known) == len(seen) else None
    hit = [p for p in pending() if p["source"] in ids or (p["kind"] == "new_notice" and p["affects"] == topic)]
    age = _age_days(last)
    stale = age is None or age > STALE_DAYS
    return {"topic": topic, "checked": last[:10] if last else None, "checked_bn": official.date_bn(last), "stale": stale, "changed": bool(hit),
            "demo": any(p.get("demo") for p in hit), "change_bn": CHANGE_BN if hit else None, "stale_bn": STALE_BN if stale else None}


def public_status() -> dict:
    """For the public status page: every source, last check, last change, state. No page text."""
    d, rows = data(), []
    for sid, s in d["sources"].items():
        rows.append({"id": sid, "title": NAMES_BN.get(sid, s.get("title", sid)), "url": s.get("url"), "kind_bn": KIND_BN.get(s.get("kind"), ""),
                     "state": s.get("state"), "state_bn": STATE_BN.get(s.get("state"), ""), "last_ok_bn": official.date_bn(s.get("last_ok")),
                     "last_change_bn": official.date_bn(s.get("last_change")) or "—", "fail_days": s.get("fail_days", 0)})
    age = _age_days(d.get("last_ok"))
    return {"checked_bn": official.date_bn(d.get("last_ok")), "checked": (d.get("last_ok") or "")[:10] or None, "stale": age is None or age > STALE_DAYS,
            "stale_bn": STALE_BN, "sources": rows,
            "waiting": [{"title": p["title"], "url": p.get("url"), "detected_bn": official.date_bn(p.get("detected_at")), "demo": bool(p.get("demo")),
                         "new_notice": p["kind"] == "new_notice"} for p in pending()]}


# ---------------------------------------------------------------- the demo for judges
DEMO = {"id": "demo:fee", "source": "notice/fee-caps", "kind": "notice", "affects": "fees", "demo": True,
        "title": "ডেমো: সৌদি আরবের অভিবাসন ব্যয় (বানানো পরিবর্তন)", "url": None, "figures": ["165000 টাকা", "175000 টাকা"],
        "old": "সৌদি আরব (পুরুষ কর্মী): সর্বোচ্চ ১,৬৫,০০০ টাকা", "new": "সৌদি আরব (পুরুষ কর্মী): সর্বোচ্চ ১,৭৫,০০০ টাকা (ডেমোর জন্য বানানো সংখ্যা)",
        "uses": ["fee calculator, fee answers, complaint draft"]}


DEMO_COOKIE = "protishruti_demo"
in_demo: ContextVar[bool] = ContextVar("in_demo", default=False)  # set per request from the cookie


def demo() -> dict | None:
    """The sample change, only for a browser where an admin started it (a cookie that ends after 15
    minutes). Other visitors, the app and WhatsApp never see it, and no real figure changes."""
    if not (config.FEATURE_DEMO_REPLAY and in_demo.get()):
        return None
    return {**DEMO, "detected_at": datetime.now(BD).isoformat(timespec="seconds"), "new_hash": "demo"}
