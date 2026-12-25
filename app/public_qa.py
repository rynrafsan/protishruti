"""সবার প্রশ্ন: questions workers chose to share, answered from our sources, public only after a person approves.

  RECORDS_DIR/questions.json     waiting questions: masked text and a date, nothing about the sender; erased after 30 days
  data/public_questions.json     what is public; committed to GitHub when DOCS_GITHUB_REPO and DOCS_GITHUB_TOKEN are set

No names, accounts, replies, likes or direct posting. Numbers, e-mails, links and handles are taken out before a
question is saved. The AI only points at names, accusations and promotion, and drafts from the sources of the site.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
from datetime import date, datetime, timedelta, timezone

from . import config, freshness, llm, official, rag, rules
from .privacy_kit import pii
from .prompts import PUBLIC_QUESTION_REVIEW_V1
from .redact import to_ascii_digits

log = logging.getLogger("protishruti")
PUBLIC = config.ROOT / "data" / "public_questions.json"
PUBLIC_PATH = "data/public_questions.json"  # inside the repository
BD = timezone(timedelta(hours=6))
KEEP_DAYS, MAX_WAITING, MIN_CHARS, MAX_CHARS, MAX_ANSWER = 30, 300, 8, 300, 1500
REMOVED = "(বাদ দেওয়া হয়েছে)"
SAMPLE_LABEL = "নমুনা প্রশ্ন"
NOT_OFFICIAL = "সরকারি সূত্র নয়"
OTHER = ("other", "অন্যান্য")
_lock = threading.RLock()

_CONTACT = [p for _, p in pii._PATTERNS] + [
    re.compile(r"(?<![\d,])\+?\d(?:[ \-.()]{0,2}\d){8,16}(?![\d,])"),           # 01712-345 678
    re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,2}[ \-]?\d{7,9}(?!\d)"),                # a passport number typed in small letters
    re.compile(r"(?:https?://|www\.|wa\.me|t\.me|fb\.com|facebook\.com)\S*", re.I),
    re.compile(r"(?<![\w@])@[A-Za-z0-9_.]{3,}"),
    re.compile(r"\bRL[\s\-–]*\d{2,6}\b", re.I),
]
OURS = re.compile(r"\+?8809610102030|https?://(?:www\.)?[a-z0-9.\-]+\.gov\.bd\S*", re.I)  # helpline and official sites stay in an answer
_ACCUSE = re.compile("প্রতারক|বাটপার|বাটপাড়|জোচ্চোর|চোর|ঠকবাজ|জালিয়াত|দালাল চক্র|পাচারকারী|scammer|cheater|fraudster", re.I)
_PROMO = re.compile("যোগাযোগ কর|ইনবক্স|লোক লাগবে|লোক নেওয়া হ|লোক নিচ্ছি|নিয়োগ চলছে|ভিসা আছে|আগ্রহীরা|কম খরচে পাঠা|গ্যারান্টি|contact me|call me|inbox|hiring|apply now", re.I)
_NAME = re.compile(r"লিমিটেড|ওভারসিজ|ওভারসীজ|ট্রাভেলস|এন্টারপ্রাইজ|ইন্টারন্যাশনাল|রিক্রুটিং লাইসেন্স|\bLtd\b|\bLimited\b|Overseas|Travels|Enterprise|"
                   r"(?<![\u0980-\u09FF])(?:মোঃ|মো\.|মোহাম্মদ|মোছাঃ|জনাব|মিস্টার)(?![\u0980-\u09FF])|[\u0980-\u09FF]+ (?:ভাই|সাহেব|মিয়া|হোসেন|ইসলাম|আহমেদ|বেগম)(?![\u0980-\u09FF])", re.I)
_PROMISE = re.compile(r"গ্যারান্টি|গ্যারান্টেড|শতভাগ (?:নিরাপদ|সত্য|আসল)|guarantee", re.I)


class QuestionError(ValueError):
    pass


def _nfc(s: str) -> str:
    return rag.unicodedata.normalize("NFC", s or "")


def scrub(text: str, keep_ours: bool = False) -> str:
    """Take out numbers and contacts. Everything else keeps its own script and digits."""
    text = " ".join(_nfc(text).split()) if not keep_ours else _nfc(text).strip()
    text = re.sub(r"\[(?:PHONE|PASSPORT|NID|ID_NUMBER|EMAIL|IBAN)\]", REMOVED, text)  # already masked by the chat
    ascii_ = to_ascii_digits(text)  # same length, so positions carry over
    safe = [m.span() for m in OURS.finditer(ascii_)] if keep_ours else []
    spans: list[tuple[int, int]] = []
    for pattern in _CONTACT:
        for m in pattern.finditer(ascii_):
            if not any(m.start() < e and s < m.end() for s, e in spans + safe):
                spans.append(m.span())
    out, pos = [], 0
    for s, e in sorted(spans):
        out += [text[pos:s], REMOVED]
        pos = e
    return "".join(out + [text[pos:]])


def hints(text: str) -> list[str]:
    """What the code itself notices; the AI adds to this when an admin asks for a draft."""
    out = []
    names = [a["name"].split(" (")[0].lower() for a in rules.load_agencies().values()]
    if _NAME.search(text) or any(n in text.lower() for n in names):
        out.append("may name a person or a company")
    if _ACCUSE.search(text):
        out.append("may accuse someone")
    if _PROMO.search(text):
        out.append("may be promotion")
    if REMOVED in text:
        out.append("a number, link or contact was taken out")
    return out


# ---------------------------------------------------------------- files
def _waiting_file():
    return config.RECORDS_DIR / "questions.json"


def _read(path, key: str) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))[key]
    except (OSError, ValueError, KeyError):
        return []


def _write(path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def waiting() -> list[dict]:
    """Waiting questions; those older than 30 days are erased from the file."""
    with _lock:
        rows = _read(_waiting_file(), "waiting")
        first = (datetime.now(BD).date() - timedelta(days=KEEP_DAYS)).isoformat()
        fresh = [r for r in rows if r["asked_on"] >= first]
        if len(fresh) != len(rows):
            _write(_waiting_file(), {"waiting": fresh})
        return fresh


def published() -> list[dict]:
    return _read(PUBLIC, "questions")


def _save_published(rows: list[dict]) -> None:
    _write(PUBLIC, {"_note": "Public questions. Every row that is not a sample was approved by a person at /docs/admin/review.", "questions": rows})


def published_text() -> str:
    return PUBLIC.read_text(encoding="utf-8")


# ---------------------------------------------------------------- a worker submits
def submit(question: str) -> str:
    """Save the masked question. Returns the text that was kept."""
    text = scrub(question)
    bare = text.replace(REMOVED, "").strip()
    if len(bare) < MIN_CHARS:
        raise QuestionError("প্রশ্নটি খুব ছোট। আরেকটু লিখুন।")
    if len(text) > MAX_CHARS:
        raise QuestionError("প্রশ্নটি বেশি বড়। ৩০০ অক্ষরের মধ্যে লিখুন।")
    with _lock:
        rows = waiting()
        if any(r["question"] == text for r in rows):
            return text
        if len(rows) >= MAX_WAITING:
            raise QuestionError("এখন অনেক প্রশ্ন জমা আছে। কয়েক দিন পরে আবার দিন।")
        rows.append({"id": secrets.token_hex(6), "question": text, "asked_on": datetime.now(BD).date().isoformat(), "hints": hints(text)})
        _write(_waiting_file(), {"waiting": rows})
    return text


# ---------------------------------------------------------------- the AI helps the admin
def _ai_flags(text: str) -> list[str]:
    if config.LLM_PROVIDER == "mock":
        return ["AI check did not run (no AI is set up): read the question yourself"]
    try:
        d = llm.call(PUBLIC_QUESTION_REVIEW_V1, f"<question>\n{text}\n</question>", max_tokens=200, timeout=25, wait_on_quota=False)
    except Exception as e:
        log.warning("Question check failed: %s", type(e).__name__)
        return ["AI check failed: read the question yourself"]
    said = {"names": "AI: names a person or a company", "accusation": "AI: accuses someone", "promotion": "AI: promotion"}
    return [v for k, v in said.items() if d.get(k) is True] or ["AI check: nothing found"]


def draft(question_id: str) -> dict:
    """Check with the AI and draft an answer from the site's own sources."""
    row = next((r for r in waiting() if r["id"] == question_id), None)
    if row is None:
        raise QuestionError("this question is no longer waiting")
    ai, res = _ai_flags(row["question"]), rag.answer(row["question"])
    known = res["mode"] != "no_match"
    new = {"hints": hints(row["question"]) + ai, "mode": res["mode"], "answer": res["answer"].replace(rag.DISCLAIMER, "").strip() if known else "",
           "sources": _sources(res), "topic": _topic(res), "about": (res.get("official") or {}).get("topic"),
           "sections": [c["section"] for c in res["law"]] if known else []}
    with _lock:
        rows = waiting()
        for r in rows:
            if r["id"] == question_id:
                r.update(new)
                row = r
        _write(_waiting_file(), {"waiting": rows})
    return row


def _sources(res: dict) -> list[dict]:
    return [{"n": h["n"], "title": h["title"], "section": h["section"], "url": h["source"], "label": h.get("label") or ("" if ".gov.bd" in h["source"] else NOT_OFFICIAL)}
            for h in res["sources"] if h.get("source") and f"[{h.get('n')}]" in res["answer"]]


def _topic(res: dict) -> str:
    known = {t[0] for t in rag.TOPICS}
    return next((t for h in res["sources"] if (t := h["id"].split("#")[0]) in known), OTHER[0])


# ---------------------------------------------------------------- a person decides
def problems(question: str, answer: str, sources: list[dict]) -> list[str]:
    """What stops a question from going public."""
    out = []
    if not question.strip() or not answer.strip():
        out.append("the question or the answer is empty")
    if len(question) > MAX_CHARS or len(answer) > MAX_ANSWER:
        out.append(f"too long (question {MAX_CHARS}, answer {MAX_ANSWER} characters)")
    if scrub(question) != " ".join(_nfc(question).split()):
        out.append("the question still holds a number, link or contact")
    if scrub(answer, keep_ours=True) != _nfc(answer).strip():
        out.append("the answer holds a private number, link or contact")
    if any(a["name"].split(" (")[0].lower() in f"{question} {answer}".lower() for a in rules.load_agencies().values()):
        out.append("it names an agency")
    if _PROMISE.search(answer):
        out.append("it promises or guarantees something")
    if not sources or not all(re.match(r"https://\S+$", s.get("url") or "") for s in sources):
        out.append("every answer needs at least one source link (https)")
    return out


def approve(question_id: str, question: str, answer: str, source_urls: list[str], by: str) -> dict:
    question, answer = " ".join(_nfc(question).split()), _nfc(answer).strip()
    with _lock:
        row = next((r for r in waiting() if r["id"] == question_id), None)
        if row is None:
            raise QuestionError("this question is no longer waiting")
        have = row.get("sources", [])
        urls = list(dict.fromkeys(u.strip() for u in source_urls if u.strip()))
        sources = [s for s in have if s["url"] in urls]
        last = max([s["n"] for s in have], default=0)
        for u in (u for u in urls if u not in {s["url"] for s in have}):
            last += 1
            site = u.split("/")[2] if u.count("/") > 1 else u
            sources.append({"n": last, "title": site, "section": "", "url": u, "label": "" if site.endswith(".gov.bd") else NOT_OFFICIAL})
        if probs := problems(question, answer, sources):
            raise QuestionError("cannot publish: " + "; ".join(probs))
        item = {"id": row["id"], "topic": row.get("topic") or OTHER[0], "question": question, "answer": answer, "sources": sources,
                "about": row.get("about"), "sections": row.get("sections") or [], "answered_on": datetime.now(BD).date().isoformat(),
                "sample": False, "approved_by": by[:40]}
        _save_published([item, *[p for p in published() if p["id"] != item["id"]]])
        _write(_waiting_file(), {"waiting": [r for r in waiting() if r["id"] != question_id]})
    return item


def reject(question_id: str) -> None:
    """The text is erased, not kept."""
    with _lock:
        _write(_waiting_file(), {"waiting": [r for r in waiting() if r["id"] != question_id]})


def unpublish(question_id: str) -> None:
    with _lock:
        rows = published()
        if not any(p["id"] == question_id for p in rows):
            raise QuestionError("this question is not public")
        _save_published([p for p in rows if p["id"] != question_id])


# ---------------------------------------------------------------- what everyone sees
def public_list() -> dict:
    """Approved questions by topic, newest first. Never shows who approved them."""
    labels = {t[0]: t[1] for t in rag.TOPICS} | dict([OTHER])
    groups: dict[str, list[dict]] = {}
    for p in published():
        about = p.get("about")
        groups.setdefault(p["topic"] if p["topic"] in labels else OTHER[0], []).append({
            "id": p["id"], "question": p["question"], "answer": p["answer"], "sources": p["sources"], "answered_on": p["answered_on"],
            "answered_bn": official.date_bn(p["answered_on"]), "sample": bool(p.get("sample")),
            "official": freshness.note(about, p.get("sections") or []) if about else None})
    for items in groups.values():
        items.sort(key=lambda i: i["answered_on"], reverse=True)
    return {"topics": [{"id": k, "label": v, "items": groups[k]} for k, v in labels.items() if k in groups],
            "sample_label": SAMPLE_LABEL, "disclaimer": rag.DISCLAIMER}


def make_samples(questions: list[str], day: date) -> list[dict]:
    """Rows for questions of our own test set, with the site's own offline answers (tools/sample_questions.py)."""
    out = []
    for i, q in enumerate(questions, 1):
        res = rag.answer(q, generate=False)
        out.append({"id": f"sample-{i:02d}", "topic": _topic(res), "question": q, "answer": res["answer"].replace(rag.DISCLAIMER, "").strip(),
                    "sources": _sources(res), "about": (res.get("official") or {}).get("topic"), "sections": [c["section"] for c in res["law"]],
                    "answered_on": day.isoformat(), "sample": True, "approved_by": None})
    return out
