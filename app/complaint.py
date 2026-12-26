"""অভিযোগের খসড়া: a printable complaint draft, and the section 41 deadline tracker.

Code decides every amount, date and section here; no AI is called, so it works when the AI service is down.
Nothing the worker types in this form is stored. Names, phone and ID numbers are left blank to fill in by hand.
"""
from __future__ import annotations

import hashlib
import html
import json
import secrets
import threading
import time
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from . import config, official, record
from .schema import CheckResult, Fee, Promise

BN = official.BN
UNBN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
HOLIDAYS_FILE = config.ROOT / "data" / "holidays.json"
CAPS_FILE = config.ROOT / "data" / "cost_caps.json"
MAX_ROWS = 3
MAX_AMOUNT = 100_000_000

WORKERS = {"male": "পুরুষ", "female_domestic": "নারী, গৃহকর্মীর কাজে", "female_other": "নারী, অন্য কাজে"}
PAID_TO = {"broker": "দালাল", "agency": "রিক্রুটিং এজেন্সি", "other": "অন্য কেউ"}
METHODS = {"cash": "নগদ", "agency_bank": "চেক, ব্যাংক ড্রাফট বা পে-অর্ডার, এজেন্সির হিসাবে",
           "personal": "কারও ব্যক্তিগত ব্যাংক হিসাবে", "mobile": "মোবাইলে (বিকাশ, নগদ, রকেট)"}
RECEIPT = {"yes": "আছে", "no": "নেই"}

OVER_LABEL = "সরকারি সীমার অতিরিক্ত"
WARNINGS = {
    "cash": "নগদ টাকা দেওয়া হয়েছে।",
    "personal": "টাকা কারও ব্যক্তিগত হিসাবে গেছে।",
    "mobile": "টাকা মোবাইলে দেওয়া হয়েছে, এজেন্সির ব্যাংক হিসাবে নয়।",
    "no_receipt": "টাকার রসিদ নেই।",
}
PAYMENT_RULE = ("২০১৭ সালের সরকারি আদেশে টাকা দেওয়ার নিয়ম: চেক, ব্যাংক ড্রাফট বা পে-অর্ডারে, এজেন্সির অফিসিয়াল "
                "ব্যাংক হিসাবে, আর রসিদ নিতে হবে। (আইনজীবীর যাচাই বাকি)")
DISCLAIMER = "এটি আইনি তথ্য, আইনি পরামর্শ নয়। জমা দেওয়ার আগে সব তথ্য নিজে মিলিয়ে নিন, পারলে একজন আইনজীবীকে দেখান।"
FILING = ("এই খসড়া আমরা কোথাও পাঠাই না। আপনি পড়ে, ঠিক করে, নিজে জমা দেবেন। কোথায় আর কীভাবে জমা দেবেন, "
          "তা জানতে প্রবাসবন্ধু ১৬১৩৫ নম্বরে ফোন করুন। বিনা খরচে আইনি সহায়তার জন্য ১৬৬৯৯।")


def money(n: float) -> str:
    """450000 -> ৪,৫০,০০০"""
    s = str(int(round(n)))
    head, tail = s[:-3], s[-3:]
    parts = []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(parts + [tail]).translate(BN)


def caps() -> dict:
    return json.loads(CAPS_FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- what the worker typed
@dataclass
class Payment:
    amount: float | None = None
    date: str = ""      # ISO, or blank
    paid_to: str = ""   # key of PAID_TO, or blank
    method: str = ""    # key of METHODS, or blank
    receipt: str = ""   # yes, no, or blank


def parse_amount(text: str | None) -> float | None:
    t = (text or "").translate(UNBN).replace(",", "").replace(" ", "").strip()
    try:
        n = float(t)
    except ValueError:
        return None
    return n if 0 < n <= MAX_AMOUNT else None


def parse_date(text: str | None) -> date | None:
    try:
        d = date.fromisoformat((text or "").translate(UNBN).strip())
    except ValueError:
        return None
    return d if 1990 <= d.year <= 2100 else None


def payments_from_form(amounts, dates, to, methods, receipts) -> list[Payment]:
    """Rows of the form; a wholly empty row is dropped, an unknown choice becomes blank."""
    rows = []
    for i in range(MAX_ROWS):
        def at(xs):
            return (xs[i] if i < len(xs) else "") or ""
        d = parse_date(at(dates))
        p = Payment(parse_amount(at(amounts)), d.isoformat() if d else "", at(to) if at(to) in PAID_TO else "",
                    at(methods) if at(methods) in METHODS else "", at(receipts) if at(receipts) in RECEIPT else "")
        if p != Payment():
            rows.append(p)
    return rows


# ---------------------------------------------------------------- amount over the cap
@dataclass
class Over:
    total: float | None
    cap: float | None
    over: float | None   # None: not calculated
    note: str


def amount_over_cap(total: float | None, country: str | None, worker: str) -> Over:
    """Money paid minus the official cap, never below zero. The 2017 order's caps are for male workers."""
    c = caps()
    name = c["names_bn"].get(country or "", "")
    cap = c["caps_bdt"].get(country or "")
    if worker == "female_other" or (worker == "female_domestic" and country != "SA"):
        return Over(total, None, None, "নারী কর্মীর এই কাজের জন্য কোনো সরকারি খরচের সীমা আমরা পাইনি, তাই হিসাব করা হয়নি। "
                                       "১৬১৩৫ নম্বরে ফোন করে জেনে নিন।")
    if worker == "female_domestic":
        cap = 0
        note = "সৌদি আরবে নারী গৃহকর্মীর খরচ শূন্য হওয়ার কথা। (আইনজীবীর যাচাই বাকি)"
    elif cap is None:
        return Over(total, None, None, "এই দেশের জন্য সরকারি খরচের সীমা আমাদের তালিকায় নেই, তাই হিসাব করা হয়নি।" if country
                    else "দেশের নাম জানা নেই, তাই হিসাব করা হয়নি।")
    else:
        note = f"{name} যেতে পুরুষ কর্মীর সরকারি সীমা {money(cap)} টাকা।"
        if not worker:
            note += " আপনি পুরুষ কর্মী হলে এই হিসাব খাটে।"
    if total is None:
        return Over(None, cap, None, note + " কত টাকা দিয়েছেন তা লেখা নেই, তাই হিসাব করা হয়নি।")
    return Over(total, cap, max(0.0, total - cap), note)


def payment_warnings(payments: list[Payment]) -> list[str]:
    found = {p.method for p in payments} | ({"no_receipt"} if any(p.receipt == "no" for p in payments) else set())
    return [text for key, text in WARNINGS.items() if key in found]


# ---------------------------------------------------------------- sections that may apply
SECTION_WHY = {
    "21": "সরকার অভিবাসন ব্যয়ের সর্বোচ্চ সীমা ঠিক করতে পারে। এখানে সীমার বেশি টাকা দেওয়ার কথা বলা হয়েছে।",
    "22": "এজেন্সিকে কর্মী ও নিয়োগকারীর মধ্যে লিখিত চুক্তি করাতে হয়। চুক্তির দায় এজেন্সি আর নিয়োগকারী দুজনেরই।",
    "27": "প্রতারণার শিকার ব্যক্তির আইনগত সহায়তা পাওয়ার অধিকার আছে।",
    "28": "আইন বা চুক্তি ভাঙার কারণে ক্ষতি হলে ক্ষতিপূরণের জন্য দেওয়ানি মামলা করা যায়।",
    "29": "বিপদে পড়া কর্মীর দেশে ফেরার আর দূতাবাসের সাহায্য পাওয়ার অধিকার আছে।",
    "31(খ)": "বিদেশে কাজের মিথ্যা আশ্বাস দিয়ে টাকা নেওয়া অপরাধ।",
    "31(গ)": "বৈধ কারণ ছাড়া পাসপোর্ট, ভিসা বা কাগজপত্র আটকে রাখা অপরাধ।",
    "31(ঘ)": "বেশি বেতন বা সুবিধার মিথ্যা আশ্বাস দিয়ে বিদেশে যেতে রাজি করানো অপরাধ।",
    "35A": "যে নিয়ম ভাঙার আলাদা শাস্তি আইনে নেই, তার জন্য এই ধারা। এটি ২০২৬ সালে যোগ হয়েছে; আপনার ঘটনার তারিখে এটি চালু ছিল কি না, "
           "আইনজীবীকে জিজ্ঞেস করুন।",
    "41": "সরকারের কাছে প্রতারণা, অবৈধভাবে টাকা নেওয়া বা চুক্তি ভাঙার অভিযোগ করা যায়।",
    "43": "আইন ভেঙে নেওয়া টাকা সরকার তদন্তের পর উদ্ধার করতে পারে, আর ক্ষতিগ্রস্ত ব্যক্তিকে দিতে পারে।",
}
JOB_RULES, PAY_RULES = {"R01", "R02", "R03", "R04"}, {"R10", "R11", "R12"}


def sections_for(rules: set[str], over: float | None, paid: bool, papers_held: bool, abroad: bool) -> list[dict]:
    """Which sections MAY apply. The wording never says that anyone broke the law."""
    want = []
    if over:
        want.append("21")
    if rules & ({"R07"} | PAY_RULES | {"R04"}):
        want.append("22")
    want += ["27", "28"]
    if abroad:
        want.append("29")
    if paid and rules & JOB_RULES:
        want.append("31(খ)")
    if papers_held:
        want.append("31(গ)")
    if rules & {"R01", "R02", "R04", "R10"}:
        want.append("31(ঘ)")
    if over or "R07" in rules:
        want.append("35A")
    want.append("41")
    if over or "31(খ)" in want:
        want.append("43")
    out = []
    for key in want:
        no, _, clause = key.partition("(")
        s = official.section(no)
        if s:  # no official text on file: leave the section out
            out.append({"key": key, "label": f"ধারা {s['section_bn']}" + (f"({clause}" if clause else ""), "title": s["title"],
                        "why": SECTION_WHY[key], "url": s["url"], "checked_bn": official.date_bn(s["fetched_at"])})
    return out


# ---------------------------------------------------------------- section 41 deadlines
def holidays() -> dict[str, list[str]]:
    try:
        return json.loads(HOLIDAYS_FILE.read_text(encoding="utf-8")).get("years", {})
    except (OSError, ValueError):
        return {}


def add_working_days(start: date, n: int, years: dict[str, list[str]] | None = None) -> tuple[date, bool]:
    """The n-th working day after start, and whether it is approximate (a year on the way has no holiday list)."""
    years = holidays() if years is None else years
    off = {d for days in years.values() for d in days}
    d, approximate = start, False
    while n:
        d += timedelta(days=1)
        approximate |= not years.get(str(d.year))
        if d.weekday() not in (4, 5) and d.isoformat() not in off:  # Friday, Saturday
            n -= 1
    return d, approximate


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def deadlines(received: date, ended: date | None = None, today: date | None = None) -> dict:
    """Section 41: investigation within 30 working days; settlement within 3 months of its end, if proven."""
    today = today or datetime.now(timezone(timedelta(hours=6))).date()
    investigate, approximate = add_working_days(received, 30)
    settle = add_months(ended or investigate, 3)
    s = official.section("41") or {}
    passed = ([] if ended or today <= investigate else ["investigation"]) + (["settlement"] if today > settle else [])
    return {
        "received": received.isoformat(), "received_bn": official.date_bn(received.isoformat()),
        "investigation_by": investigate.isoformat(), "investigation_by_bn": official.date_bn(investigate.isoformat()),
        "settle_by": settle.isoformat(), "settle_by_bn": official.date_bn(settle.isoformat()),
        "approximate": approximate, "passed": passed,
        "investigation_label": "তদন্ত শেষ হওয়ার শেষ দিন (৩০ কার্যদিবস)",
        "settle_label": "প্রমাণ হলে নিষ্পত্তির শেষ দিন (তদন্ত শেষের পর ৩ মাস)",
        "note_bn": (("তারিখটি আনুমানিক, কারণ সরকারি ছুটির তালিকা এখানে নেই। ছুটি থাকলে তারিখ পিছাবে। " if approximate else "")
                    + ("" if ended else "তদন্ত আগে শেষ হলে নিষ্পত্তির দিনও এগিয়ে আসবে। ")
                    + "আইনে এই সময় লেখা আছে, কিন্তু অফিস সময়মতো শেষ করবেই, এমন কথা আমরা দিতে পারি না।"),
        "action_bn": (("সময় পার হয়ে গেছে। " if passed else "সময় পার হলে ") + "অভিযোগের কপি হাতে নিয়ে ১৬১৩৫ নম্বরে ফোন করুন, "
                      "অথবা বিনা খরচে আইনি সহায়তার জন্য ১৬৬৯৯ নম্বরে।"),
        "law": {"label": "ধারা ৪১", "url": s.get("url", official.ACT_URL)},
    }


def ics(received: date, ended: date | None = None) -> str:
    """Both dates as an all-day calendar file (RFC 5545)."""
    d = deadlines(received, ended)
    about = " (আনুমানিক)" if d["approximate"] else ""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Protishruti//Complaint deadlines//BN", "CALSCALE:GREGORIAN"]
    for key, title in (("investigation_by", "অভিযোগের তদন্ত শেষ হওয়ার শেষ দিন"), ("settle_by", "অভিযোগ নিষ্পত্তির শেষ দিন")):
        day = date.fromisoformat(d[key])
        lines += ["BEGIN:VEVENT", f"UID:{key}-{day.isoformat()}@protishruti",
                  f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}", f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}", f"SUMMARY:{title}{about}",
                  "DESCRIPTION:সময় পার হলে ১৬১৩৫ বা ১৬৬৯৯ নম্বরে ফোন করুন। আইনি তথ্য\\, আইনি পরামর্শ নয়।",
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{title}", "TRIGGER:-P2D", "END:VALARM", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(_fold(x) + "\r\n" for x in lines)


def _fold(line: str) -> str:
    """Lines are at most 75 bytes; never cut inside a Bangla letter."""
    out, size = "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 73:
            out, size = out + "\r\n ", 1
        out, size = out + ch, size + n
    return out


# ---------------------------------------------------------------- the form, shared by the website and the app
def form_options() -> dict:
    def opts(d):
        return [{"value": k, "label": v} for k, v in d.items()]
    return {"workers": opts(WORKERS), "paid_to": opts(PAID_TO), "methods": opts(METHODS), "receipt": opts(RECEIPT),
            "max_rows": MAX_ROWS, "warnings": WARNINGS, "payment_rule": PAYMENT_RULE, "payment_rule_url": caps()["scope_url"],
            "over_label": OVER_LABEL, "filing": FILING, "disclaimer": DISCLAIMER}


# ---------------------------------------------------------------- the draft itself
def _country(result: dict, asked: str | None) -> str | None:
    known = caps()["names_bn"]
    for p in [result.get("promise") or {}] + (result.get("documents") or []):
        if p.get("country") in known:
            return p["country"]
    return asked if asked in known else None


def build(body: dict | None, payments: list[Payment], worker: str = "", country: str | None = None,
          papers_held: bool = False, abroad: bool = False) -> dict:
    """Everything the page shows, worked out by code from the saved record and the form."""
    result = (body or {}).get("result") or {}
    promise = result.get("promise") or {}
    worker = worker if worker in WORKERS else ""
    country = _country(result, country)
    typed = [p for p in payments if p.amount is not None]
    if not typed:  # nothing typed: use the amounts the worker already told us in the check
        said = [Payment(f["amount_bdt"], (parse_date(f.get("date")) or "") and f["date"], f["paid_to"] if f.get("paid_to") in PAID_TO else "")
                for f in promise.get("fees_paid") or [] if f.get("amount_bdt")]
        if said and payments:  # keep the other answers of the first row
            said[0].method, said[0].receipt = payments[0].method, payments[0].receipt
            said[0].date, said[0].paid_to = payments[0].date or said[0].date, payments[0].paid_to or said[0].paid_to
        payments = (said + payments[1:]) if said else payments
        typed = [p for p in payments if p.amount is not None]
    total = sum(p.amount for p in typed) if typed else None
    over = amount_over_cap(total, country, worker)

    # R05 is worked out again here, because the form may correct the amount or say the worker is a woman
    flags = [f for f in result.get("flags") or [] if f["severity"] != "info" and f["rule_id"] != "R05"]
    if over.over:
        flags.append({"rule_id": "R05", "severity": "critical", "title_bn": "সরকারি সীমার চেয়ে বেশি টাকা দেওয়া হয়েছে",
                      "found": f"সরকারি সীমা {money(over.cap)} টাকা, দেওয়া হয়েছে {money(over.total)} টাকা",
                      "source": "বিএমইটির নোটিশ, " + official.date_bn(caps()["as_of"])})
        flags.sort(key=lambda f: f["severity"] != "critical")
    rules = {f["rule_id"] for f in flags}
    docs = {d["source"]: d for d in result.get("documents") or []}
    slips = result.get("payslips") or []
    abroad = abroad or bool(slips)

    def has(there) -> str:
        return "আছে" if there else "নেই"
    evidence = [("কথার রেকর্ড বা লেখা প্রতিশ্রুতি", has(result.get("transcript"))), ("ভিসার কপি", has("visa" in docs)),
                ("চাকরির চুক্তিপত্র", has("contract" in docs)), ("ডিমান্ড লেটার", has("demand_letter" in docs)),
                ("টাকার রসিদ", has(any(p.receipt == "yes" for p in payments))),
                ("ব্যাংকের কাগজ", has(any(p.method == "agency_bank" for p in payments)))]
    if abroad:
        evidence.append(("বেতনের স্লিপ", has(slips)))

    asks = ["আমার অভিযোগের তদন্ত করা হোক।"]
    if over.over:
        asks.append(f"সরকারি সীমার অতিরিক্ত {money(over.over)} টাকা ফেরতের বিষয়ে ব্যবস্থা নেওয়া হোক।")
    elif total:
        asks.append("আমার দেওয়া টাকার হিসাব আর রসিদ দেখা হোক, আর পাওনা থাকলে ফেরতের বিষয়ে ব্যবস্থা নেওয়া হোক।")
    if papers_held:
        asks.append("আমার পাসপোর্ট ও কাগজপত্র ফেরত দেওয়া হোক।")
    if rules & (JOB_RULES | {"R07"}):
        asks.append("প্রতিশ্রুত কাজ, বেতন আর চুক্তির বিষয়ে লিখিত ব্যাখ্যা নেওয়া হোক।")
    if abroad:
        asks.append("প্রয়োজন হলে দেশে ফেরার ব্যবস্থায় সাহায্য করা হোক।")
    asks.append("ক্ষতিপূরণ আর আইনগত সহায়তার বিষয়ে আমাকে জানানো হোক।")

    return {"record_id": (body or {}).get("record_id"), "hash": (body or {}).get("hash"),
            "created_bn": official.date_bn((body or {}).get("created_utc")), "transcript": result.get("transcript"),
            "country": country, "country_bn": caps()["names_bn"].get(country or "", ""), "worker_bn": WORKERS.get(worker, ""),
            "promise": promise, "flags": flags, "payments": payments, "total": total, "over": over,
            "warnings": payment_warnings(payments), "sections": sections_for(rules, over.over, bool(total), papers_held, abroad),
            "asks": asks, "evidence": evidence}


DEMO_ID = "SPECIMEN-DEMO"


def demo() -> dict:
    """The SPECIMEN case for the stage: rules run on invented data, no AI and no saved record needed."""
    from . import rules
    promise = Promise(source="voice_note", job_title="ড্রাইভার (driver)", country="SA", fees_paid=[Fee(amount_bdt=450000, paid_to="broker")])
    visa = Promise(source="visa", job_title="লোডার (loader)", country="SA")
    result = CheckResult(transcript="নমুনা: সৌদি আরবে ড্রাইভারের চাকরি দেবে বলেছে। চার লাখ পঞ্চাশ হাজার টাকা নগদ দিয়েছি।", promise=promise,
                         documents=[visa], flags=rules.run_rules(promise, [visa]), not_checked=[], explanation_bn="SPECIMEN").model_dump()
    digest = hashlib.sha256(json.dumps(result, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    body = {"record_id": DEMO_ID, "hash": digest, "created_utc": datetime.now(timezone.utc).date().isoformat(), "result": result}
    return build(body, [Payment(450000, "2026-11-10", "broker", "cash", "no")], worker="male")


# ---------------------------------------------------------------- the draft in a chat
def render_text(d: dict) -> str:
    """The same draft as render(), as a chat message."""
    p, o = d["promise"], d["over"]
    salary = p.get("monthly_salary") or {}
    said = [("দেশ", d["country_bn"]), ("কাজ", p.get("job_title")),
            ("মাসিক বেতন", f"{money(salary['amount'])} {salary.get('currency') or ''}".strip() if salary.get("amount") else ""),
            ("কর্মী", d["worker_bn"]), ("এজেন্সির RL নম্বর", p.get("agency_license_no"))]
    specimen = d["record_id"] == DEMO_ID
    out = ["*অভিযোগের খসড়া*" + (" (নমুনা · SPECIMEN, সব তথ্য বানানো)" if specimen else "") + f"\n{official.ACT_BN}, ধারা ৪১",
           "নাম, ঠিকানা, ফোন আর যাঁর বিরুদ্ধে অভিযোগ তাঁর নাম কাগজে হাতে লিখবেন। এখানে লিখবেন না।"]
    if any(v for _, v in said):
        out.append("*কী বলা হয়েছিল*\n" + "\n".join(f"{k}: {v}" for k, v in said if v))
    if d["transcript"]:
        out.append(f"“{d['transcript']}”")
    if d["flags"]:
        out.append("*কাগজে যা মেলেনি*\n" + "\n".join(
            f"• {f['title_bn']}" + (f"। বলা হয়েছিল: {f['promised']}" if f.get("promised") else "") + (f"। পাওয়া গেছে: {f['found']}" if f.get("found") else "")
            for f in d["flags"]))
    elif d["record_id"]:
        out.append("দেখানো কাগজে অমিল পাওয়া যায়নি। এর মানে চাকরিটি নিরাপদ, তা নয়।")
    rows = [f"• {money(x.amount) + ' টাকা' if x.amount is not None else 'পরিমাণ লেখা নেই'}"
            + "".join(f", {v}" for v in (official.date_bn(x.date), PAID_TO.get(x.paid_to), METHODS.get(x.method)) if v)
            + (f", রসিদ {RECEIPT[x.receipt]}" if x.receipt else "") for x in d["payments"]]
    pay = rows + ([f"মোট: {money(d['total'])} টাকা"] if d["total"] is not None else [])
    pay += [f"*{OVER_LABEL}: {money(o.over)} টাকা*"] if o.over is not None else []
    pay += [o.note + (f" সূত্র: বিএমইটির নোটিশ, {official.date_bn(caps()['as_of'])}, {caps()['official_url']}" if o.cap else "")]
    pay += [f"⚠ {' '.join(d['warnings'])} {PAYMENT_RULE} {caps()['scope_url']}"] if d["warnings"] else []
    out.append("*টাকার হিসাব*\n" + "\n".join(pay))
    out.append("*আইনের যেসব ধারা প্রযোজ্য হতে পারে*\n" + "\n".join(f"• {s['label']}: {s['why']}\n{s['url']}" for s in d["sections"]))
    out.append("*আমি যা চাই*\n" + "\n".join(f"{str(i).translate(BN)}. {a}" for i, a in enumerate(d["asks"], 1)))
    out.append("*প্রমাণ*\n" + "\n".join(f"{k}: {v}" for k, v in d["evidence"]))
    if d["record_id"] and not specimen:
        out.append(f"রেকর্ডের তারিখ: {d['created_bn']}\nহ্যাশ (SHA-256): {d['hash']}")
    return "\n\n".join(out + [DISCLAIMER, FILING])


# A chat has no form to post, so its printable page waits here for an hour: in memory only, never in a file.
KEEP_S, MAX_KEPT = 3600, 500
_kept: dict[str, tuple[float, str, dict]] = {}  # token -> (until, whose, draft)
_kept_lock = threading.Lock()


def keep(d: dict, owner: str) -> str:
    """An address nobody can guess for one draft."""
    token, now = secrets.token_urlsafe(24), time.time()
    with _kept_lock:
        for t in [t for t, (until, _, _) in _kept.items() if until < now]:
            del _kept[t]
        while len(_kept) >= MAX_KEPT:
            del _kept[next(iter(_kept))]
        _kept[token] = (now + KEEP_S, owner, d)
    return token


def kept(token: str) -> dict | None:
    with _kept_lock:
        until, _, d = _kept.get(token, (0, "", None))
        return d if until > time.time() else None


def forget(owner: str) -> None:
    with _kept_lock:
        for t in [t for t, (_, who, _) in _kept.items() if who == owner]:
            del _kept[t]


def render(d: dict, *, lost_record: bool = False) -> str:
    """The printable page: same look as the record page (app/record.py)."""
    e = html.escape
    specimen = d["record_id"] == DEMO_ID
    blank = '<span class="fill"></span>'

    def table(rows):
        return '<table class="who">' + "".join(f"<tr><th>{e(a)}</th><td>{b}</td></tr>" for a, b in rows) + "</table>"
    p = d["promise"]
    salary = (p.get("monthly_salary") or {})
    promised = [("দেশ", e(d["country_bn"]) or blank), ("কাজ", e(p.get("job_title") or "") or blank),
                ("মাসিক বেতন", e(f"{money(salary['amount'])} {salary.get('currency') or ''}") if salary.get("amount") else blank)]
    flags = "".join(f"""<div class="flag {e(f['severity'])}"><div class="sev">{e(record.SEVERITY_BN.get(f['severity'], ''))}<small>{e(f['rule_id'])}</small></div>
<div><b>{e(f['title_bn'])}</b><dl>{f"<dt>যা বলা হয়েছিল</dt><dd>{e(str(f['promised']))}</dd>" if f.get('promised') else ''}
{f"<dt>যা পাওয়া গেছে</dt><dd>{e(str(f['found']))}</dd>" if f.get('found') else ''}</dl></div></div>""" for f in d["flags"])
    if not flags:
        flags = ("<p>এই খসড়ার সাথে কোনো যাচাইয়ের রেকর্ড নেই। কী বলা হয়েছিল আর কাগজে কী আছে, তা নিচে হাতে লিখুন।</p>" + '<p class="lines"></p>' * 3
                 if not d["record_id"] else "<p>দেখানো কাগজে অমিল পাওয়া যায়নি। এর মানে চাকরিটি নিরাপদ, তা নয়।</p>")
    rows = "".join(f"""<tr><td>{e(official.date_bn(x.date)) or '—'}</td><td>{e(PAID_TO.get(x.paid_to, '—'))}</td><td>{e(METHODS.get(x.method, '—'))}</td>
<td>{e(RECEIPT.get(x.receipt, '—'))}</td><td class="n">{money(x.amount) if x.amount is not None else '—'}</td></tr>""" for x in d["payments"])
    pay = (f"""<div class="scroll"><table class="pay"><thead><tr><th>তারিখ</th><th>কাকে</th><th>কীভাবে</th><th>রসিদ</th><th class="n">টাকা</th></tr></thead><tbody>{rows}</tbody>
{f'<tfoot><tr><td colspan="4">মোট</td><td class="n">{money(d["total"])}</td></tr></tfoot>' if d["total"] is not None else ''}</table></div>"""
           if rows else "<p>টাকা দেওয়ার কোনো তথ্য লেখা হয়নি।</p>")
    o = d["over"]
    over = (f'<div class="over"><span>{OVER_LABEL}</span><strong>{money(o.over)} টাকা</strong></div>' if o.over is not None else "")
    src = f'<a href="{e(caps()["official_url"])}">বিএমইটির নোটিশ, {e(official.date_bn(caps()["as_of"]))}</a>'
    warn = (f"<ul class='warn'>{''.join(f'<li>{e(w)}</li>' for w in d['warnings'])}</ul><p class='en'>{e(PAYMENT_RULE)} "
            f'<a href="{e(caps()["scope_url"])}">সরকারি নোটিশ</a></p>' if d["warnings"] else "")
    secs = "".join(f"""<li><b>{e(s['label'])}: {e(s['title'])}</b> <span class="may">প্রযোজ্য হতে পারে</span><br>{e(s['why'])}
<br><a href="{e(s['url'])}">{e(s['url'].removeprefix('https://'))}</a> <span class="en">সর্বশেষ যাচাই: {e(s['checked_bn'])}</span></li>""" for s in d["sections"])
    ev = "".join(f"<tr><th>{e(a)}</th><td class=\"{'yes' if b == 'আছে' else 'no'}\">{b}</td></tr>" for a, b in d["evidence"])
    ident = (f"""<div class="hash"><b>রেকর্ড নম্বর</b><code>{e(d['record_id'])}</code><b>রেকর্ড হ্যাশ (SHA-256)</b><code>{e(d['hash'] or '')}</code>
<b>রেকর্ডের তারিখ</b> {e(d['created_bn'])}</div>""" if d["record_id"] else "")
    lost = '<p class="note">রেকর্ডটি পাওয়া যায়নি। হয়তো মুছে ফেলা হয়েছে বা মেয়াদ শেষ। আবার যাচাই করে খসড়া বানালে অমিলগুলো এখানে আসবে।</p>' if lost_record else ""
    mark = ('<p class="note"><b>নমুনা · SPECIMEN।</b> এই মানুষ, কাগজ আর টাকা সব বানানো। জমা দেওয়ার জন্য নয়।</p>' if specimen
            else '<p class="note">প্রোটোটাইপ: শুধু নমুনা তথ্য দিন। Prototype with synthetic data only.</p>' if not config.ALLOW_REAL_DATA else "")
    today = official.date_bn(datetime.now(timezone(timedelta(hours=6))).date().isoformat())
    return f"""<!doctype html><html lang="bn"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>অভিযোগের খসড়া{' (নমুনা)' if specimen else ''}</title>{record.FONTS}<style>{record.STYLE}{STYLE}</style></head><body><div class="sheet">
<header><img class="logo" src="/brand/icon.svg" width="48" height="48" alt=""><div style="flex:1"><h1>অভিযোগের খসড়া</h1><p>{e(official.ACT_BN)}, ধারা ৪১</p></div>
<div class="id">{e(d['record_id'] or '')}<br>{today}</div></header><main>{mark}{lost}
<div class="actions top"><button onclick="print()">প্রিন্ট বা PDF সেভ করুন</button></div>
<h2>১. অভিযোগকারী ও অভিযুক্ত</h2><p class="en">নাম, ফোন আর পরিচয় নম্বর প্রিন্ট করার পর হাতে লিখুন। আমরা এগুলো চাই না, রাখিও না।</p>
<h3>অভিযোগকারী</h3>{table([('নাম', blank), ('ঠিকানা', blank), ('ফোন', blank), ('কর্মী', e(d['worker_bn']) or blank)])}
<h3>যাঁর বিরুদ্ধে অভিযোগ</h3>{table([('নাম', blank), ('এজেন্সি ও লাইসেন্স (RL) নম্বর', e(p.get('agency_license_no') or '') or blank), ('ঠিকানা ও ফোন', blank)])}
<h2>২. কী বলা হয়েছিল, কাগজে কী আছে</h2>{table(promised)}
{f"<blockquote>{e(d['transcript'])}</blockquote>" if d['transcript'] else ''}{flags}
<h2>৩. টাকা দেওয়ার হিসাব</h2>{pay}{over}<p class="en">{e(o.note)}{' সূত্র: ' + src if o.cap else ''}</p>{warn}
<h2>৪. আইনের যেসব ধারা প্রযোজ্য হতে পারে</h2><ul class="secs">{secs}</ul>
<h2>৫. আমি যা চাই</h2><ol>{''.join(f'<li>{e(a)}</li>' for a in d['asks'])}</ol>
<h2>৬. প্রমাণের তালিকা</h2><table class="who">{ev}</table>
<h2>৭. রেকর্ড</h2>{ident or '<p>কোনো রেকর্ড যোগ করা হয়নি।</p>'}
<div class="sign"><span>তারিখ</span><span>অভিযোগকারীর সই</span></div>
<p class="note">{e(DISCLAIMER)}</p><p class="en">{e(FILING)}</p>
</main></div></body></html>"""


STYLE = """
h3{font-size:16px;margin:14px 0 4px}table{border-collapse:collapse;width:100%;background:#fff}
th,td{border:1px solid var(--line);padding:7px 10px;text-align:left;vertical-align:top;font-size:15px;font-weight:400}
.who th{width:38%;color:var(--muted)}.fill{display:block;height:1.65em}.pay thead th{color:var(--muted);font-size:14px}
.n{text-align:right;white-space:nowrap}tfoot td{font-weight:700}.scroll{overflow-x:auto}
.over{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;border:2px solid var(--red);background:#fff;padding:10px 14px;margin:12px 0 6px}
.over strong{font:400 26px/1.3 'Tiro Bangla',serif;color:var(--red)}.warn li{color:var(--red);font-weight:600}
.secs{list-style:none;padding:0}.secs li{background:#fff;border:1px solid var(--line);padding:10px 14px;margin:8px 0;break-inside:avoid}
.secs a{word-break:break-all;color:var(--green)}.may{border:1px solid var(--gold);border-radius:99px;padding:0 9px;font-size:13px;white-space:nowrap}
.yes{color:var(--green);font-weight:700}.no{color:var(--red);font-weight:700}.lines{border-bottom:1px solid var(--muted);height:30px;margin:0}
.sign{display:flex;justify-content:space-between;gap:24px;margin:64px 0 20px}.sign span{border-top:1px solid var(--ink);padding-top:4px;min-width:38%}
.flag,tr,.over,.hash,.sign{break-inside:avoid}h2,h3{break-after:avoid}
@media print{*{-webkit-print-color-adjust:exact;print-color-adjust:exact}.sheet{overflow:visible}a{color:inherit;text-decoration:none}}
ol{list-style:bengali}
@media print{body{font-size:13.5px;line-height:1.5}h2{margin:14px 0 6px;font-size:18px}th,td{padding:4px 8px;font-size:13.5px}main{padding:4px 18px 8px}
.secs li{padding:6px 12px;margin:5px 0}.flag{padding:7px 12px;margin:6px 0}.sign{margin:44px 0 12px}header{padding:14px 18px}.note{margin-top:10px}p{margin:6px 0}}
@page{margin:10mm}
"""
