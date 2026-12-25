"""Insults and random text get a calm reply; angry messages with real facts are checked as usual."""
import pytest
from fastapi.testclient import TestClient

from app import chat, config, main, privacy, rag, record

INSULTS = ["dalal tor mayere chudi", "দালাল তোর মায়রে চুদি", "শালা কুত্তার বাচ্চা", "khankir pola", "Fuck you"]
EMPTY = ["asdf", "হ্যালো ভাই", "qwerty 123", "দালাল করিম", "😡😡"]
REAL = ["দালাল একটা চোর, সৌদিতে ড্রাইভারের কাজ বলে ৪ লাখ ৫০ হাজার টাকা নিয়েছে",
        "kuttar baccha dalal amar taka niye palaise", "শালা দালাল পাসপোর্ট আটকে রেখেছে", "মালির কাজ দিবে বলছে", "saudi te 1500 riyal dibe"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(record, "CHAIN", tmp_path / "chain.json")
    monkeypatch.setattr(config, "LLM_PROVIDER", "mock")
    chat.SESSIONS.clear()
    return TestClient(main.app)


@pytest.mark.parametrize("text", INSULTS + EMPTY)
def test_nothing_to_check_gives_a_calm_reply_and_saves_nothing(client, text):
    before = record.count()
    r = client.post("/api/check", data={"transcript": text})
    assert r.status_code == 422 and "১৬১৩৫" in r.json()["detail"] and text not in r.json()["detail"]
    assert r.json()["code"] == ("no_facts_upset" if text in INSULTS else "no_facts")
    assert record.count() == before


@pytest.mark.parametrize("text", REAL)
def test_angry_words_never_block_a_real_message(client, text):
    r = client.post("/api/check", data={"transcript": text})
    assert r.status_code == 200 and r.json()["flags"]


def test_a_paper_is_always_checked(client):
    r = client.post("/api/check", data={"transcript": INSULTS[0], "consent": privacy.CONSENT_VERSION},
                    files={"documents": ("v.json", b'{"doc_type":"visa","job_title":"loader","country":"SA"}', "application/json")})
    assert r.status_code == 200 and r.json()["documents"]


@pytest.mark.parametrize("text", INSULTS)
def test_insult_as_a_question(client, text):
    d = client.post("/api/ask", data={"question": text}).json()
    assert d["mode"] == "no_match" and "স্বাভাবিক" in d["answer"] and not d["sources"]
    assert any(a["href"] == "tel:16135" for a in d["actions"])


def test_a_worker_who_was_insulted_still_gets_help():
    for q in ("মালিক আমাকে মাগি বলে গালি দেয়, মারধর করে, কী করব?", "malik amake kutta bole, beton dey na"):
        assert "রাগ বা কষ্ট" not in rag.answer(q, generate=False)["answer"]


def test_whatsapp_chat(client, monkeypatch):
    monkeypatch.setattr(chat, "may_upload", lambda user: True)
    assert "স্বাভাবিক" in chat.on_text("u1", INSULTS[0]) and not chat.session("u1")["transcripts"]
    chat.on_text("u1", "asdf")
    assert "যাচাই করার মতো তথ্য" in chat.run_check("u1") and record.count() == 0
    chat.on_text("u1", REAL[0])
    assert "সরকার-নির্ধারিত" in chat.run_check("u1")


def test_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(config, "FEATURE_CALM_REPLY", False)
    assert client.post("/api/check", data={"transcript": "asdf"}).status_code == 200
