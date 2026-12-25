import base64, hashlib, hmac, json, logging, os, pathlib

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.privacy_kit.http_guard import GuardMiddleware, RateLimiter, Rule, client_ip
from app.privacy_kit.pii import ScrubFilter, pseudonym, scrub
from app.privacy_kit.vault import RecordVault
from app.privacy_kit.webhook_sig import require_meta_signature, verify_meta_signature

SECRET = "test-app-secret"


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


# ---------------- webhook signature ----------------
def test_signature_accepts_only_exact_body():
    body = b'{"entry":[{"id":"1"}]}'
    assert verify_meta_signature(SECRET, body, sign(body))
    assert not verify_meta_signature(SECRET, body + b" ", sign(body))
    assert not verify_meta_signature(SECRET, body, sign(body, "other-secret"))
    assert not verify_meta_signature(SECRET, body, None)
    assert not verify_meta_signature(SECRET, body, sign(body).replace("sha256=", "sha1="))
    assert not verify_meta_signature("", body, sign(body, ""))


def make_app():
    app = FastAPI()

    @app.post("/whatsapp/webhook", dependencies=[Depends(require_meta_signature)])
    async def hook(request: Request):
        return {"got": (await request.json())["n"]}

    @app.get("/api/ask")
    async def ask():
        return {"ok": True}

    @app.get("/page")
    async def page():
        return {"ok": True}

    app.add_middleware(GuardMiddleware, rules=[Rule("/api/ask", 3, 60), Rule("/", 100, 60)],
                       max_body_bytes=1000, trusted_hops=1)
    return app


def test_webhook_route_rejects_forged_posts(monkeypatch):
    monkeypatch.setenv("META_APP_SECRET", SECRET)
    c = TestClient(make_app())
    body = json.dumps({"n": 7}).encode()
    ok = c.post("/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sign(body)})
    assert ok.status_code == 200 and ok.json() == {"got": 7}
    assert c.post("/whatsapp/webhook", content=body).status_code == 401
    forged = c.post("/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sign(b"x")})
    assert forged.status_code == 401


def test_webhook_fails_closed_without_secret(monkeypatch):
    monkeypatch.delenv("META_APP_SECRET", raising=False)
    body = b'{"n":1}'
    r = TestClient(make_app()).post("/whatsapp/webhook", content=body,
                                    headers={"X-Hub-Signature-256": sign(body)})
    assert r.status_code == 503


# ---------------- rate limit + headers ----------------
def test_sliding_window():
    rl = RateLimiter()
    assert all(rl.allow("k", 3, 10, now=t)[0] for t in (0, 1, 2))
    ok, retry = rl.allow("k", 3, 10, now=3)
    assert not ok and 6.9 < retry <= 7
    assert rl.allow("k", 3, 10, now=10.1)[0]      # first hit has left the window
    assert rl.allow("other", 3, 10, now=3)[0]     # keys are independent


def test_client_ip_ignores_spoofed_left_entries():
    class R:  # minimal stand-in
        def __init__(self, xff): self.headers = {"x-forwarded-for": xff}; self.client = None
    assert client_ip(R("1.1.1.1, 9.9.9.9"), trusted_hops=1) == "9.9.9.9"
    assert client_ip(R("6.6.6.6, 1.1.1.1, 9.9.9.9"), trusted_hops=2) == "1.1.1.1"


def test_middleware_limits_and_headers():
    c = TestClient(make_app())
    h = {"X-Forwarded-For": "203.0.113.5"}
    codes = [c.get("/api/ask", headers=h).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    blocked = c.get("/api/ask", headers=h)
    assert "Retry-After" in blocked.headers
    # another caller is not affected, and spoofing the left entry does not help the first one
    assert c.get("/api/ask", headers={"X-Forwarded-For": "198.51.100.7"}).status_code == 200
    assert c.get("/api/ask", headers={"X-Forwarded-For": "8.8.8.8, 203.0.113.5"}).status_code == 429
    r = c.get("/api/ask", headers={"X-Forwarded-For": "198.51.100.8"})
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy-Report-Only" in r.headers
    assert "Cache-Control" not in c.get("/page").headers


def test_oversized_upload_refused(monkeypatch):
    monkeypatch.setenv("META_APP_SECRET", SECRET)
    r = TestClient(make_app()).post("/whatsapp/webhook", content=b"x" * 2000)
    assert r.status_code == 413


# ---------------- vault ----------------
KEY = bytes(range(32))


def test_vault_roundtrip_encryption_and_chain(tmp_path):
    v = RecordVault(tmp_path, KEY, ttl_days=30)
    payload = {"result": "অমিল", "passport_hint": "BX0123456"}
    t1 = v.add(payload)
    t2 = v.add({"result": "ok"})
    assert v.get(t1) == payload and v.get(t2) == {"result": "ok"}
    assert v.get("not-a-token") is None
    raw = (tmp_path / "chain.json").read_text() + (tmp_path / "keys.json").read_text()
    assert "BX0123456" not in raw and "অমিল" not in raw      # nothing readable on disk
    assert t1 not in raw and t2 not in raw                     # access tokens are not stored
    assert v.verify_chain()
    assert RecordVault(tmp_path, bytes(32), 30).get(t1) is None  # wrong master key


def test_vault_detects_tampering(tmp_path):
    v = RecordVault(tmp_path, KEY)
    v.add({"a": 1}); v.add({"b": 2}); v.add({"c": 3})
    chain = json.loads((tmp_path / "chain.json").read_text())
    chain[1]["created"] += 1
    (tmp_path / "chain.json").write_text(json.dumps(chain))
    assert not v.verify_chain()


def test_vault_erase_keeps_chain_valid(tmp_path):
    v = RecordVault(tmp_path, KEY)
    t1 = v.add({"a": 1}); t2 = v.add({"b": 2}); t3 = v.add({"c": 3})
    assert v.erase(t2) is True
    assert v.get(t2) is None                 # unreadable for ever
    assert v.get(t1) == {"a": 1} and v.get(t3) == {"c": 3}
    assert v.verify_chain()                  # evidence chain still intact
    assert v.erase(t2) is False              # already gone


def test_vault_retention(tmp_path):
    v = RecordVault(tmp_path, KEY, ttl_days=30)
    old = v.add({"old": True}, now=1_000_000)
    new = v.add({"new": True}, now=1_000_000 + 29 * 86400)
    later = 1_000_000 + 31 * 86400
    assert v.get(old, now=later) is None          # expired records are refused at once
    assert v.purge_expired(now=later) == 1        # and their keys are destroyed
    assert v.get(new, now=later) == {"new": True}
    assert v.verify_chain()


# ---------------- pii helpers ----------------
def test_scrub_and_log_filter(caplog):
    s = scrub("পাসপোর্ট BX0123456, এনআইডি ১৯৯০১২৩৪৫৬৭৮৯, ফোন +8801712345678, বেতন 35000 টাকা, mail a.b@x.com")
    assert "BX0123456" not in s and "1990123456789" not in s and "8801712345678" not in s
    assert "[PASSPORT]" in s and "[ID_NUMBER]" in s and "[PHONE]" in s and "[EMAIL]" in s
    assert "35000" in s                                     # salary must survive
    log = logging.getLogger("t"); log.addFilter(ScrubFilter())
    with caplog.at_level(logging.INFO, logger="t"):
        log.info("user %s sent passport %s", "01712345678", "A01234567")
    assert "01712345678" not in caplog.text and "A01234567" not in caplog.text


def test_pseudonym():
    a = pseudonym("8801712345678", "k1")
    assert a == pseudonym(" 8801712345678 ", "k1") and a != pseudonym("8801712345678", "k2")
    assert "1712345678" not in a and len(a) == 32
    with pytest.raises(ValueError):
        pseudonym("x", "")


# ---------------- image redaction ----------------
pytesseract = pytest.importorskip("pytesseract")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
needs_ocr = pytest.mark.skipif(not pathlib.Path(FONT).exists(), reason="test font missing")


def specimen() -> Image.Image:
    img = Image.new("RGB", (1500, 1050), "white")
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT, 40); m = ImageFont.truetype(MONO, 36)
    lines = [
        "SPECIMEN WORK VISA",
        "Passport No: BX0123456",
        "Name: SPECIMEN WORKER",
        "Date of Birth: 01 JAN 1990",
        "Profession: House driver",
        "Employer: Al Noor Est.",
        "Country: Saudi Arabia",
        "Salary: 1200 SAR",
        "Visa expiry: 31/12/2027",
        "National ID 1990123456789",
        "Phone +8801712345678 or 0171 2345678",
        "Old passport A07654321",
    ]
    for i, t in enumerate(lines):
        d.text((60, 30 + i * 66), t, fill="black", font=f)
    d.text((60, 860), "P<BGDSPECIMEN<<WORKER<<<<<<<<<<<<<<<<<<<<<<<<<<<", fill="black", font=m)
    d.text((60, 920), "BX01234560BGD9001014M2712311<<<<<<<<<<<<<<04", fill="black", font=m)
    return img


@needs_ocr
def test_identity_numbers_are_masked_and_job_facts_kept():
    from app.privacy_kit.image_redact import redact_image
    res = redact_image(specimen())
    kinds = {m["kind"] for m in res.masked}
    assert {"PASSPORT", "ID_NUMBER", "PHONE", "DOB", "MRZ"} <= kinds, kinds
    assert res.safe, res.reason
    for secret in ("BX0123456", "1990123456789", "8801712345678", "2345678"):
        assert secret not in res.text
    # the masked picture itself must no longer reveal the numbers to a second OCR pass
    again = pytesseract.image_to_string(res.image)
    for secret in ("BX0123456", "1990123456789", "8801712345678", "2345678", "BGD9001014", "A07654321"):
        assert secret not in again.replace(" ", ""), secret
    # both machine-readable lines (name, birth date, passport number) must be gone
    mrz_view = pytesseract.image_to_string(
        res.image, lang="eng",
        config="--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<")
    assert "BGDSPECIMEN" not in mrz_view and "<<<<" not in mrz_view, mrz_view
    assert sum(m["kind"] == "MRZ" for m in res.masked) >= 2
    for kept in ("driver", "Noor", "Saudi", "1200", "31/12/2027"):
        assert kept in again, kept
        assert kept in res.text, kept


@needs_ocr
def test_unreadable_photo_is_not_safe_to_forward():
    from app.privacy_kit.image_redact import redact_image
    res = redact_image(Image.new("RGB", (800, 600), (120, 120, 120)))
    assert res.safe is False and res.reason
