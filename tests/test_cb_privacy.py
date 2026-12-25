"""Phase 2: signature, limits, clean logs, admin login, photo flow, vault, consent, delete."""
import asyncio
import hashlib
import hmac
import io
import json
import logging

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import chat, config, docreader, llm, main, privacy, record, whatsapp
from app.privacy_kit.image_redact import RedactionResult
from app.schema import CheckResult, Promise

V = privacy.CONSENT_VERSION


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(record, "CHAIN", tmp_path / "chain.json")
    monkeypatch.setattr(config, "LLM_PROVIDER", "mock")
    chat.SESSIONS.clear()
    return TestClient(main.app, raise_server_exceptions=False)


def result():
    return CheckResult(promise=Promise(), documents=[], flags=[], not_checked=[], explanation_bn="নমুনা SPECIMEN-SECRET")


# ---- webhook
def test_webhook_fails_closed_and_checks_the_signature(client, monkeypatch):
    seen = []
    monkeypatch.setattr(whatsapp, "handle_message", lambda msg: seen.append(msg))
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [{"from": "8801700000000"}]}}]}]}).encode()
    monkeypatch.delenv("META_APP_SECRET", raising=False)
    assert client.post("/whatsapp/webhook", content=body).status_code == 503
    monkeypatch.setenv("META_APP_SECRET", "s3cret")
    assert client.post("/whatsapp/webhook", content=body).status_code == 401
    sig = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert client.post("/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sig}).status_code == 200
    assert len(seen) == 1


# ---- limits
def test_a_room_of_judges_is_not_limited_but_a_flood_is(client):
    assert all(client.get("/api/legal").status_code == 200 for _ in range(100))
    codes = [client.post("/api/check", data={}).status_code for _ in range(70)]
    assert 429 not in codes[:60] and codes[-1] == 429
    r = client.post("/api/check", data={})
    assert "পরে আবার" in r.json()["detail"] and r.headers["Retry-After"]


def test_upload_cap_also_without_a_content_length(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 1)
    big = b"x" * (2 * 1024 * 1024)
    parts = (b'--b\r\nContent-Disposition: form-data; name="audio"; filename="a.ogg"\r\n\r\n', big, b"\r\n--b--\r\n")
    r = client.post("/api/transcribe", content=iter(parts), headers={"Content-Type": "multipart/form-data; boundary=b"})
    assert r.status_code == 413


def test_security_headers(client):
    h = client.get("/api/legal").headers
    assert h["X-Frame-Options"] == "DENY" and h["Referrer-Policy"] == "no-referrer" and h["Cache-Control"] == "no-store"


# ---- logs
def test_logs_are_clean_for_child_and_uvicorn_loggers():
    privacy.install_log_scrubber()
    out = io.StringIO()
    h = logging.StreamHandler(out)
    names = ["protishruti", "protishruti.child.deep", "uvicorn", "uvicorn.error", "httpx"]
    for n in names:
        lg = logging.getLogger(n)
        lg.addHandler(h)
        lg.warning("call %s passport %s", "০১৭১২৩৪৫৬৭৮", "BX0123456")
        try:
            raise ValueError("NID 1234567890123")
        except ValueError:
            lg.exception("failed for +8801712345678")
        lg.removeHandler(h)
    from uvicorn.logging import AccessFormatter
    acc = logging.getLogger("uvicorn.access")
    h2 = logging.StreamHandler(out)
    h2.setFormatter(AccessFormatter("%(client_addr)s %(request_line)s %(status_code)s", use_colors=False))
    acc.addHandler(h2)
    acc.setLevel(logging.INFO)
    acc.info('%s - "%s %s HTTP/%s" %d', "203.0.113.9:5555", "GET", "/api/records/" + "Ab1_" * 8, "1.1", 200)
    acc.removeHandler(h2)
    text = out.getvalue()
    for secret in ("01712345678", "০১৭১২৩৪৫৬৭৮", "BX0123456", "1234567890123", "203.0.113.9", "Ab1_Ab1_"):
        assert secret not in text, secret
    assert text.count("[PHONE]") >= len(names) and "[RECORD]" in text and "200" in text


# ---- admin
def test_every_admin_route_needs_a_login(client, monkeypatch):
    monkeypatch.setenv("DOCS_ADMIN_PASSWORD", "x" * 16)
    from app.docsite import routes
    admin = [(r.path, m) for r in routes.router.routes for p in [r.path] for m in r.methods if "/admin/" in p and p not in
             ("/api/docs/admin/login", "/api/docs/admin/logout", "/api/docs/admin/me")]
    assert len(admin) >= 12
    for p, m in admin:
        url = p.replace("{version}", "1").replace("{item_id}", "x")
        body = {"files": {"file": ("a.png", b"x")}} if p.endswith("/photo") else {"json": {}}
        assert client.request(m.upper(), url, **body).status_code in (401, 403), (m, p)
    assert client.get("/api/docs/admin/me").json().get("role") is None


# ---- photos
def photo() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(b, "PNG")
    return b.getvalue()


def masked(text, safe=True):
    return RedactionResult(Image.new("RGB", (400, 300), "black"), text, [], safe, "", 30, 80)


@pytest.fixture()
def ai(monkeypatch):
    calls = []
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")

    def fake(system, prompt, image=None, mime=None, **k):
        calls.append({"prompt": prompt, "image": image})
        return dict(calls_reply[min(len(calls) - 1, len(calls_reply) - 1)])
    calls_reply = [{"doc_type": "visa", "job_title": "loader", "visa_expiry": "2027-08-30"}]
    monkeypatch.setattr(llm, "call", fake)
    return calls, calls_reply


def test_text_is_enough_so_the_photo_is_never_sent(ai, monkeypatch):
    calls, _ = ai
    monkeypatch.setattr(docreader, "mask_photo", lambda d: masked("Profession loader BX0123456 01712345678"))
    p = docreader.read_document(photo(), "visa.png", "image/png")
    assert p.job_title == "loader" and [c["image"] for c in calls] == [None]
    assert "BX0123456" not in calls[0]["prompt"] and "01712345678" not in calls[0]["prompt"]


def test_masked_photo_is_sent_only_when_the_text_lacks_something(ai, monkeypatch):
    calls, reply = ai
    reply[:] = [{"doc_type": "visa"}, {"doc_type": "visa", "job_title": "loader"}]
    monkeypatch.setattr(docreader, "mask_photo", lambda d: masked("???"))
    raw = photo()
    assert docreader.read_document(raw, "visa.png", "image/png").job_title == "loader"
    assert len(calls) == 2 and calls[1]["image"] and calls[1]["image"] != raw


@pytest.mark.parametrize("res", [masked("x", safe=False), None])
def test_unclear_photo_or_no_ocr_sends_nothing(ai, monkeypatch, res, client):
    calls, _ = ai
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(docreader, "mask_photo", lambda d: res)
    p = docreader.read_document(photo(), "visa.png", "image/png")
    assert calls == [] and p.unreadable_fields == [docreader.UNCLEAR]
    privacy.give_consent("u", "whatsapp")
    assert "আবার পাঠান" in chat.on_file("u", "m1", photo(), "visa.png", "image/png")
    assert chat.SESSIONS["u"]["docs"] == []


# ---- records
def test_records_are_encrypted_erasable_and_the_chain_holds(client, tmp_path):
    a, _ = record.save_record(result(), {"doc:a": b"1"})
    b, h = record.save_record(result(), {"doc:b": hashlib.sha256(b"2").hexdigest()})
    stored = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"SPECIMEN-SECRET" not in stored and a.encode() not in stored
    page = client.get(f"/api/records/{b}")
    assert page.status_code == 200 and "SPECIMEN-SECRET" in page.text and h in page.text
    assert client.delete(f"/api/records/{a}").json() == {"deleted": True}
    assert client.get(f"/api/records/{a}").status_code == 404 and client.get(f"/api/records/{b}").status_code == 200
    assert client.delete(f"/api/records/{a}").status_code == 404
    assert record.verify_chain() and client.get("/health").json()["chain_valid"] is True
    chain = json.loads((tmp_path / "vault" / "chain.json").read_text())
    chain[0]["created"] += 1
    (tmp_path / "vault" / "chain.json").write_text(json.dumps(chain))
    assert record.verify_chain() is False


def test_records_expire(client, monkeypatch):
    rid, _ = record.save_record(result(), {})
    now = record.time.time()
    monkeypatch.setattr("app.privacy_kit.vault.time.time", lambda: now + 31 * 86400)
    assert not record.exists(rid)


def test_old_plain_records_stay_readable(client, monkeypatch):
    monkeypatch.setattr(config, "RECORD_VAULT", False)
    old, _ = record.save_record(result(), {})
    monkeypatch.setattr(config, "RECORD_VAULT", True)
    new, _ = record.save_record(result(), {})
    assert len(old) == 12 and client.get(f"/api/records/{old}").status_code == 200 and record.verify_chain()
    assert client.delete(f"/api/records/{old}").status_code == 409 and record.count() == 2


def test_records_survive_a_restart_with_a_key(client, monkeypatch):
    import base64
    monkeypatch.setenv("RECORD_MASTER_KEY", base64.b64encode(b"k" * 32).decode())
    monkeypatch.setattr(record, "_store", record._Vault())
    rid, _ = record.save_record(result(), {})
    monkeypatch.setattr(record, "_store", record._Vault())
    assert record.exists(rid) and client.get("/health").json()["record_key"] == "set"


# ---- consent
def test_web_uploads_need_consent(client):
    doc = {"documents": ("v.json", b'{"doc_type":"visa","job_title":"loader","country":"SA"}', "application/json")}
    text = {"transcript": "সৌদিতে ড্রাইভারের কাজ, ৪ লাখ টাকা দিয়েছি।"}
    r = client.post("/api/check", data=text, files=doc)
    assert r.status_code == 400 and "সম্মতি" in r.json()["detail"]
    assert client.post("/api/transcribe", files={"audio": ("a.ogg", b"x")}).status_code == 400
    assert client.post("/api/check", data={**text, "consent": V}, files=doc).status_code == 200
    assert client.get("/api/public-config").json()["consent"]["version"] == V


def test_whatsapp_consent_then_delete(client, monkeypatch, tmp_path):
    sent, fetched = [], []

    async def send(to, text):
        sent.append((to, text))

    async def fetch(mid):
        fetched.append(mid)
        return b'{"doc_type":"visa","job_title":"loader","country":"SA"}', "application/json"
    monkeypatch.setattr(whatsapp, "send_text", send)
    monkeypatch.setattr(whatsapp, "download_media", fetch)
    me = "8801712345678"

    def say(**body):
        asyncio.run(whatsapp.handle_message({"from": me, **body}))
        return sent[-1][1]
    doc = {"type": "document", "document": {"id": "m1", "filename": "v.json"}}
    assert "১৮" in say(**doc) and fetched == []                          # nothing is downloaded before consent
    assert "১৮" in say(type="text", text={"body": "সৌদিতে ড্রাইভারের কাজ"})
    assert "ধন্যবাদ" in say(type="text", text={"body": "রাজি"})
    say(type="text", text={"body": "সৌদিতে ড্রাইভারের কাজ, আমার নম্বর 01712345678"})
    say(**doc)
    assert b"loader" not in repr(chat.SESSIONS[privacy.person(me)]["attachments"]).encode()
    rid = say(type="text", text={"body": "যাচাই"}).split()[-1]
    assert record.exists(rid)
    everything = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()) + repr(chat.SESSIONS).encode()
    assert me.encode() not in everything and b"01712345678" not in everything
    assert "মুছে দেওয়া হয়েছে" in say(type="text", text={"body": "মুছুন"})
    assert not record.exists(rid) and record.verify_chain() and "১৮" in say(**doc)
    assert all(to == me for to, _ in sent)
