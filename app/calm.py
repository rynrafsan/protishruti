"""A calm reply when a message has nothing in it to check: an insult, or random text.

Angry messages with real facts ("the broker is a thief, he took 4 lakh") are checked as usual: an insult alone
never blocks anyone. The words below only choose the reply; app/rules.py still decides every flag.
"""
from __future__ import annotations

import re
import unicodedata

from . import config
from .schema import Promise

ASK_FACTS = ("দালাল কী কাজ, কোন দেশ আর কত বেতন বলেছে, আর কত টাকা নিয়েছে, তা লিখুন। "
             "যেমন: সৌদিতে ড্রাইভারের কাজ, বেতন ৩৫ হাজার টাকা, ৪ লাখ টাকা দিয়েছি। জরুরি হলে ১৬১৩৫ নম্বরে ফোন করুন।")
NO_FACTS = "এই লেখায় যাচাই করার মতো তথ্য পাওয়া যায়নি। " + ASK_FACTS
UPSET = "আপনার রাগ বা কষ্ট হওয়া স্বাভাবিক। " + ASK_FACTS
UPSET_ASK = ("আপনার রাগ বা কষ্ট হওয়া স্বাভাবিক। কী হয়েছে, তা লিখুন, যেমন: দালাল টাকা নিয়ে ফেরত দিচ্ছে না, কোথায় অভিযোগ করব? "
             "জরুরি হলে ১৬১৩৫ নম্বরে ফোন করুন। দেশে জীবনের ঝুঁকি থাকলে ৯৯৯।")

# Matched from the start of a word, so endings do not matter
INSULTS = ("চুদ", "চোদ", "মাদারচোদ", "মাদারচুদ", "বোকাচোদা", "খানকি", "খানকির", "মাগি", "মাগী", "কুত্তা", "কুত্তার", "শুয়োর", "শুয়ার",
           "হারামি", "হারামজাদ", "গান্ডু", "chud", "chod", "choda", "madarchod", "motherchod", "bokachoda", "khanki", "magi", "kutta",
           "kuttar", "shuor", "shuyor", "harami", "haramjad", "gandu", "fuck", "motherfuck", "bitch", "bastard", "asshole")
WHOLE = ("বাল", "শালা", "শালার", "bal", "baal", "shala", "sala")
# Any of these means the worker is telling us something, so the normal path answers
TOPIC = ("কাজ", "চাকরি", "চাকুরি", "ভিসা", "বেতন", "টাকা", "লাখ", "হাজার", "রিয়াল", "দিনার", "দিরহাম", "রিঙ্গিত", "ডলার", "বিদেশ",
         "পাসপোর্ট", "চুক্তি", "কাগজ", "লাইসেন্স", "কোম্পানি", "এজেন্সি", "ওভারটাইম", "ফ্লাইট", "টিকিট", "মেডিকেল", "মালিক", "কফিল",
         "মারধর", "মেরেছে", "মারছে", "নির্যাতন", "অত্যাচার", "গালি", "ধর্ষণ", "সাহায্য", "বাঁচা", "অভিযোগ", "মামলা", "পুলিশ", "থানা",
         "দূতাবাস", "কোথায়", "কী করব", "কি করব", "কীভাবে", "কিভাবে", "ফেরত", "আটক",
         "kaj", "kam", "chakri", "job", "work", "visa", "beton", "salary", "taka", "tk", "lakh", "lac", "hajar", "hazar", "thousand",
         "riyal", "rial", "dinar", "dirham", "ringgit", "dollar", "bidesh", "abroad", "passport", "chukti", "contract", "kagoj",
         "license", "licence", "company", "agency", "overtime", "flight", "ticket", "medical", "malik", "kofil", "kafil", "mardhor",
         "nirjaton", "help", "shahajjo", "sahajjo", "bacha", "complain", "ovijog", "police", "embassy", "kothay", "ki korbo", "kivabe",
         "ferot", "pay", "paid", "money", "wage", "beat", "abuse")
_LETTER = r"[a-z\u0980-\u09ff]"


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower()


def _starts(words, text: str, whole: bool = False) -> bool:
    any_word = "|".join(re.escape(_norm(w)) for w in words)
    return re.search(rf"(?<!{_LETTER})(?:{any_word})" + (rf"(?!{_LETTER})" if whole else ""), text) is not None


def insulting(text: str) -> bool:
    t = _norm(text)
    return _starts(INSULTS, t) or _starts(WHOLE, t, whole=True)


def on_topic(text: str) -> bool:
    return _starts(TOPIC, _norm(text))


def _has_fact(p: Promise) -> bool:
    return bool(p.employer_name or p.job_title or p.visa_category or p.country or p.monthly_salary.amount or p.hours_per_day
                or p.contract_months or p.fees_paid or p.agency_license_no or p.visa_expiry or p.has_written_contract is not None)


def nothing_to_check(text: str, promise: Promise) -> tuple[str, str] | None:
    """(code, reply) when a text without papers has nothing to check. The app shows its own words for the code."""
    if not config.FEATURE_CALM_REPLY or _has_fact(promise) or on_topic(text):
        return None
    if insulting(text):
        return "no_facts_upset", UPSET
    return "no_facts", NO_FACTS


def only_insult(text: str) -> str | None:
    """The reply to a question or chat message that is an insult and nothing else."""
    return UPSET_ASK if config.FEATURE_CALM_REPLY and insulting(text) and not on_topic(text) else None
