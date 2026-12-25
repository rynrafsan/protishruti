"""The WhatsApp conversation, message by message. Written against the code before app/chat.py was split out."""
import asyncio
import json

import pytest

from app import asr, chat, config, record, whatsapp

VISA = json.dumps({"source": "visa", "job_title": "cleaner", "visa_category": "domestic worker"}).encode()
SLIP = json.dumps({"source": "payslip", "salary_delay_days": 45}).encode()
MEDIA = {"visa": (VISA, "application/json"), "slip": (SLIP, "application/json"), "voice": (b"ogg", "audio/ogg")}


@pytest.fixture
def talk(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(record, "CHAIN", tmp_path / "chain.json")
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    sent = []

    async def send(to, text):
        sent.append((to, text))

    async def media(media_id):
        return MEDIA[media_id]
    monkeypatch.setattr(whatsapp, "send_text", send)
    monkeypatch.setattr(whatsapp, "download_media", media)

    def say(kind, value=None, user="u1", **extra):
        body = {"body": value} if kind == "text" else {"id": value, **extra}
        sent.clear()
        asyncio.run(whatsapp.handle_message({"from": user, "type": kind, kind: body}))
        assert all(to == user for to, _ in sent)
        return [text for _, text in sent]
    yield say
    chat.SESSIONS.clear()


def test_help_and_unknown_messages(talk):
    for m in (("text", "Help"), ("text", "সাহায্য"), ("text", "hi"), ("sticker", "x")):
        assert talk(*m) == [whatsapp.HELP]


def test_promise_document_check(talk, tmp_path, monkeypatch):
    assert talk("text", "যাচাই") == ["আগে দালাল কী বলেছে তা পাঠান।"]
    assert talk("text", "সৌদিতে ফ্যাক্টরির কাজ, বেতন ৩৫ হাজার টাকা") == [
        "লিখে রাখা হলো। কাগজের ছবি পাঠান, তারপর 'check' লিখুন।"]
    got = "কাগজ পাওয়া গেছে। আরও থাকলে পাঠান, না হলে 'check' লিখুন।"
    assert talk("document", "visa", filename="visa.json") == [got]
    assert talk("document", "slip", filename="slip.json") == [got]
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.test")
    reply, = talk("text", "check")
    for part in ("কাগজে লেখা কাজ আর প্রতিশ্রুত কাজ আলাদা", "গৃহকর্মীর ভিসা", "৩০ দিনের বেশি দেরিতে", "আইন:", "এখন:"):
        assert part in reply
    rid = reply.rsplit("/", 1)[1]
    assert reply.endswith(f"\n\nরেকর্ড: https://example.test/api/records/{rid}")
    saved = json.loads((tmp_path / f"{rid}.json").read_text(encoding="utf-8"))
    assert set(saved["attachments_sha256"]) == {"doc:visa", "doc:slip"}
    assert len(saved["result"]["documents"]) == len(saved["result"]["payslips"]) == 1
    assert talk("text", "check") == ["আগে দালাল কী বলেছে তা পাঠান।"]  # the session starts fresh


def test_users_do_not_mix(talk):
    talk("text", "সৌদিতে কাজ", user="u1")
    assert talk("text", "check", user="u2") == ["আগে দালাল কী বলেছে তা পাঠান।"]


def test_voice_note(talk, monkeypatch):
    monkeypatch.setattr(asr, "transcribe", lambda data, suffix=".ogg": {"text": "সৌদিতে কাজ"})
    assert talk("audio", "voice") == ["ভয়েস নোট পাওয়া গেছে। আমি যা বুঝেছি তা 'check' দিলে দেখাব।"]
    reply, = talk("text", "CHECK")
    assert "\n\nরেকর্ড আইডি: " in reply


def test_question(talk):
    assert talk("text", "প্রশ্ন") == ["প্রশ্নটি লিখুন, যেমন: প্রশ্ন সৌদি যেতে সরকারি খরচ কত?"]
    for q in ("প্রশ্ন সৌদি যেতে সরকারি খরচ কত?", "? সৌদি যেতে সরকারি খরচ কত?", "প্রশ্ন: সৌদি যেতে সরকারি খরচ কত?"):
        reply, = talk("text", q)
        assert "১,৬৫,০০০" in reply and "📞 প্রবাসবন্ধু ১৬১৩৫" in reply and "সূত্র:\n[1]" in reply


def test_failure_still_answers(talk):
    assert talk("image", "gone") == ["দুঃখিত, সমস্যা হয়েছে। আবার চেষ্টা করুন। (KeyError)"]
    reply, = talk("audio", "voice")  # speech-to-text is off
    assert reply == "দুঃখিত, সমস্যা হয়েছে। আবার চেষ্টা করুন। (RuntimeError)"
