"""Phase 1: one official fee file, and the same cap everywhere."""
import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app import config, legal, official, rag, rules
from app.main import app
from app.schema import Fee, Promise

OFF = json.loads((config.ROOT / "data" / "official" / "fees_official.json").read_text(encoding="utf-8"))
CODES = {"Saudi Arabia": "SA", "Malaysia": "MY", "Qatar": "QA", "Oman": "OM", "UAE": "AE", "Kuwait": "KW", "Bahrain": "BH",
         "Jordan": "JO", "Lebanon": "LB", "Iraq": "IQ", "Libya": "LY", "Egypt": "EG", "Maldives": "MV", "Brunei": "BN",
         "Russia": "RU", "Singapore": "SG", "Japan": "JP"}
CAPS = [(CODES[c["country"]], c["cap"]) for c in OFF["caps"]]


def test_there_are_17_countries():
    assert len(CAPS) == 17 and dict(CAPS)["EG"] == 120080 and dict(CAPS)["SG"] == 262270 and dict(CAPS)["JP"] == 148500


@pytest.mark.parametrize("code,cap", CAPS)
def test_calculator_rule_and_chat_give_the_same_cap(code, cap):
    api = TestClient(app).get("/api/legal").json()["caps"]
    assert api["caps_bdt"][code] == cap
    at = Promise(source="manual", country=code, fees_paid=[Fee(paid_to="broker", amount_bdt=cap)])
    over = Promise(source="manual", country=code, fees_paid=[Fee(paid_to="broker", amount_bdt=cap + 1)])
    assert rules.r05_fee_cap(at, []) == [] and f"{cap:,}" in rules.r05_fee_cap(over, [])[0].promised
    name = api["names_bn"][code]
    r = rag.answer(f"{name} যেতে সরকারি খরচ কত?", generate=False)
    assert r["mode"] == "fact" and rag.bn_money(cap) in r["answer"]
    over_chat = rag.answer(f"{name} যেতে {cap + 50000} টাকা দিয়েছি, বেশি হয়েছে?", generate=False)
    assert over_chat["compare"]["cap_bdt"] == cap and over_chat["compare"]["over_bdt"] == 50000


def test_generated_files_match_the_official_file():
    out = subprocess.run([sys.executable, "tools/build_fees.py", "--check"], cwd=config.ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout


def test_citations_point_at_the_right_source():
    r = rag.answer("সিঙ্গাপুর যেতে খরচ কত", generate=False)
    by_n = {h["n"]: h for h in r["sources"]}
    assert "২,৬২,২৭০" in by_n[2]["text"] and "২,৬২,২৭০" in r["answer"].split("[2]")[0]


def test_no_over_payment_for_a_woman_where_no_cap_was_found():
    r = rag.answer("নারী কর্মী কাতার যেতে ৪ লাখ টাকা দিয়েছি, বেশি হয়েছে?", generate=False)
    assert r["compare"] is None and "নারী কর্মীর জন্য আলাদা সরকারি সীমা আমরা পাইনি" in r["answer"]


def test_section_22_is_the_contract_and_26_is_information():
    assert official.section("22")["title"] == "কর্মসংস্থান চুক্তি" and official.section("26")["title"] == "তথ্যের অধিকার"
    law = legal.LEGAL["R07"][0]
    assert "ধারা ২২" in law and "ধারা ২৬" in law and law.index("বেতন") < law.index("ধারা ২২")


def test_every_law_link_is_official_and_dated():
    laws = TestClient(app).get("/api/legal").json()["laws"]
    assert len(laws) == 53
    assert all(v["url"].startswith("https://bdlaws.minlaw.gov.bd/act-1131/section-") and v["checked_bn"] for v in laws.values())


def test_passages_do_not_contradict_the_official_fine():
    text = (config.ROOT / "data" / "knowledge" / "oema_2013.md").read_text(encoding="utf-8")
    assert "অন্যূন ১ (এক) লক্ষ টাকা" in official.section("31")["text"] and "কমপক্ষে এক লাখ টাকা" in text
