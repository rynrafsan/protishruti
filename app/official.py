"""Official law and fee sources: links, exact section text, and when each was last checked.

Text comes from data/official/laws (written by tools/law_ingest.py), never from an AI.
"""
from __future__ import annotations

import json
from functools import lru_cache

from . import config

OFFICIAL = config.ROOT / "data" / "official"
ACT = "act-1131"
ACT_BN = "বৈদেশিক কর্মসংস্থান ও অভিবাসী আইন, ২০১৩"
ACT_URL = "https://bdlaws.minlaw.gov.bd/act-1131.html"
BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
MONTHS = "জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর".split()


def date_bn(iso: str | None) -> str:
    """2026-12-25 -> ২৫ ডিসেম্বর ২০২৬"""
    if not iso:
        return ""
    y, m, d = iso[:10].split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}".translate(BN)


@lru_cache(maxsize=1)
def sections() -> dict[str, dict]:
    """Every section of the 2013 Act that passed the extraction checks, by number ("31", "35A")."""
    out = {}
    for p in (OFFICIAL / "laws" / ACT).glob("*.json"):
        s = json.loads(p.read_text(encoding="utf-8"))
        if s["status"] == "exact_text":
            out[s["section"]] = s
    return out


def section(no: str) -> dict | None:
    return sections().get(no)


def law_links() -> dict[str, dict]:
    """Bangla section number -> official link, title and the date it was last read, for the law cards."""
    return {s["section_bn"]: {"url": s["url"], "title": s["title"], "checked": s["fetched_at"][:10],
                              "checked_bn": date_bn(s["fetched_at"])} for s in sections().values()}


def check_links() -> list[dict]:
    """Foreign governments' own pages, opened once by us. Only links: we never ask for or send a visa number."""
    d = json.loads((OFFICIAL / "check_links.json").read_text(encoding="utf-8"))
    return [{**x, "opened_bn": date_bn(d["opened_on"])} for x in d["links"]]
