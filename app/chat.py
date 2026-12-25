"""The conversation, without any messaging app in it.

Each function takes what a worker sent and returns the reply text. A channel (app/whatsapp.py today)
only receives messages, downloads media and sends the replies. If another messaging app gives us
API access, it needs a new adapter like that one and nothing here changes.
Sessions are kept in memory; use Redis or Postgres in production. With more than one channel, prefix
the user id with the channel name so that two people never share a session.
The user id is a keyed hash (privacy.person), never a phone number. Voice notes and photos are read and
dropped at once; only their SHA-256 is kept. Unfinished sessions are dropped after a day.
"""
from __future__ import annotations

import os
import time
from collections import defaultdict

from . import asr, calm, docreader, explain, extract, privacy, record, rules
from .redact import redact
from .schema import CheckResult

SESSIONS: dict[str, dict] = defaultdict(lambda: {"transcripts": [], "docs": [], "attachments": {},
                                                 "from_voice": False, "at": time.time()})
SESSION_S = 24 * 3600
CONSENT = privacy.CONSENT_TEXT_BN
DELETED = "আপনার রেকর্ড আর অসমাপ্ত যাচাই মুছে দেওয়া হয়েছে। আবার শুরু করতে 'সাহায্য' লিখুন।"


def may_upload(user: str) -> bool:
    return privacy.has_consent(user)


def session(user: str) -> dict:
    now = time.time()
    for u in [u for u, s in SESSIONS.items() if now - s["at"] > SESSION_S]:
        SESSIONS.pop(u, None)
    s = SESSIONS[user]
    s["at"] = now
    return s


def format_answer(res: dict) -> str:
    """A rights answer as one chat message: answer, call numbers, sources, a next question."""
    from urllib.parse import urlparse
    from .rag import bn_money
    parts = [res["answer"]]
    if res.get("table"):
        parts.append("\n".join(f"• {r['country']}: {bn_money(r['cap_bdt'])} টাকা" for r in res["table"]))
    o = res.get("official")
    if o:
        parts += [t for t in (o["change_bn"], o["stale_bn"]) if t]
        if o["checked_bn"]:
            parts.append(f"সর্বশেষ যাচাই: {o['checked_bn']}")
    if res.get("law") and res["mode"] != "law":
        parts.append("আইন:\n" + "\n".join(f"ধারা {c['section_bn']}: {c['title']}\n{c['url']}" for c in res["law"][:2]))
    calls = [f"{a['label']} ({a['note']})" for a in res.get("actions", []) if a["href"].startswith("tel:")]
    if calls:
        parts.append("📞 " + " · ".join(calls))
    links = [a["href"] for a in res.get("actions", []) if a["href"].startswith("http")]
    if links:
        parts.append("🔗 " + " ".join(links))
    srcs = [f"[{h['n']}] {h['section']} ({urlparse(h['source']).netloc.replace('www.', '')})"
            for h in res.get("sources", [])[:3] if h.get("source")]
    if srcs:
        parts.append("সূত্র:\n" + "\n".join(srcs))
    if res.get("related"):
        parts.append(f"আরও জানতে লিখুন: প্রশ্ন {res['related'][0]}")
    return "\n\n".join(parts)


HELP = ("প্রতিশ্রুতি (প্রোটোটাইপ)। ১) দালাল কী বলেছে তা ভয়েস বা লিখে পাঠান। "
        "২) ভিসা/চুক্তির ছবি পাঠান। ৩) 'check' লিখুন। শুধু নমুনা (SPECIMEN) কাগজ ব্যবহার করুন। "
        "নিজের তথ্য মুছতে 'মুছুন' লিখুন। "
        "অধিকার নিয়ে প্রশ্ন থাকলে 'প্রশ্ন' লিখে প্রশ্নটি পাঠান, যেমন: প্রশ্ন সৌদি যেতে সরকারি খরচ কত?")


def on_text(user: str, text: str) -> str:
    """A command (check, help), a question, or part of the broker's promise."""
    text = text.strip()
    if privacy.says_delete(text):
        SESSIONS.pop(user, None)
        record.erase_owner(user)
        privacy.withdraw_consent(user)
        return DELETED
    if privacy.says_yes(text) and not may_upload(user):
        privacy.give_consent(user, "whatsapp")
        return "ধন্যবাদ, সম্মতি রাখা হলো। " + HELP
    if text.lower() in ("check", "যাচাই"):
        return run_check(user)
    if text.lower() in ("help", "সাহায্য", "hi", "hello"):
        return HELP
    if text.startswith(("?", "প্রশ্ন", "প্রশ্ন:")):
        from . import rag
        q = text.lstrip("?").replace("প্রশ্ন:", "").replace("প্রশ্ন", "", 1).strip()
        if not q:
            return "প্রশ্নটি লিখুন, যেমন: প্রশ্ন সৌদি যেতে সরকারি খরচ কত?"
        return format_answer(rag.answer(redact(q)))
    if not may_upload(user):
        return CONSENT
    reply = calm.only_insult(text)
    if reply:
        return reply  # not kept as part of the promise
    session(user)["transcripts"].append(redact(text))
    return "লিখে রাখা হলো। কাগজের ছবি পাঠান, তারপর 'check' লিখুন।"


def on_voice(user: str, media_id: str, data: bytes) -> str:
    if not may_upload(user):
        return CONSENT
    s = session(user)
    s["attachments"][f"audio:{media_id}"] = privacy.file_hash(data)
    s["transcripts"].append(redact(asr.transcribe(data)["text"]))
    s["from_voice"] = True
    return "ভয়েস নোট পাওয়া গেছে। আমি যা বুঝেছি তা 'check' দিলে দেখাব।"


def on_file(user: str, media_id: str, data: bytes, filename: str, mime: str) -> str:
    if not may_upload(user):
        return CONSENT
    s = session(user)
    doc = docreader.read_document(data, filename, mime)
    if docreader.UNCLEAR in doc.unreadable_fields:
        return docreader.UNCLEAR_BN
    s["attachments"][f"doc:{media_id}"] = privacy.file_hash(data)
    s["docs"].append(doc)
    return "কাগজ পাওয়া গেছে। আরও থাকলে পাঠান, না হলে 'check' লিখুন।"


def on_error(e: Exception) -> str:
    return f"দুঃখিত, সমস্যা হয়েছে। আবার চেষ্টা করুন। ({type(e).__name__})"


def run_check(user: str) -> str:
    s = session(user)
    if not s["transcripts"]:
        return "আগে দালাল কী বলেছে তা পাঠান।"
    promise = extract.extract_promise("\n".join(s["transcripts"]), from_voice=s["from_voice"])
    empty = calm.nothing_to_check("\n".join(s["transcripts"]), promise) if not s["docs"] else None
    if empty:
        SESSIONS.pop(user, None)
        return empty[1]
    docs = [d for d in s["docs"] if d.source != "payslip"]
    slips = [d for d in s["docs"] if d.source == "payslip"]
    flags = rules.run_rules(promise, docs, slips)
    missing = rules.not_checked(promise, docs, slips)
    text = explain.explain(flags, missing, with_law=True)
    result = CheckResult(transcript=redact("\n".join(s["transcripts"])), promise=promise, documents=docs, payslips=slips, flags=flags,
                         not_checked=missing, explanation_bn=text)
    rid, _ = record.save_record(result, s["attachments"], owner=user)
    base = os.getenv("PUBLIC_BASE_URL", "")
    SESSIONS.pop(user, None)  # start fresh for the next check
    if record.config.RECORD_VAULT:
        text += "\n\nরেকর্ডটি ৩০ দিন পর মুছে যাবে। এখনই মুছতে 'মুছুন' লিখুন।"
    return text + (f"\n\nরেকর্ড: {base}/api/records/{rid}" if base else f"\n\nরেকর্ড আইডি: {rid}")
