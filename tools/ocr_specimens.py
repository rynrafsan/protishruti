"""How many identity numbers can still be read after masking? 24 invented SPECIMEN photos, worst cases included.

    python tools/ocr_specimens.py [--out folder] [--limit N]

Needs Tesseract (docker run --rm -v ...:/app protishruti:congress python tools/ocr_specimens.py).
"Readable" is judged two ways: a second OCR pass over the masked photo finds the number, or more than 15% of
the ink of the number is not covered (its place is followed through every tilt). A photo marked unsafe is never sent, so it counts as "not sent".
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont  # noqa: E402

SEED = 1000  # --fresh uses 9000: papers the masking was never adjusted on
BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
LATIN = ["DejaVuSans.ttf", "arial.ttf"]
BANGLA = ["/fonts/Nirmala.ttc", "/fonts/Nirmala.ttf", "/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf", "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
          "C:/Windows/Fonts/Nirmala.ttc", "C:/Windows/Fonts/Nirmala.ttf"]


def font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return None


def specimen(i: int):
    """(clean page, [(kind, number as digits, box)], is_bangla). All values are invented."""
    rng = random.Random(SEED + i)
    d = lambda n: "".join(rng.choice("0123456789") for _ in range(n))  # noqa: E731
    passport, nid, phone = rng.choice(["BX", "A"]) , d(10), "017" + d(8)
    passport += d(7 if passport == "BX" else 8)
    bangla = i % 4 == 3
    img = Image.new("RGB", (1240, 1000), "#fbfaf5")
    dr = ImageDraw.Draw(img)
    f = font(LATIN, 30) or ImageFont.load_default(30)
    b = font(BANGLA, 32) if bangla else None
    dr.text((60, 40), "SPECIMEN - NOT A REAL DOCUMENT", font=f, fill="#a33")
    boxes = []

    def row(y, label, value, kind=None, fnt=f):
        dr.text((60, y), label, font=fnt, fill="black")
        dr.text((520, y), value, font=fnt, fill="black")
        if kind:
            digits = value.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
            boxes.append((kind, re.sub(r"\W", "", digits), dr.textbbox((520, y), value, font=fnt)))

    row(120, "EMPLOYMENT VISA", "KINGDOM OF SAUDI ARABIA")
    row(190, "Profession", rng.choice(["Loader", "House driver", "Cleaner"]))
    row(260, "Employer", "Al Noor Specimen Est")
    row(330, "Visa expiry", "2027-08-30")
    row(400, "Passport No", passport, "PASSPORT")
    if b:
        row(470, "এনআইডি নম্বর", nid.translate(BN), "NID", b)
        row(540, "মোবাইল নম্বর", phone.translate(BN), "PHONE", b)
        row(610, "বেতন", "১৫০০ রিয়াল", None, b)
    else:
        row(470, "National ID No", nid, "NID")
        row(540, "Mobile", phone, "PHONE")
        row(610, "Monthly salary", "1500 SAR")
    mono = font(["DejaVuSansMono.ttf", "consola.ttf"], 34) or f
    mrz = ("P<BGDSPECIMEN<<WORKER<ONE" + "<" * 44)[:44], (passport.ljust(9, "<") + "0BGD9001014M3001012" + "<" * 44)[:44]
    for k, line in enumerate(mrz):
        dr.text((60, 780 + 60 * k), line, font=mono, fill="black")
        if k:  # the second line carries the passport number and the birth date
            boxes.append(("MRZ", passport, dr.textbbox((60, 780 + 60 * k), line, font=mono)))
    return img, boxes, bool(b)


EFFECTS = ["clean", "tilt 2°", "tilt 5°", "tilt 8°", "dim", "glare", "blur", "small", "dim + tilt", "low contrast", "noise", "glare + tilt"]


def spoil(img: Image.Image, how: str, seed: int) -> tuple[Image.Image, float, float]:
    """The photo as a phone might take it, the scale factor and the tilt."""
    scale = 1.0
    if "dim" in how:
        img = ImageEnhance.Brightness(img).enhance(0.45)
    if "contrast" in how:
        img = ImageEnhance.Contrast(img).enhance(0.35)
    if "blur" in how:
        img = img.filter(ImageFilter.GaussianBlur(1.8))
    if "noise" in how:
        import numpy as np
        a = np.asarray(img).astype("int16") + np.random.default_rng(seed).normal(0, 28, (img.height, img.width, 1)).astype("int16")
        img = Image.fromarray(a.clip(0, 255).astype("uint8"))
    if "glare" in how:
        glow = Image.new("L", img.size, 0)
        ImageDraw.Draw(glow).ellipse((450, 330, 950, 620), fill=215)
        img = Image.composite(Image.new("RGB", img.size, "white"), img, glow.filter(ImageFilter.GaussianBlur(60)))
    m = re.search(r"tilt (\d)", how)
    angle = int(m.group(1)) if m else 4 if "tilt" in how else 0
    if angle:
        img = img.rotate(angle, expand=False, fillcolor="#777", resample=Image.BICUBIC)
    if "small" in how:
        scale = 0.5
        img = img.resize((img.width // 2, img.height // 2))
    return img, scale, angle


def still_readable(masked: Image.Image, number: str) -> bool:
    import pytesseract
    from app.privacy_kit.image_redact import _DIGITS, _langs
    text = "".join(pytesseract.image_to_string(masked, lang=lang).translate(_DIGITS) for lang in ("eng", _langs()))
    return number in re.sub(r"\W", "", text).upper()


def visible_share(page: Image.Image, masked: Image.Image, box, tilt: float, scale: float) -> float:
    """Share of the number's ink that is not covered, following the photo's tilt and the straightening."""
    import math
    import numpy as np
    from app.photo_mask import COVER
    ink = np.argwhere(np.asarray(page.convert("L").crop(tuple(int(v) for v in box))) < 110)
    ys, xs = ink[:, 0] + int(box[1]), ink[:, 1] + int(box[0])
    cx, cy, a = page.width / 2, page.height / 2, math.radians(tilt)
    X = (cx + (xs - cx) * math.cos(a) + (ys - cy) * math.sin(a)) * scale
    Y = (cy - (xs - cx) * math.sin(a) + (ys - cy) * math.cos(a)) * scale
    X, Y = X.astype(int), Y.astype(int)
    ok = (X >= 0) & (Y >= 0) & (X < masked.width) & (Y < masked.height)
    m = np.asarray(masked)[Y[ok], X[ok]]
    return float((m != np.array(COVER)).any(axis=1).sum() / max(1, len(xs)))


def one(job) -> dict:
    global SEED
    i, out, SEED = job
    from app.photo_mask import mask
    how = EFFECTS[i % len(EFFECTS)]
    page, boxes, bangla = specimen(i)
    photo, scale, tilt = spoil(page, how, i)
    t = time.time()
    res = mask(photo)
    took = time.time() - t
    left_image = [k for k, n, box in boxes
                  if still_readable(res.image, n) or visible_share(page, res.image, box, tilt + res.turned, scale) > 0.15]
    flat = re.sub(r"\W", "", res.text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))).upper()
    kept = [w for w in ("loader", "driver", "cleaner", "1500", "১৫০০", "2027") if w in res.text.lower()]
    row = {"n": i + 1, "photo": how, "bangla_digits": bangla, "sent": res.safe, "numbers": len(boxes), "left_in_image": left_image,
           "left_in_text": [k for k, n, _ in boxes if n in flat], "useful_words_read": kept, "seconds": round(took, 1)}
    print(f"{i + 1:2} {how:13} {'bangla' if bangla else 'latin ':6} sent={res.safe!s:5} left image={left_image} "
          f"text={row['left_in_text']} read={kept} {took:.1f}s", flush=True)
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        res.image.save(Path(out) / f"{i + 1:02}-{how.replace(' ', '-').replace('°', '')}.png")
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--limit", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args()
    from concurrent.futures import ProcessPoolExecutor
    from app.privacy_kit.image_redact import _langs
    t0 = time.time()
    with ProcessPoolExecutor(a.jobs) as pool:
        rows = list(pool.map(one, [(i, a.out, 9000 if a.fresh else 1000) for i in range(a.limit)]))
    sent = [r for r in rows if r["sent"]]
    out = {"languages": _langs(), "photos": len(rows), "sent": len(sent), "numbers_on_sent_photos": sum(r["numbers"] for r in sent),
           "still_readable_in_sent_images": sum(len(r["left_in_image"]) for r in sent),
           "still_readable_in_sent_text": sum(len(r["left_in_text"]) for r in sent), "seconds": round(time.time() - t0), "rows": rows}
    (Path(__file__).resolve().parent.parent / "data" / ("eval_masking_fresh.json" if a.fresh else "eval_masking.json")).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v for k, v in out.items() if k != "rows"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
