"""Turn a voice-note transcript into a Promise (LLM, with an offline fallback)."""
from __future__ import annotations

import logging
import re
import unicodedata

from . import config, llm, prompts
from .redact import redact, redact_promise, to_ascii_digits
from .schema import Evidence, Fee, Money, Promise, promise_from_model_output

log = logging.getLogger("protishruti")

COUNTRY_WORDS = {
    "SA": ["সৌদি", "saudi", "রিয়াদ", "riyadh", "জেদ্দা", "jeddah"],
    "MY": ["মালয়েশিয়া", "মালয়েশিয়া", "malaysia"],
    "QA": ["কাতার", "qatar", "দোহা"],
    "AE": ["দুবাই", "dubai", "আমিরাত", "uae"],
    "OM": ["ওমান", "oman"],
    "KW": ["কুয়েত", "কুয়েত", "kuwait"],
    "RU": ["রাশিয়া", "রাশিয়া", "russia"],
    "BH": ["বাহরাইন", "bahrain"],
    "JO": ["জর্ডান", "jordan"],
    "LB": ["লেবানন", "lebanon"],
    "IQ": ["ইরাক", "iraq"],
    "LY": ["লিবিয়া", "লিবিয়া", "libya"],
    "EG": ["মিসর", "মিশর", "egypt"],
    "MV": ["মালদ্বীপ", "maldives"],
    "BN": ["ব্রুনাই", "brunei"],
    "SG": ["সিঙ্গাপুর", "singapore"],
    "JP": ["জাপান", "japan"],
}
JOB_WORDS = {
    "factory worker": ["ফ্যাক্টরি", "কারখানা", "factory"],
    "cleaner": ["ক্লিনার", "পরিচ্ছন্ন", "cleaner"],
    "driver": ["ড্রাইভার", "driver"],
    "construction worker": ["নির্মাণ", "construction"],
    "domestic worker": ["বাসাবাড়ি", "গৃহকর্মী", "housemaid"],
    "hotel worker": ["হোটেল", "রেস্টুরেন্ট", "hotel"],
    "loader": ["লোডার", "loader"],
}


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# Spoken amounts: "৪ লাখ ৫০ হাজার", "সাড়ে চার লাখ", "দেড় লাখ", "4 lakh 50 hajar"
_ONES = ("এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ বিশ "
         "একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ ঊনত্রিশ ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ "
         "ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ "
         "সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ পঞ্চাশ").split()
NUMBER_WORDS = {_nfc(w): i for i, w in enumerate(_ONES, 1)} | {_nfc(w): n for w, n in {
    "পাচ": 5, "এগার": 11, "বার": 12, "পনের": 15, "ষোল": 16, "সতের": 17, "আঠার": 18, "কুড়ি": 20, "উনত্রিশ": 29,
    "পয়ত্রিশ": 35, "উনপঞ্চাশ": 49, "পঞ্চান্ন": 55, "ষাট": 60, "পঁয়ষট্টি": 65, "সত্তর": 70, "পঁচাত্তর": 75, "আশি": 80,
    "পঁচাশি": 85, "নব্বই": 90, "পঁচানব্বই": 95, "দেড়": 1.5, "আড়াই": 2.5, "ek": 1, "dui": 2, "tin": 3, "char": 4,
    "pach": 5, "panch": 5, "der": 1.5, "arai": 2.5}.items()}
OFFSETS = {_nfc("সাড়ে"): 0.5, _nfc("সোয়া"): 0.25, _nfc("পৌনে"): -0.25, "sare": 0.5}
UNITS = {_nfc(w): n for w, n in {"কোটি": 10_000_000, "crore": 10_000_000, "লাখ": 100_000, "লক্ষ": 100_000,
         "lakh": 100_000, "lac": 100_000, "হাজার": 1_000, "thousand": 1_000, "hajar": 1_000, "hazar": 1_000,
         "k": 1_000, "শত": 100, "শো": 100, "শ": 100}.items()}


def _any(words) -> str:
    return "|".join(sorted(map(re.escape, words), key=len, reverse=True))


_WORD = r"[a-z\u0980-\u09ff]"  # a number word must stand alone, not sit inside another word
_NUM = r"\d[\d,]*(?:\.\d+)?"
_SHORT = ("k", _nfc("শত"), _nfc("শো"), _nfc("শ"))
_UNIT = rf"(?:(?:{_any(u for u in UNITS if u not in _SHORT)})|(?:{_any(_SHORT)})(?!{_WORD}))"
_PART = (rf"(?:(?<!{_WORD})(?:(?:{_any(OFFSETS)})\s*)?(?:{_NUM}|(?:{_any(NUMBER_WORDS)})(?!{_WORD}))\s*{_UNIT})")
AMOUNT = rf"({_PART}(?:\s*{_PART})*|{_NUM})"


def _amount(said: str) -> float:
    """Add up the parts of an amount: "4 লাখ 50 হাজার" -> 450000."""
    total = 0.0
    parts = re.findall(rf"({_any(OFFSETS)})?\s*({_NUM}|{_any(NUMBER_WORDS)})\s*({_UNIT})?", said)
    for offset, num, unit in parts:
        n = NUMBER_WORDS[num] if num in NUMBER_WORDS else float(num.replace(",", ""))
        total += (n + OFFSETS.get(offset, 0)) * UNITS.get(unit, 1)
    return total


CURRENCY_WORDS = {_nfc(w): c for w, c in {
    "টাকা": "BDT", "taka": "BDT", "tk": "BDT", "bdt": "BDT", "রিঙ্গিত": "MYR", "রিংগিত": "MYR", "ringgit": "MYR",
    "দিরহাম": "AED", "dirham": "AED", "রিয়াল": "RIAL", "riyal": "RIAL", "rial": "RIAL", "দিনার": "DINAR",
    "dinar": "DINAR", "ডলার": "USD", "dollar": "USD", "usd": "USD", "রুবল": "RUB", "ruble": "RUB",
    "রুপিয়া": "MVR", "rufiyaa": "MVR", **{c.lower(): c for c in (
        "SAR", "MYR", "QAR", "AED", "OMR", "KWD", "BHD", "JOD", "IQD", "LYD", "LBP", "EGP", "MVR", "BND", "RUB")}}.items()}
# Riyal and dinar are used by several countries, so the country decides
BY_COUNTRY = {"RIAL": {"SA": "SAR", "QA": "QAR", "OM": "OMR"},
              "DINAR": {"KW": "KWD", "BH": "BHD", "JO": "JOD", "IQ": "IQD", "LY": "LYD"}}


def _currency(text: str, country: str | None) -> tuple[bool, str | None]:
    """(a currency was named, its ISO code). The code is None when the country is needed but not known."""
    m = re.search(rf"(?<!{_WORD})(?:{_any(CURRENCY_WORDS)})", text)
    if not m:
        return False, None
    cur = CURRENCY_WORDS[m.group(0)]
    if cur in BY_COUNTRY:
        named = next((c for c, words in COUNTRY_WORDS.items() if any(_nfc(w).lower() in text[:m.start()] for w in words)), None)
        return True, BY_COUNTRY[cur].get(named) or BY_COUNTRY[cur].get(country)
    return True, cur


def heuristic_extract(transcript: str) -> Promise:
    """Offline fallback: keyword and number patterns. Good enough for demos and tests only."""
    t = unicodedata.normalize("NFC", to_ascii_digits(transcript)).lower()
    p = Promise(source="voice_note")
    for code, words in COUNTRY_WORDS.items():
        if any(unicodedata.normalize("NFC", w).lower() in t for w in words):
            p.country = code
            break
    for job, words in JOB_WORDS.items():
        words = [unicodedata.normalize("NFC", w) for w in words]
        if any(w.lower() in t for w in words):
            p.job_title = job
            p.evidence.append(Evidence(field="job_title", span=next(w for w in words if w.lower() in t), confidence=0.5))
            break
    # Words between a keyword and its amount: short, in the same sentence, not reaching into the salary
    gap = r"((?:(?!বেতন|salary)[^\d।\n]){0,15}?)"
    # What may follow an amount before its currency: "১৫০০ সৌদি রিয়াল"
    after = r"((?:\s*[^\s\d।,.]+){0,2})"
    salary_at = None
    m = re.search(rf"(?:বেতন|salary){gap}{AMOUNT}{after}", t)
    if m:
        named, cur = _currency(m.group(1), p.country)
        if not named:
            named, cur = _currency(m.group(3), p.country)
        amount = _amount(m.group(2))
        if not named and amount >= 10_000:
            cur = "BDT"  # a bare "৩৫ হাজার" is taka; a bare "১৫০০" could be riyal, so it stays unknown
        p.monthly_salary = Money(amount=amount, currency=cur)
        p.evidence.append(Evidence(field="monthly_salary", span=m.group(0)[:m.end(2) - m.start()], confidence=0.5))
        salary_at = m.start(2)
    paid_words = _nfc("খরচ|দিয়েছি|দিলাম|নিয়েছে|নিছে|fee|paid|cost")
    fee_patterns = [rf"(?:{paid_words}){gap}{AMOUNT}",                         # "paid 4 lakh"
                    rf"(){AMOUNT}\s*(?:টাকা|taka|tk)?\s*(?:{paid_words})"]     # "৪ লাখ টাকা দিয়েছি"
    seen = {salary_at}
    for pat in fee_patterns:
        for m in re.finditer(pat, t):
            if m.start(2) in seen:
                continue
            amt = _amount(m.group(2))
            if amt >= 10_000:
                seen.add(m.start(2))
                p.fees_paid.append(Fee(amount_bdt=amt, paid_to="broker"))
                p.evidence.append(Evidence(field="fees_paid", span=m.group(0), confidence=0.5))
    m = re.search(r"\brl[-\s]?(\d{3,4})\b", t)
    if m:
        p.agency_license_no = f"RL-{m.group(1)}"
    m = re.search(r"(?:কোম্পানি|company)\s+([^\s,।]+(?:\s+[^\s,।]+)?)", transcript, re.I)
    if m:
        p.employer_name = m.group(1)
    if any(w in t for w in ["চুক্তি নাই", "চুক্তিপত্র নাই", "কোনো কাগজ দেয় নাই", "no contract"]):
        p.has_written_contract = False
    return p


def extract_promise(transcript: str, from_voice: bool = False) -> Promise:
    """Typed text: offline extractor unless LLM_EXTRACT. Speech-to-text output (numbers spoken as
    words, "আর এল নাইন..." for RL-9001) goes to the AI by default, with the offline one as fallback."""
    clean = redact(transcript)
    use_ai = config.LLM_EXTRACT or (from_voice and config.LLM_EXTRACT_VOICE)
    if config.LLM_PROVIDER == "mock" or not use_ai:
        return heuristic_extract(clean)
    try:
        data = llm.call(prompts.EXTRACT_PROMISE_V1, f"Transcript:\n{clean}")
        return redact_promise(promise_from_model_output(data, "voice_note"))
    except Exception:  # API down, quota, bad JSON: fall back to the offline extractor
        log.exception("LLM extraction failed; using heuristic extractor")
        return heuristic_extract(clean)
