"""Phase 4: exact law text, drafts that wait for a person, and the approval page."""
import json

import pytest
from fastapi.testclient import TestClient

from app import law_search, numbers_check, official, passages, rag
from app.main import app

ADMIN = "correct-horse-battery"
ORIGIN = {"X-Docs-Admin": "1"}


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Decisions go to a temporary file: the repository's approvals are never touched by a test."""
    monkeypatch.setattr(passages, "APPROVALS", tmp_path / "approvals.json")
    monkeypatch.setenv("DOCS_ADMIN_PASSWORD", ADMIN)
    for k in ("DOCS_GITHUB_REPO", "DOCS_GITHUB_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    passages.refresh()
    yield passages
    monkeypatch.undo()
    passages.refresh()


def draft(did="law_41"):
    return next(d for d in passages.queue() if d["id"] == did)


# ---------- the number check
def test_every_section_is_stored_with_a_hash_and_a_link():
    s = official.sections()
    assert len(s) == 53 and {"14A", "30A", "33A", "35A"} <= set(s)
    assert all(x["content_hash"] and x["url"].startswith("https://bdlaws.minlaw.gov.bd/") for x in s.values())


def test_number_check_catches_wrong_figures():
    law = official.section("31")["text"]
    assert numbers_check.problems("৫ বছর পর্যন্ত জেল আর কমপক্ষে ১ লাখ টাকা জরিমানা", law) == []
    assert "at least" in numbers_check.problems("সর্বোচ্চ ১ লাখ টাকা জরিমানা", law)[0]  # the mistake the site once had
    assert numbers_check.problems("কমপক্ষে ২ লাখ টাকা জরিমানা", law)
    assert numbers_check.problems("সাত বছর পর্যন্ত জেল", law)
    assert numbers_check.problems("৫ মাস পর্যন্ত জেল", law)
    assert "section 99" in numbers_check.problems("ধারা ৯৯ অনুযায়ী", law, {"৩১"})[0]


def test_every_law_draft_in_the_queue_passes():
    laws = [d for d in passages.drafts() if d["kind"] == "official"]
    assert len(laws) >= 15
    for d in laws:
        assert passages.problems(d, d["text"]) == [], d["id"]
        assert d["source"].startswith("https://bdlaws.minlaw.gov.bd/") and len(d["text"]) <= 900


# ---------- nothing goes live by itself
def test_drafts_are_not_live_until_approved(store):
    assert store.live() == [] and {d["state"] for d in store.queue()} == {"waiting"}
    ids = {c.id for c in rag.get_index().chunks}
    assert not ids & {d["id"] for d in store.drafts()}


def test_approve_shows_the_passage_with_its_label(store):
    d = draft("pack_jawar_age_bmet_dhap_6")  # welfare fee: news
    store.decide(d["id"], "approve", "Tester", d["draft_hash"])
    r = rag.answer("কল্যাণ ফি এখন কত টাকা?", generate=False)
    assert r["sources"][0]["id"] == d["id"] and r["sources"][0]["label"] == "সরকারি সূত্র নয়" and "সরকারি সূত্র নয়" in r["answer"]
    saved = json.loads(passages.APPROVALS.read_text(encoding="utf-8"))
    assert saved["decisions"][d["id"]]["by"] == "Tester" and saved["history"][0]["at"]
    store.decide(d["id"], "undo", "Tester", d["draft_hash"])
    assert store.live() == []


def test_an_approval_ends_when_the_draft_changes(store, monkeypatch):
    d = draft()
    store.decide(d["id"], "approve", "Tester", d["draft_hash"])
    changed = [{**x, "text": x["text"] + " আরও।"} if x["id"] == d["id"] else x for x in passages.drafts()]
    monkeypatch.setattr(passages, "drafts", lambda: changed)
    assert store.live() == [] and draft()["changed_since"]


def test_an_edit_with_a_wrong_number_cannot_be_approved(store):
    d = draft()
    with pytest.raises(passages.ReviewError, match="90"):
        store.decide(d["id"], "approve", "Tester", d["draft_hash"], d["text"].replace("৩০ কার্যদিবস", "৯০ কার্যদিবস"))
    with pytest.raises(passages.ReviewError, match="changed after"):
        store.decide(d["id"], "approve", "Tester", "old")


def test_review_needs_a_login_and_records_who(store):
    c = TestClient(app)
    d = draft()
    url, body = f"/api/docs/admin/review/{d['id']}", {"action": "approve", "draft_hash": d["draft_hash"]}
    assert c.get("/api/docs/admin/review").status_code == 401 and c.post(url, json=body, headers=ORIGIN).status_code == 401
    assert c.post("/api/docs/admin/demo", json={"on": True}, headers=ORIGIN).status_code == 401
    assert c.post("/api/docs/admin/login", json={"password": ADMIN, "name": "Rina"}, headers=ORIGIN).status_code == 200
    assert c.post(url, json=body).status_code == 403  # no header: a form on another site cannot approve
    assert c.post(url, json=body, headers=ORIGIN).json()["decision"]["by"] == "Rina"
    rows = {p["id"]: p for p in c.get("/api/docs/admin/review").json()["passages"]}
    assert rows[d["id"]]["state"] == "approved" and "৩০ (ত্রিশ)" in rows[d["id"]]["official_text"]


# ---------- the exact text
def test_a_named_section_is_shown_word_for_word():
    r = rag.answer("ধারা ৩৫ক কী বলে?", generate=False)
    assert r["mode"] == "law" and "অনধিক ৬ (ছয়) মাস কারাদণ্ড" in r["answer"] and r["law"][0]["url"].startswith("https://bdlaws")
    assert "1[" not in r["answer"]
    assert rag.answer("শ্রম আইনের ধারা ২৭ কী?", generate=False)["mode"] != "law"  # another law, which we do not hold


@pytest.mark.parametrize("q,no", [("ভিসা কেনাবেচা করলে কী শাস্তি?", "33"), ("How many days to investigate a complaint?", "41"),
                                  ("dalal passport atke rekheche, eta ki oporadh?", "31")])
def test_legal_answers_carry_a_section_and_link(q, no):
    law = rag.answer(q, generate=False)["law"]
    assert no in [c["section"] for c in law] and all(c["url"].startswith("https://bdlaws.minlaw.gov.bd/act-1131/") for c in law)


def test_fee_answers_name_the_law():
    r = rag.answer("কাতার যেতে ৪ লাখ টাকা দিয়েছি, বেশি হয়েছে?", generate=False)
    assert r["mode"] == "fact" and [c["section"] for c in r["law"]] == ["43", "41"]


def test_words_that_only_contain_fee_are_not_fee_questions():
    assert rag.fee_answer("সৌদিতে কফিল আমার আকামা রেখে দিয়েছে") is None
    assert rag.fee_answer("সৌদি যেতে তাকামুল সার্টিফিকেট লাগবে?") is None
    assert rag.fee_answer("সৌদি যেতে সরকারি ফি কত?") is not None


def test_law_search_can_be_switched_off(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "FEATURE_LAW_SEARCH", False)
    r = rag.answer("ধারা ৩৫ক কী বলে?", generate=False)
    assert r["mode"] != "law" and r["law"] == [] and TestClient(app).get("/api/law/41").status_code == 404


def test_law_endpoint():
    c = TestClient(app)
    d = c.get("/api/law/41").json()
    assert "৩০ (ত্রিশ) কার্য দিবসের" in d["text"] and d["official"]["checked_bn"]
    assert c.get("/api/law/999").status_code == 404


def test_scores_do_not_drop():
    from tools import law_eval, rag_eval
    h1, h3, _, ok, *_ = rag_eval.run(rag_eval.GOLD)
    assert (h1, h3, ok) == (41, 41, 40)
    h1, h3, _, ok, *_ = rag_eval.run(rag_eval.HELD_OUT)
    assert (h1, h3, ok) == (15, 16, 16)
    rows = [r for r in law_eval.load() if r["split"] == "tune"]
    law = [r for r in rows if r["set"] == "law"]
    assert sum(law_eval.law_result(r)[1] for r in law) / len(law) >= 0.9
    off = [r for r in rows if r["set"] == "refuse"]
    assert sum(rag.answer(r["q"], generate=False)["mode"] == "no_match" for r in off) >= 11
