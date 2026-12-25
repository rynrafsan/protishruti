"""Mask identity numbers on document photos ON YOUR OWN SERVER, before any AI call.

Closes the gap named in the docs: "Document photos currently reach the AI
provider unmasked". Tesseract runs locally, so the unmasked image never leaves
the machine.

    from PIL import Image
    from privacy_kit.image_redact import redact_image

    result = redact_image(Image.open(upload))
    if not result.safe:
        # OCR could not read the photo well enough to promise the numbers are
        # covered. Do NOT forward it. Ask for a clearer photo, or ask the user
        # for explicit consent to send this one image as it is.
        ...
    send_to_ai(result.image)        # masked copy
    # or, better: send only result.text and never send the image at all.

What is masked: the passport machine-readable zone (which also carries the
name and birth date), passport numbers, NID / Iqama / visa-style long digit
runs, Bangladeshi phone numbers, and dates on a "date of birth" line. Names
printed outside the machine-readable zone are NOT masked. What is kept: profession, employer, country, salary and
visa expiry, because rules R01-R04 and R09 need them.

Docker (Debian base):
    apt-get install -y tesseract-ocr tesseract-ocr-eng tesseract-ocr-ben tesseract-ocr-ara
    pip install pytesseract
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pytesseract
from PIL import Image, ImageDraw, ImageOps

WANTED_LANGS = ("eng", "ben", "ara")
_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

PASSPORT = re.compile(r"^(?:[A-Z]{2}[0-9]{7}|[A-Z][0-9]{8})$")   # BX0123456 (MRP), A01234567 (e-passport)
PHONE = re.compile(r"^(?:\+?880|0)1[3-9][0-9]{8}$")       # Bangladeshi mobile
LONG_ID = re.compile(r"^[0-9]{9,}$")                      # NID 10/13/17, Iqama, visa no.
DOB_LABEL = re.compile(r"birth|d\.?o\.?b|জন্ম|الميلاد", re.I)
HAS_DIGIT = re.compile(r"[0-9]")
CHEVRONS = "<>«»‹›"
MRZ_CONFIG = "--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"


@dataclass
class RedactionResult:
    image: Image.Image                 # masked copy, safe to forward when `safe`
    text: str                          # OCR text with placeholders, e.g. [PASSPORT]
    masked: list[dict] = field(default_factory=list)   # [{"kind":..., "box":(x0,y0,x1,y1)}]
    safe: bool = False
    reason: str = ""
    words: int = 0
    mean_conf: float = 0.0
    kept: list[dict] = field(default_factory=list)     # [{"text":..., "box":..., "conf":...}] words not masked


def _langs() -> str:
    try:
        have = set(pytesseract.get_languages(config=""))
    except Exception:
        have = {"eng"}
    use = [lang for lang in WANTED_LANGS if lang in have] or ["eng"]
    return "+".join(use)


def _norm(token: str) -> str:
    """ASCII digits, upper-case, punctuation stripped from both ends."""
    return token.translate(_DIGITS).upper().strip(".,;:()[]{}|'\"")


def _classify_line(tokens: list[str]) -> list[str | None]:
    """One label per token: a kind to mask, or None to keep."""
    norm = [_norm(t) for t in tokens]
    kinds: list[str | None] = [None] * len(tokens)
    joined = "".join(norm)

    # Machine-readable zone: P<BGDSURNAME<<GIVEN<<<<  /  A01234567<0BGD...
    # OCR often reads the filler "<" as ">", "«" or "‹", so count them all.
    if sum(joined.count(c) for c in CHEVRONS) >= 3 and len(joined) >= 20:
        return ["MRZ"] * len(tokens)

    for i, n in enumerate(norm):
        compact = re.sub(r"[\s\-]", "", n)
        if PASSPORT.match(compact):
            kinds[i] = "PASSPORT"
        elif PHONE.match(compact):
            kinds[i] = "PHONE"
        elif LONG_ID.match(compact):
            kinds[i] = "ID_NUMBER"

    # A number split by spaces: "0171 2345678", "1990 1234 5678 9".
    i = 0
    while i < len(norm):
        j = i
        while j < len(norm) and re.fullmatch(r"\+?[0-9][0-9\-]*", norm[j] or "x"):
            j += 1
        if j - i >= 2:
            digits = re.sub(r"\D", "", "".join(norm[i:j]))
            if len(digits) >= 9:
                kind = "PHONE" if PHONE.match(("+" if norm[i].startswith("+") else "") + digits) else "ID_NUMBER"
                for k in range(i, j):
                    kinds[k] = kinds[k] or kind
        i = max(j, i + 1)

    # Date of birth: mask the digits that follow the label on the same line.
    for i, t in enumerate(tokens):
        if DOB_LABEL.search(t):
            for k in range(i + 1, len(tokens)):
                if HAS_DIGIT.search(norm[k]) or re.fullmatch(r"[A-Z]{3,9}", norm[k]):
                    kinds[k] = kinds[k] or "DOB"
            break
    return kinds


def _mrz_line_boxes(img: Image.Image, pad: int) -> list[tuple[int, int, int, int]]:
    """Second pass that only looks for the machine-readable zone.

    The general pass can misread MRZ lines badly when Arabic or Bangla models
    are loaded. Here Tesseract is restricted to the MRZ alphabet, and any line
    that is long and full of "<" is masked across its whole width.
    """
    data = pytesseract.image_to_data(img, lang="eng", config=MRZ_CONFIG,
                                     output_type=pytesseract.Output.DICT)
    lines: dict[tuple, list[int]] = {}
    for i, word in enumerate(data["text"]):
        if word.strip():
            lines.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(i)
    boxes = []
    for idxs in lines.values():
        joined = "".join(data["text"][i] for i in idxs)
        if len(joined) >= 25 and joined.count("<") >= 4:
            x0 = min(data["left"][i] for i in idxs)
            y0 = min(data["top"][i] for i in idxs)
            x1 = max(data["left"][i] + data["width"][i] for i in idxs)
            y1 = max(data["top"][i] + data["height"][i] for i in idxs)
            boxes.append((max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad))
    return boxes


def redact_image(img: Image.Image, min_words: int = 5, min_conf: float = 45.0,
                 pad: int = 4) -> RedactionResult:
    img = ImageOps.exif_transpose(img).convert("RGB")
    data = pytesseract.image_to_data(img, lang=_langs(), output_type=pytesseract.Output.DICT)

    lines: dict[tuple, list[int]] = {}
    confs: list[float] = []
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        conf = float(data["conf"][i])
        if conf < 0:
            continue
        confs.append(conf)
        lines.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(i)

    out = img.copy()
    draw = ImageDraw.Draw(out)
    masked: list[dict] = []
    text_lines: list[str] = []
    kept: list[dict] = []
    for key in sorted(lines):
        idxs = lines[key]
        tokens = [data["text"][i] for i in idxs]
        kinds = _classify_line(tokens)
        shown = []
        for i, token, kind in zip(idxs, tokens, kinds):
            if kind:
                x, y, w, h = (data[k][i] for k in ("left", "top", "width", "height"))
                box = (max(0, x - pad), max(0, y - pad), x + w + pad, y + h + pad)
                draw.rectangle(box, fill=(0, 0, 0))
                masked.append({"kind": kind, "box": box})
                if not shown or shown[-1] != f"[{kind}]":
                    shown.append(f"[{kind}]")
            else:
                shown.append(token)
                x, y, w, h = (data[k][i] for k in ("left", "top", "width", "height"))
                kept.append({"line": key, "text": token, "box": (x, y, x + w, y + h), "conf": float(data["conf"][i])})
        text_lines.append(" ".join(shown))

    for box in _mrz_line_boxes(img, pad):
        draw.rectangle(box, fill=(0, 0, 0))
        masked.append({"kind": "MRZ", "box": box})

    words = len(confs)
    mean_conf = sum(confs) / words if words else 0.0
    if words < min_words:
        safe, reason = False, "too little text was read; cannot confirm the numbers are covered"
    elif mean_conf < min_conf:
        safe, reason = False, "the photo is too unclear to mask reliably"
    else:
        safe, reason = True, ""
    return RedactionResult(out, "\n".join(text_lines), masked, safe, reason, words, mean_conf, kept)

