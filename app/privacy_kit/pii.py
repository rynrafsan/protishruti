"""Small helpers: pseudonymous user references, a log scrubber, consent records.

    from privacy_kit.pii import pseudonym, ScrubFilter, consent_record

    user_ref = pseudonym(wa_id, os.environ["PSEUDONYM_KEY"])   # store this, not the phone number
    logging.getLogger().addFilter(ScrubFilter())                # passports/NIDs/phones never reach logs
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import time

_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Order matters: phone before the generic long-number rule.
_PATTERNS = [
    ("[PHONE]", re.compile(r"(?<![0-9A-Za-z])(?:\+?880|0)1[3-9][0-9]{8}(?![0-9])")),
    ("[PASSPORT]", re.compile(r"(?<![0-9A-Za-z])(?:[A-Z]{2}[0-9]{7}|[A-Z][0-9]{8})(?![0-9A-Za-z])")),
    ("[ID_NUMBER]", re.compile(r"(?<![0-9A-Za-z])[0-9]{9,17}(?![0-9A-Za-z])")),
    ("[EMAIL]", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("[IBAN]", re.compile(r"(?<![0-9A-Za-z])[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}(?![0-9A-Za-z])")),
]


def scrub(text: str) -> str:
    """Replace identity numbers in free text. Bangla digits are handled."""
    out = text.translate(_DIGITS)
    for label, pattern in _PATTERNS:
        out = pattern.sub(label, out)
    return out


class ScrubFilter(logging.Filter):
    """Attach to the root logger so no handler ever sees raw identifiers."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = scrub(record.getMessage())
            record.args = ()
        except Exception:
            pass
        return True


def pseudonym(value: str, key: str) -> str:
    """Keyed hash of a phone number / WhatsApp ID.

    The same person always maps to the same reference (so rate limits, consent
    and "delete my data" still work) but the reference cannot be reversed or
    recomputed without the server-side key.
    """
    if not key:
        raise ValueError("pseudonym key is empty")
    return hmac.new(key.encode(), value.strip().encode(), hashlib.sha256).hexdigest()[:32]


CONSENT_VERSION = "2026-12-25"

CONSENT_TEXT_BN = (
    "যাচাই করার জন্য আপনার দেওয়া ভয়েস নোট, লেখা ও কাগজের ছবি আমরা ব্যবহার করব। "
    "পাসপোর্ট, এনআইডি ও ফোন নম্বর আমাদের সার্ভারেই ঢেকে দেওয়া হয়; ঢাকা কপিটি বিশ্লেষণের জন্য "
    "বিদেশে থাকা একটি এআই সেবায় যায়। ফলাফল ৩০ দিন এনক্রিপ্ট করে রাখা হয়, তারপর মুছে যায়। "
    "যেকোনো সময় \"মুছুন\" লিখে পাঠালে আপনার রেকর্ড মুছে দেওয়া হবে। আপনার বয়স ১৮ বা তার বেশি "
    "হলে এবং এতে রাজি থাকলে \"রাজি\" লিখুন।"
)

CONSENT_TEXT_EN = (
    "To run the check we use the voice note, text and document photos you send. Passport, NID and "
    "phone numbers are masked on our own server; the masked copy is analysed by an AI service "
    "hosted abroad. Results are kept encrypted for 30 days and then erased. Send \"delete\" at any "
    "time to erase your record. If you are 18 or older and agree, reply \"agree\"."
)

YES_WORDS = {"রাজি", "হ্যাঁ", "agree", "yes", "raji", "ha"}
DELETE_WORDS = {"মুছুন", "মুছে দাও", "delete", "muchun", "erase"}


def consent_record(user_ref: str, purposes: list[str], channel: str) -> dict:
    """What to store as proof of consent. `user_ref` must be a pseudonym."""
    return {
        "user_ref": user_ref,
        "consent_version": CONSENT_VERSION,
        "purposes": sorted(purposes),
        "channel": channel,
        "given_at": int(time.time()),
    }
