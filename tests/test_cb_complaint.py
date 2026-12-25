"""Phase 3: amount over the cap, payment warnings, sections, deadlines, and the printed draft."""
import json
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import complaint as c, config, main, official, record, rules
from app.schema import CheckResult, Fee, Promise


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(record, "CHAIN", tmp_path / "chain.json")
    monkeypatch.setattr(config, "LLM_PROVIDER", "mock")
    return TestClient(main.app, raise_server_exceptions=False)


def saved(country="SA", fees=(), job="driver", doc_job="loader"):
    p = Promise(source="voice_note", job_title=job, country=country, fees_paid=[Fee(amount_bdt=a) for a in fees])
    docs = [Promise(source="visa", job_title=doc_job, country=country)]
    r = CheckResult(transcript="কথা <b>x</b>", promise=p, documents=docs, flags=rules.run_rules(p, docs), not_checked=[], explanation_bn="x")
    return record.save_record(r, {})[0]


# ---- amount over the cap
@pytest.mark.parametrize("paid,over", [(100000, 0), (165000, 0), (165001, 1), (450000, 285000)])
def test_below_at_and_above_the_cap(paid, over):
    assert c.amount_over_cap(paid, "SA", "male").over == over


def test_no_payment_data_is_not_calculated():
    assert c.amount_over_cap(None, "SA", "male").over is None
    d = c.build(None, [], "male", "SA")
    assert d["total"] is None and "টাকা দেওয়ার কোনো তথ্য" in c.render(d) and c.OVER_LABEL not in c.render(d)


def test_each_worker_case():
    assert c.amount_over_cap(50000, "SA", "female_domestic").over == 50000  # should cost nothing
    for worker, country in (("female_domestic", "JO"), ("female_other", "SA"), ("female_other", "QA")):
        o = c.amount_over_cap(500000, country, worker)
        assert o.over is None and o.cap is None and "পাইনি" in o.note
    blank = c.amount_over_cap(200000, "SA", "")
    assert blank.over == 35000 and "পুরুষ কর্মী হলে" in blank.note
    assert c.amount_over_cap(200000, "KH", "male").over is None and c.amount_over_cap(200000, None, "male").over is None


def test_a_woman_never_sees_the_male_cap_in_the_draft(client):
    rid = saved(fees=[400000])
    page = client.post("/api/complaint", data={"record_id": rid, "worker": "female_other"}).text
    assert "R05" not in page and "১,৬৫,০০০" not in page and "ধারা ২১" not in page and c.OVER_LABEL not in page


# ---- payments
def test_payment_warnings_and_blank_rows():
    rows = c.payments_from_form(["৪,৫০,০০০", "", "-5"], ["2026-11-10", "", "bad"], ["broker", "", "<x>"], ["cash", "", ""], ["no", "", ""])
    assert rows == [c.Payment(450000, "2026-11-10", "broker", "cash", "no")]
    assert len(c.payment_warnings(rows)) == 2
    assert not c.payment_warnings([c.Payment(1, "", "agency", "agency_bank", "yes")]) and not c.payment_warnings([c.Payment(5)])
    assert c.payment_warnings([c.Payment(5, method="personal")]) == [c.WARNINGS["personal"]]


def test_form_amount_replaces_the_amount_in_the_record(client):
    rid = saved(fees=[400000])
    assert "২,৩৫,০০০ টাকা" in client.post("/api/complaint", data={"record_id": rid, "worker": "male"}).text
    page = client.post("/api/complaint", data={"record_id": rid, "worker": "male", "amount": ["200000", "", "10000"],
                                               "date": ["", "", ""], "paid_to": ["", "", "agency"], "method": ["", "", "cash"], "receipt": ["", "", "yes"]}).text
    assert "৪৫,০০০ টাকা" in page and "২,৩৫,০০০" not in page and "নগদ টাকা দেওয়া" in page and "এজেন্সি" in page


# ---- sections
def test_sections_follow_the_situation():
    def keys(*a):
        return [s["key"] for s in c.sections_for(*a)]
    assert keys(set(), None, False, False, False) == ["27", "28", "41"]
    assert keys({"R01"}, 0, True, False, False) == ["27", "28", "31(খ)", "31(ঘ)", "41", "43"]
    assert "31(গ)" in keys(set(), None, False, True, False) and "29" in keys(set(), None, False, False, True)
    full = keys({"R07"}, 5, True, False, False)
    assert {"21", "22", "35A", "43"} <= set(full)


def test_every_section_reason_rests_on_the_official_text():
    words = {"21": "সর্বোচ্চ সীমা", "22": "যৌথ ও পৃথকভাবে দায়ী", "27": "আইনগত সহায়তা", "28": "ক্ষতিপূরণের জন্য দেওয়ানী মামলা", "29": "দেশে ফিরিয়া আসিবার",
             "31(খ)": "মিথ্যা আশ্বাস", "31(গ)": "পাসপোর্ট", "31(ঘ)": "অধিক বেতন-ভাতা", "35A": "সুনির্দিষ্টভাবে দণ্ডের বিধান উল্লেখ নাই",
             "41": "অভিযোগ উত্থাপন", "43": "উদ্ধার"}
    assert set(words) == set(c.SECTION_WHY)
    norm = lambda s: s.replace("\u09df", "\u09af\u09bc")
    for key, w in words.items():
        assert norm(w) in norm(official.section(key.split("(")[0])["text"]), key
    t = official.section("41")["text"]
    assert "৩০ (ত্রিশ) কার্য দিবসের" in t and "৩ (তিন) মাসের" in t


# ---- deadlines
HOL = {"2026": ["2026-12-16", "2026-12-25"], "2027": ["2027-02-21"]}


def test_weekend_and_holiday_are_skipped():
    # Tuesday 15 Dec 2026 -> 16 Dec is a listed holiday, 17 is Thursday (day 1), 18-19 Fri-Sat, 20 Sunday (day 2)
    assert c.add_working_days(date(2026, 12, 15), 1, HOL) == (date(2026, 12, 17), False)
    assert c.add_working_days(date(2026, 12, 15), 2, HOL) == (date(2026, 12, 20), False)


def test_missing_holiday_list_makes_the_date_approximate():
    assert c.add_working_days(date(2026, 12, 27), 30, {"2026": HOL["2026"]})[1] is True
    assert c.add_working_days(date(2026, 12, 27), 30, HOL)[1] is False
    assert c.deadlines(date(2026, 12, 27))["approximate"] is True


def test_settlement_is_three_months_after_the_investigation_ends():
    d = c.deadlines(date(2026, 12, 27), date(2027, 1, 31), today=date(2027, 2, 1))
    assert d["settle_by"] == "2027-04-30" and d["passed"] == []  # no 31 April
    late = c.deadlines(date(2026, 1, 1), today=date(2026, 12, 25))
    assert late["passed"] == ["investigation", "settlement"] and "১৬১৩৫" in late["action_bn"] and "১৬৬৯৯" in late["action_bn"]


def test_deadline_routes(client):
    ok = client.get("/api/deadline", params={"received": "2026-12-27"}).json()
    assert ok["investigation_by"] == "2027-02-07"
    for q in ({"received": "x"}, {"received": "2026-12-27", "ended": "2026-01-01"}, {"received": "2026-12-27", "ended": "zz"}):
        r = client.get("/api/deadline", params=q)
        assert r.status_code == 400 and re.search("[ঀ-৿]", r.json()["detail"])
    r = client.get("/api/deadline.ics", params={"received": "2026-12-27"})
    assert r.headers["content-type"].startswith("text/calendar") and r.content.count(b"BEGIN:VEVENT") == 2
    assert all(len(line) <= 75 for line in r.content.split(b"\r\n")) and b"DTSTART;VALUE=DATE:20270207" in r.content
    r.content.decode("utf-8")


# ---- the page
def test_demo_case_works_without_any_ai(client, monkeypatch):
    from app import llm
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    for name in ("complete", "chat", "json_call", "text_call"):
        monkeypatch.setattr(llm, name, lambda *a, **k: pytest.fail("the AI was called"), raising=False)
    before = record.count()
    page = client.get("/complaint/demo").text
    for want in ("SPECIMEN", "২,৮৫,০০০ টাকা", "৪,৫০,০০০", "R01", "R05", "ধারা ৪১", "ধারা ৪৩", "নেই", "প্রযোজ্য হতে পারে", c.DISCLAIMER):
        assert want in page, want
    assert record.count() == before


def test_draft_is_escaped_unsaved_and_promises_nothing(client):
    rid, before = saved(fees=[400000]), record.count()
    r = client.post("/api/complaint", data={"record_id": rid, "worker": "<script>", "country": "SA", "papers_held": "true", "abroad": "true"})
    assert r.status_code == 200 and "<b>x</b>" not in r.text and "<script>" not in r.text and r.headers["cache-control"] == "no-store"
    assert "ধারা ৩১(গ)" in r.text and "ধারা ২৯" in r.text and rid in r.text and record.load(rid)["hash"] in r.text
    text = re.sub("<[^>]+>", " ", r.text)
    for bad in ("গ্যারান্টি", "নিশ্চিত ফেরত", "ভঙ্গ করেছে", "লঙ্ঘন করেছে", "ফেরত পাবেন"):
        assert bad not in text
    assert record.count() == before


def test_lost_or_missing_record_still_gives_a_draft(client):
    gone = client.post("/api/complaint", data={"record_id": "x" * 32, "country": "QA", "worker": "male", "amount": "300000"})
    assert gone.status_code == 200 and "রেকর্ডটি পাওয়া যায়নি" in gone.text and "১,৯৯,২২০ টাকা" in gone.text
    assert client.post("/api/complaint").status_code == 200


def test_off_switch(client, monkeypatch):
    monkeypatch.setattr(config, "FEATURE_COMPLAINT", False)
    assert client.get("/complaint/demo").status_code == 404 and client.post("/api/complaint").status_code == 404
    assert client.get("/api/legal").json()["complaint"] is None


def test_holiday_file_holds_only_dates():
    for year, days in json.loads(c.HOLIDAYS_FILE.read_text(encoding="utf-8"))["years"].items():
        assert all(date.fromisoformat(d).year == int(year) for d in days)
