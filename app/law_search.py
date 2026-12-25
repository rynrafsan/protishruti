"""Search over the exact text of the 2013 Act, one entry per section, copied from bdlaws.

Kept apart from the passage index (rag.py) on purpose: the older passages and their scores do not
move when the law is added. The text shown is always the official text word for word; no AI writes it.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache

import numpy as np

from . import config, official
from .rag import BANGLISH, Chunk, Index, banglish_terms, char_ngrams, normalize, outside, rewrite_terms, words

NOTE = "এটি আইনের হুবহু লেখা। সহজ করে বুঝতে ১৬১৩৫ নম্বরে ফোন করুন।"
# Laws we do not hold: a section number after these words is not a section of the 2013 Act.
OTHER_LAWS = ("শ্রম আইন", "দণ্ডবিধি",  "মানব পাচার", "মানবপাচার", "labour act", "penal code", "সংবিধান", "constitution", "ভোক্তা", "নারী ও শিশু")
LEGAL_WORDS = ("আইন", "ধারা", "শাস্তি", "অপরাধ", "মামলা", "জামিন", "অধিকার", "জেল", "জরিমানা", "অভিযোগ", "বিচার", "আদালত", "লাইসেন্স",
               "দায়ী", "বৈধ", "অবৈধ", "পাসপোর্ট", "চুক্তি", "সাব-এজেন্ট", "বিজ্ঞাপন", "নিবন্ধন", "ফেরত", "উদ্ধার", "আপস", "ছাড়পত্র", "দায়িত্ব",
               "law", "legal", "crime", "section", "bail", "court", "punish", "right", "complain", "fine", "illegal", "licence", "license")
SECTION_RE = re.compile(r"(?:ধারা|section|dhara)\s*(\d{1,3})\s*(ক(?![\u0980-\u09FF])|[ak]\b)?")


@lru_cache(maxsize=1)
def _index() -> tuple[Index, list[str]]:
    hints = json.loads((official.OFFICIAL / "section_words.json").read_text(encoding="utf-8"))["words"]
    nos = sorted((n for n in official.sections() if n not in ("1", "2")), key=lambda n: (int(n.rstrip("A")), n))
    chunks = []
    for n in nos:
        s = official.sections()[n]
        # the title and the everyday words count more than one word deep in a long section
        chunks.append(Chunk(n, official.ACT_BN, f"ধারা {s['section_bn']}: {s['title']}", s["text"], s["url"],
                            context=f"{s['title']} {hints.get(n, '')}", keywords=hints.get(n, "")))
    return Index.build(chunks), nos


def card(no: str) -> dict:
    s = official.sections()[no]
    text = re.sub(r"(?<!\d)\d\[|\]", "", s["text"])  # bdlaws footnote marks: 1[...]
    return {"section": s["section"], "section_bn": s["section_bn"], "title": s["title"], "text": text.strip(),
            "url": s["url"], "act": official.ACT_BN, "checked": s["fetched_at"][:10], "checked_bn": official.date_bn(s["fetched_at"])}


def named_section(question: str) -> str | None:
    """The section a question names ("ধারা ৩৫ক কী", "section 41"), if it is one of the 2013 Act."""
    q = normalize(question)
    if any(normalize(w) in q for w in OTHER_LAWS):
        return None
    m = SECTION_RE.search(q)
    no = m and m.group(1) + ("A" if m.group(2) else "")
    return no if no in official.sections() else None


def search(question: str, k: int = 3) -> list[dict]:
    """Best sections first, each with bm25, cosine and the share of the question's own words found."""
    idx, nos = _index()
    own = set(words(question + " " + " ".join(banglish_terms(question))))
    own = {w for w in own if not (re.match(r"[a-z0-9]+$", w) and (w in BANGLISH or w not in idx.df))}
    weights = {t: 0.4 for t in words(" ".join(rewrite_terms(question)))}
    weights.update({t: 1.0 for t in own})
    bm, cos = idx.bm25(weights), idx.dense(question + " " + " ".join(banglish_terms(question)))
    fused = np.zeros(len(nos))
    for scores in (bm, cos):
        for rank, i in enumerate(np.argsort(-scores, kind="stable")):
            fused[i] += 1.0 / (20 + rank + 1)
    fused += 1e-3 * bm
    out = []
    for i in np.argsort(-fused, kind="stable")[:k]:
        cov = len(own & set(idx.bm25_docs[i])) / len(own) if own else 0.0
        out.append({"section": nos[i], "bm25": round(float(bm[i]), 2), "cosine": round(float(cos[i]), 3), "coverage": round(cov, 2)})
    return out


def is_legal(question: str) -> bool:
    q = normalize(question + " " + " ".join(banglish_terms(question)))
    return any(normalize(w) in q for w in LEGAL_WORDS)


def find(question: str) -> list[str]:
    """Sections close enough to a legal question to show, at most two. Empty when unsure."""
    if not config.FEATURE_LAW_SEARCH or outside(question) or any(normalize(w) in normalize(question) for w in OTHER_LAWS):
        return []
    named = named_section(question)
    if not named and not is_legal(question):
        return []
    hits = [h for h in search(question) if h["bm25"] >= 5 and (h["coverage"] >= 0.5 or h["cosine"] >= 0.18)]
    close = [h["section"] for h in hits[:2] if h["bm25"] >= 0.7 * hits[0]["bm25"]]
    return list(dict.fromkeys([named, *close] if named else close))[:2]


def answer_text(no: str) -> str:
    c = card(no)
    return f"{c['act']}, ধারা {c['section_bn']} ({c['title']}) [1]:\n{c['text']}\n{NOTE}"
