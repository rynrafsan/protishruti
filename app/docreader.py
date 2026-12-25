"""Read documents (visa, contract, demand letter, payslip) into a Promise.

- Images/PDF pages -> vision LLM (Gemini or Claude; or swap in Qwen3-VL served locally).
- Before any AI: ID numbers are found with Tesseract on this server and covered. The masked TEXT is sent
  first; the masked photo only if the text lacks what this kind of paper should say. If the photo is too
  unclear to mask reliably, nothing is sent and the worker is asked for a clearer one.
- .json uploads    -> treated as already-extracted fields (used for synthetic test cases
                      and for the offline mock mode).
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache

from . import config, llm, prompts
from .redact import redact, redact_promise
from .schema import Promise, promise_from_model_output

DOC_TYPES = {"visa", "contract", "demand_letter", "payslip"}
UNKNOWN = "manual"  # unreadable or another kind of paper: never counts as a contract (R07)
UNCLEAR = "all fields (the photo was not clear enough to cover the ID numbers, so it was not sent to the AI; send a clearer photo)"
UNCLEAR_BN = ("ছবিটি পরিষ্কার নয়, তাই পাসপোর্ট বা আইডি নম্বর ঠিকমতো ঢাকা গেল না। আমরা ছবিটি এআই-তে পাঠাইনি, রাখিওনি। "
              "আলোতে, সোজা করে, পুরো পাতার ছবি আবার পাঠান।")
OCR_SIDE = 2000        # px; OCR needs more detail than the AI does
log = logging.getLogger("protishruti")
MAX_SIDE = 1600        # px; enough to read a form, small enough for free-tier upload limits
MAX_BYTES = 3_000_000  # Groq rejects base64 images above ~4 MB


def shrink_image(data: bytes, mime: str | None) -> tuple[bytes, str]:
    """Resize/re-encode large photos to JPEG. Returns the input unchanged if Pillow is missing."""
    try:
        from io import BytesIO
        from PIL import Image, ImageOps
    except ImportError:
        return data, mime or "image/jpeg"
    try:
        img = Image.open(BytesIO(data))
    except Exception:
        raise ValueError("not an image the reader can open (send a JPG or PNG photo)")
    if max(img.size) <= MAX_SIDE and len(data) <= MAX_BYTES and (mime or "") in ("image/jpeg", "image/png"):
        return data, mime
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue(), "image/jpeg"


@lru_cache(maxsize=1)
def ocr_ready() -> bool:
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def mask_photo(data: bytes):
    """RedactionResult, or None when this server cannot mask (no Tesseract) or the file is not a photo."""
    from io import BytesIO
    from PIL import Image, ImageOps
    from .photo_mask import mask
    if not ocr_ready():
        log.error("Tesseract is not installed, so photos cannot be masked and are not sent to the AI")
        return None
    try:
        img = Image.open(BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise ValueError("not an image the reader can open (send a JPG or PNG photo)")
    img.thumbnail((OCR_SIDE, OCR_SIDE))
    return mask(img)


def missing_fields(p: Promise) -> list[str]:
    """What this kind of paper should say but the text did not give."""
    need = {"visa": {"job": p.job_title or p.visa_category, "expiry": p.visa_expiry},
            "payslip": {"salary": p.monthly_salary.amount},
            }.get(p.source, {"job": p.job_title, "employer": p.employer_name, "salary": p.monthly_salary.amount})
    return [k for k, v in need.items() if not v]


def _read_masked(data: bytes, hint: str | None) -> Promise:
    from io import BytesIO
    from .privacy_kit.pii import scrub

    def to_promise(out: dict) -> Promise:
        kind = out.pop("doc_type", None)
        return promise_from_model_output(out, hint if hint in DOC_TYPES else (kind if kind in DOC_TYPES else UNKNOWN))

    res = mask_photo(data)
    if res is None or not res.safe:
        return Promise(source=hint if hint in DOC_TYPES else UNKNOWN, unreadable_fields=[UNCLEAR])
    p = to_promise(llm.call(prompts.READ_DOCUMENT_TEXT_V1, "OCR text of the document:\n<<<\n" + redact(scrub(res.text))[:6000] + "\n>>>"))
    if not missing_fields(p):
        return p
    buf = BytesIO()
    img = res.image
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    img.save(buf, format="JPEG", quality=85)
    seen = to_promise(llm.call(prompts.READ_DOCUMENT_V1, "Read this document. Black boxes cover ID numbers.",
                               image=buf.getvalue(), mime="image/jpeg"))
    return seen


def read_document(data: bytes, filename: str, mime: str | None, hint: str | None = None) -> Promise:
    """Document -> Promise, with ID numbers masked in every text field."""
    return redact_promise(_read(data, filename, mime, hint))


def _read(data: bytes, filename: str, mime: str | None, hint: str | None) -> Promise:
    name = (filename or "").lower()
    if name.endswith(".json"):
        fields = json.loads(data.decode("utf-8"))
        doc_type = fields.pop("doc_type", None)
        src = fields.get("source") or hint or doc_type
        fields["source"] = src if src in DOC_TYPES else UNKNOWN
        return Promise.model_validate(fields)

    if config.LLM_PROVIDER == "mock":
        return Promise(source=hint if hint in DOC_TYPES else UNKNOWN,
                       unreadable_fields=["all fields (mock mode cannot read images; set LLM_PROVIDER)"])

    if config.IMAGE_MASKING:
        return _read_masked(data, hint)

    # Data safety rule: until ALLOW_REAL_DATA=true (after legal review + local masking),
    # only synthetic SPECIMEN documents may be sent to external APIs. The UI says so.
    data, mime = shrink_image(data, mime)
    out = llm.call(prompts.READ_DOCUMENT_V1, "Read this document.", image=data, mime=mime)
    doc_type = out.pop("doc_type", None)
    src = hint if hint in DOC_TYPES else (doc_type if doc_type in DOC_TYPES else UNKNOWN)
    return promise_from_model_output(out, src)
