"""Masking for photos taken by hand: straighten, then show only what was read and is harmless.

The kit covers the numbers that OCR recognises. On a tilted or shiny photo OCR misses some, and those would stay
visible. So the copy that may leave this server is built the other way round: everything is covered, and only
words that were read clearly and do not look like an identity number are shown.
"""
from __future__ import annotations

import re

from PIL import Image, ImageDraw

from .privacy_kit.image_redact import _DIGITS, RedactionResult, redact_image

COVER = (70, 78, 74)
MIN_CONF = 55.0
DATE = re.compile(r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}$|^\d{1,2}[-/.]\d{1,2}[-/.]\d{4}$")


def skew(img: Image.Image) -> float:
    """Degrees to turn the photo so that the text lines are level (-10 to 10)."""
    import numpy as np
    g = img.convert("L")
    g.thumbnail((700, 700))
    a = np.asarray(g, dtype="float32")
    small = Image.fromarray(a.astype("uint8")).resize((max(1, g.width // 24), max(1, g.height // 24)), Image.BOX)
    light = np.asarray(small.resize(g.size, Image.BILINEAR), dtype="float32")  # local paper brightness: copes with shade
    ink = Image.fromarray(((a < light * 0.82) * 255).astype("uint8"))

    def score(deg: float) -> float:
        rows = np.asarray(ink.rotate(deg, fillcolor=0), dtype="float32")[:, g.width // 8: -g.width // 8].sum(axis=1)
        return float(((rows[1:] - rows[:-1]) ** 2).sum())

    best = max(range(-10, 11), key=score)
    fine = max((best + k / 4 for k in range(-3, 4)), key=score)
    return fine if abs(fine) >= 0.5 and score(fine) > 1.15 * score(0) else 0.0


def looks_like_id(token: str) -> bool:
    """Misread identity numbers too: many digits, or digits mixed with letters."""
    t = token.translate(_DIGITS)
    digits = sum(c.isdigit() for c in t)
    if DATE.match(t.strip(".,;:")):
        return False
    if digits >= 3 and t.lstrip("+(").startswith("0"):  # the start of a phone number; salaries never start with 0
        return True
    return digits >= 7 or (digits >= 5 and any(c.isalpha() for c in t))


LABEL = re.compile(r"passport|পাসপোর্ট|\bnid\b|national id|এনআইডি|পরিচয়|mobile|phone|মোবাইল|ফোন|iqama|আকামা|\bid\b|"
                   r"\bno\b|number|নম্বর|নাম্বার|رقم|جواز|هوية", re.I)
LICENCE = re.compile(r"\bRL\b|licen[cs]e|লাইসেন্স", re.I)  # the agency's licence is public and rule R06 needs it


def hidden(tokens: list[str]) -> list[bool]:
    """Which words of one line to cover. Looks at the line, because OCR can split one number into several words."""
    norm = [t.translate(_DIGITS) for t in tokens]
    has_digit = [any(c.isdigit() for c in t) for t in norm]
    out = [looks_like_id(t) for t in tokens]
    line = " ".join(norm)
    if LABEL.search(line) and not LICENCE.search(line):
        out = [h or (d and not DATE.match(t.strip(".,;:"))) for h, d, t in zip(out, has_digit, norm)]
    i = 0
    while i < len(tokens):  # neighbours that together make a long number, with a passport letter in front
        j = i
        while j < len(tokens) and has_digit[j] and not DATE.match(norm[j].strip(".,;:")):
            j += 1
        if j > i:
            start = i - 1 if i and re.fullmatch(r"(?!no)[a-z]{1,2}", norm[i - 1].lower()) else i
            joined = "".join(norm[start:j])
            if j - start > 1 and looks_like_id(joined):
                out[start:j] = [True] * (j - start)
        i = max(j, i + 1)
    return out


def mask(img: Image.Image) -> RedactionResult:
    turned = skew(img)
    if turned:
        img = img.rotate(turned, fillcolor=(120, 120, 120), resample=Image.BICUBIC)
    res = redact_image(img)
    out = Image.new("RGB", res.image.size, COVER)
    lines: dict = {}
    for w in res.kept:
        lines.setdefault(w["line"], []).append(w)
    shown = [w for ws in lines.values() for w, h in zip(ws, hidden([w["text"] for w in ws])) if not h]
    for w in shown:
        if w["conf"] >= MIN_CONF:
            box = tuple(int(v) for v in w["box"])
            out.paste(res.image.crop(box), box)
    draw = ImageDraw.Draw(out)
    for m in res.masked:  # last, so a number or the machine-readable zone always wins over a word next to it
        draw.rectangle(m["box"], fill=COVER)
    res.image = out
    res.text = "\n".join(" ".join("[ID_NUMBER]" if h else t for t, h in zip(ts, hidden(ts)))
                         for ts in (line.split(" ") for line in res.text.split("\n")))
    res.turned = turned
    return res
