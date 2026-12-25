"""Does every number, duration and section in a draft stand in the official text?

Pure code, no AI. Used before a plain-Bangla passage can be approved, and to compare two versions
of an official page. A pair is (value, unit, bound): "অনধিক ৫ (পাঁচ) বৎসর" -> (5, "বছর", "max").
"""
from __future__ import annotations

import re
import unicodedata

DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
WORDS = {"এক": 1, "দুই": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "ছয়": 6, "সাত": 7, "আট": 8, "নয়": 9, "দশ": 10,
         "পনেরো": 15, "বিশ": 20, "ত্রিশ": 30, "পঞ্চাশ": 50, "ষাট": 60, "একশ": 100}
SCALE = {"হাজার": 1_000, "লাখ": 100_000, "লক্ষ": 100_000, "কোটি": 10_000_000}
UNITS = {"বছর": "বছর", "বৎসর": "বছর", "মাস": "মাস", "কার্যদিবস": "কার্যদিবস", "কার্য দিবস": "কার্যদিবস", "কর্মদিবস": "কার্যদিবস",
         "দিন": "দিন", "ঘণ্টা": "ঘণ্টা", "টাকা": "টাকা", "রিয়াল": "রিয়াল", "%": "%", "শতাংশ": "%"}
MIN_WORDS, MAX_WORDS = ("অন্যূন", "কমপক্ষে", "অন্তত", "সর্বনিম্ন"), ("অনধিক", "সর্বোচ্চ")
AFTER_MAX = re.compile(r"[^।,;]{0,14}?(পর্যন্ত|মধ্যে|বেশি নয়)")


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").replace("\u200c", "").replace("\u200d", "").translate(DIGITS)


_WORD = "|".join(sorted(map(nfc, WORDS), key=len, reverse=True))
_SCALE = "|".join(map(nfc, SCALE))
_UNIT = "|".join(sorted((re.escape(nfc(u)) for u in UNITS), key=len, reverse=True))
_NUM = re.compile(rf"(?<![\u0980-\u09FF\d,.])(?:(\d[\d,]*(?:\.\d+)?)(?:\s*\([^)\d]*\))?|({_WORD})(?=\s))\s*(?:({_SCALE})(?:\s*(\d+)\s*(হাজার))?)?\s*({_UNIT})?")
_WORDS = {nfc(k): v for k, v in WORDS.items()}
_SCALES = {nfc(k): v for k, v in SCALE.items()}
_UNITS = {nfc(k): v for k, v in UNITS.items()}
_SECTION = re.compile(r"(?:ধারা|ধারার)\s*((?:\d+ক?(?:\s*\([^)]{1,3}\))*(?:\s*(?:,|ও|বা|এবং|আর)\s*)?)+)")


def sections_in(text: str) -> set[str]:
    """Section numbers named in a text: "ধারা ১৪ক ও ৩৫" -> {"14ক", "35"}."""
    out: set[str] = set()
    for m in _SECTION.finditer(nfc(text)):
        out |= set(re.findall(r"\d+ক?(?![\u0980-\u09FF])", re.sub(r"\([^)]*\)", " ", m.group(1))))
    return out


def pairs(text: str) -> list[tuple[float, str, str]]:
    """Every (value, unit, bound) in a text. Section numbers and bare number words are left out."""
    t = _SECTION.sub(" ধারা ", nfc(text))
    out = []
    for m in _NUM.finditer(t):
        digits, word, scale, tail, _, unit = m.groups()
        if word and not scale and not unit:
            continue  # "এক এজেন্সি" is not a figure
        value = float(digits.rstrip(",").replace(",", "")) if digits else float(_WORDS[word])
        if scale:
            value = value * _SCALES[scale] + (float(tail) * 1000 if tail else 0)
        before = t[max(0, m.start() - 14):m.start()]
        before = re.split(r"[।,;]|এবং| ও | আর |থেকে", before)[-1]
        bound = ("min" if any(nfc(w) in before for w in MIN_WORDS) else
                 "max" if any(nfc(w) in before for w in MAX_WORDS) or AFTER_MAX.match(t, m.end()) else "")
        if t[m.end():m.end() + 7].strip().startswith("থেকে"):
            bound = "min"  # "৫০ হাজার থেকে ২ লাখ টাকা": the lower end of a range
            unit = unit or next((u for u in re.findall(_UNIT, t[m.end():m.end() + 30])), None)
        elif re.search(r"থেকে\s*$", t[max(0, m.start() - 8):m.start()]):
            bound = "max"
        out.append((value, _UNITS.get(unit or "", ""), bound))
    return out


def problems(draft: str, official: str, sections: set[str] | None = None) -> list[str]:
    """Reasons to reject a draft. Empty means every figure in it stands in the official text."""
    have = pairs(official)
    out = []
    for value, unit, bound in pairs(draft):
        same = [p for p in have if p[0] == value and (not unit or p[1] == unit)]
        shown = f"{value:g} {unit}".strip()
        if not same:
            out.append(f"{shown}: not in the official text")
        elif all(p[2] for p in same) and bound not in {p[2] for p in same}:
            want = "/".join(sorted({"at least" if p[2] == "min" else "at most" for p in same}))
            out.append(f"{shown}: the official text says {want}")
    allowed = {nfc(s) for s in (sections or set())} | sections_in(official)
    for s in sorted(sections_in(draft) - allowed):
        out.append(f"section {s}: not in the official text")
    return out
