"""Wrong results the Android app would have shown to workers. One block per numbered fix."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import config, docreader, llm, main, record, rules
from app.extract import heuristic_extract
from app.schema import Money, Promise

client = TestClient(main.app, raise_server_exceptions=False)
PASSPORT, NID, PHONE = "A01234567", "1234567890123", "01712345678"


@pytest.fixture(autouse=True)
def records_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(record, "CHAIN", tmp_path / "chain.json")
    return tmp_path


def ids(flags):
    return {f["rule_id"] if isinstance(f, dict) else f.rule_id for f in flags}


def voice(**kw):
    return Promise(**{"source": "voice_note", "job_title": "factory worker", "country": "SA",
                      "monthly_salary": Money(amount=35000, currency="BDT"), "agency_license_no": "RL-9001", **kw})


def doc(source="contract", **kw):
    return Promise(source=source, **kw)


def check(documents=(), payslips=(), transcript="সৌদিতে ফ্যাক্টরির কাজ, বেতন ৩৫ হাজার টাকা। লাইসেন্স RL-9001।"):
    files = [("documents", d) for d in documents] + [("payslips", d) for d in payslips]
    r = client.post("/api/check", data={"transcript": transcript}, files=files or None)
    assert r.status_code == 200, r.text
    return r.json()


def as_json(name, **fields):
    return name, json.dumps(fields).encode(), "application/json"


# 1. Unreadable or "other" documents are not contracts ------------------------------------
@pytest.mark.parametrize("name,mime", [("contract.pdf", "application/pdf"), ("scan.pdf", "application/pdf"),
                                       ("photo.jpg", "image/jpeg")])
@pytest.mark.parametrize("provider", ["mock", "groq"])
def test_unreadable_document_does_not_hide_r07(name, mime, provider, monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", provider)
    d = check([(name, b"%PDF-1.4 not an image", mime)])
    assert "R07" in ids(d["flags"])
    assert any(x.startswith("Unreadable on") for x in d["not_checked"])


def test_other_document_type_does_not_hide_r07(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(docreader, "shrink_image", lambda data, mime: (data, mime))
    monkeypatch.setattr(llm, "call", lambda *a, **k: {"doc_type": "other", "employer_name": "Al Noor"})
    assert "R07" in ids(check([("x.jpg", b"img", "image/jpeg")])["flags"])
    assert "R07" in ids(check([as_json("x.json", doc_type="other")])["flags"])


def test_readable_contract_still_counts():
    assert "R07" not in ids(check([as_json("c.json", source="contract", job_title="factory worker")])["flags"])


# 2. Compound and spoken amounts ------------------------------------------------------------
@pytest.mark.parametrize("said,amount", [
    ("৪ লাখ ৫০ হাজার", 450_000), ("সাড়ে চার লাখ", 450_000), ("সাড়ে ৪ লাখ", 450_000), ("দেড় লাখ", 150_000),
    ("আড়াই লাখ", 250_000), ("সোয়া তিন লাখ", 325_000), ("পৌনে চার লাখ", 375_000), ("চার লাখ বিশ হাজার", 420_000),
    ("৪ লক্ষ", 400_000), ("৪.৫ লাখ", 450_000), ("৪,৫০,০০০", 450_000), ("4 lakh 50 hajar", 450_000)])
def test_paid_amounts(said, amount):
    assert heuristic_extract(f"আমি মোট {said} টাকা দিয়েছি").total_fees_bdt() == amount
    assert heuristic_extract(f"খরচ {said} টাকা").total_fees_bdt() == amount


def test_compound_salary_is_not_counted_as_a_fee():
    p = heuristic_extract("৪ লাখ টাকা দিয়েছি, বেতন সাড়ে পঁয়ত্রিশ হাজার টাকা")
    assert p.monthly_salary.amount == 35_500 and p.total_fees_bdt() == 400_000


# 3. Salary currency --------------------------------------------------------------------------
@pytest.mark.parametrize("text,amount,cur", [
    ("সৌদিতে কাজ, বেতন ১৫০০ রিয়াল", 1500, "SAR"), ("কাতারে কাজ, বেতন ১৫০০ রিয়াল", 1500, "QAR"),
    ("ওমানে কাজ, বেতন ১৫০ ওমানি রিয়াল", 150, "OMR"), ("মালয়েশিয়ায় বেতন ২ হাজার রিঙ্গিত", 2000, "MYR"),
    ("দুবাইতে বেতন ১২০০ দিরহাম", 1200, "AED"), ("কুয়েতে বেতন ১২০ দিনার", 120, "KWD"),
    ("জর্ডানে বেতন ২৫০ দিনার", 250, "JOD"), ("Saudi job, salary 1500 riyal", 1500, "SAR"),
    ("Saudi job, salary SAR 1500", 1500, "SAR"), ("সৌদিতে বেতন ৩৫ হাজার টাকা", 35000, "BDT"),
    ("সৌদিতে বেতন ৩৫ হাজার", 35000, "BDT"), ("বেতন ১৫০০ রিয়াল", 1500, None), ("সৌদিতে বেতন ১৫০০", 1500, None)])
def test_salary_currency(text, amount, cur):
    assert heuristic_extract(text).monthly_salary == Money(amount=amount, currency=cur)


def test_typed_riyal_salary_reaches_r04():
    d = check([as_json("c.json", source="contract", monthly_salary={"amount": 900, "currency": "SAR"})],
              transcript="সৌদিতে ফ্যাক্টরির কাজ, বেতন ১৫০০ রিয়াল")
    assert "R04" in ids(d["flags"])


# 4. Every document is compared -----------------------------------------------------------------
def test_job_and_salary_compare_all_documents():
    first = doc("visa", job_title="factory worker", monthly_salary=Money(amount=1200, currency="SAR"))
    second = doc(job_title="cleaner", monthly_salary=Money(amount=700, currency="SAR"))
    for docs in ([first, second], [second, first]):
        flags = {f.rule_id: f for f in rules.run_rules(voice(), docs)}
        assert flags["R01"].found == "cleaner" and "contract" in flags["R01"].source
        assert flags["R04"].found.startswith("700 SAR") and "contract" in flags["R04"].source


def test_same_mismatch_on_two_documents_is_one_flag():
    flags = rules.run_rules(voice(), [doc("visa", job_title="cleaner"), doc(job_title="cleaner")])
    assert [f.rule_id for f in flags].count("R01") == 1


# 5. Currency without a rate ----------------------------------------------------------------------
def test_unknown_rate():
    p = voice(country="JO", monthly_salary=Money(amount=300, currency="JOD"))
    low = doc(monthly_salary=Money(amount=200, currency="jod"))
    assert "R04" in ids(rules.run_rules(p, [low]))                      # same currency: no rate needed
    assert not [x for x in rules.not_checked(p, [low]) if "Salary" in x]
    slip = Promise(source="payslip", monthly_salary=Money(amount=150, currency="JOD"))
    assert "R10" in ids(rules.run_rules(p, [low], [slip]))
    taka = voice(monthly_salary=Money(amount=35000, currency="BDT"))
    assert "R04" not in ids(rules.run_rules(taka, [low]))
    assert any("Salary" in x and "JOD" in x for x in rules.not_checked(taka, [low]))
    assert any("Salary" in x and "payslip" in x for x in rules.not_checked(taka, [], [slip]))
    unknown = voice(monthly_salary=Money(amount=1500, currency=None))
    assert any("Salary" in x for x in rules.not_checked(unknown, [low]))


# 6. Unreadable payslips ------------------------------------------------------------------------------
def test_unreadable_payslip_is_listed():
    d = check(payslips=[("slip.jpg", b"not an image", "image/jpeg")])
    assert any(x.startswith("Unreadable on payslip") for x in d["not_checked"])


# 7. Agency list ---------------------------------------------------------------------------------------
def test_licence_spellings_match():
    for lic in ("RL-9002", "RL 9002", "9002", "rl9002", "RL-০৯০০২", "RL No. 9002"):
        f, = rules.r06_agency(voice(agency_license_no=lic), [])
        assert f.severity == "critical" and "not active" in f.title_en, lic


def test_sample_list_cannot_fail_a_licence():
    p = voice(agency_license_no="RL-1234")
    f, = rules.r06_agency(p, [])
    assert f.severity != "critical" and "could not be checked" in f.title_en
    assert any("RL-1234" in x for x in rules.not_checked(p, []))


def test_real_list_still_reports_an_unknown_licence(tmp_path):
    f, = rules.r06_agency(voice(agency_license_no="RL-1234"), [], agencies={"RL-0001": {"status": "Active"}})
    assert f.severity == "critical"


def test_agency_csv_setting_is_used(tmp_path, monkeypatch):
    path = tmp_path / "real.csv"
    path.write_text("license_no,name,status,valid_until\nRL-0077,X,Active,\n", encoding="utf-8")
    monkeypatch.setattr(config, "AGENCY_CSV", str(path))
    agencies, sample = rules.configured_agencies()
    assert "RL-0077" in agencies and sample is False
    monkeypatch.setattr(config, "AGENCY_CSV", str(tmp_path / "missing.csv"))
    assert rules.configured_agencies()[1] is True  # a missing file never turns into "not found" flags
    monkeypatch.setattr(config, "AGENCY_CSV", "data/agencies_sample.csv")
    assert rules.configured_agencies()[1] is True


# 8. Masking ----------------------------------------------------------------------------------------------
def test_ids_in_documents_are_masked_everywhere(records_dir, caplog):
    caplog.set_level(logging.INFO)
    secret = f"{PASSPORT} {NID} {PHONE}"
    fields = dict(employer_name=f"Al Noor {PASSPORT}", job_title="cleaner",
                  evidence=[{"field": "employer_name", "span": secret}], unreadable_fields=[secret])
    d = check([as_json(f"visa {PASSPORT}.json", source="visa", **fields)],
              [as_json("slip.json", deductions_reason=secret, monthly_salary={"amount": 1, "currency": "SAR"}),
               (f"{NID}.jpg", b"x", "image/jpeg")],
              transcript=f"সৌদিতে ফ্যাক্টরির কাজ, কোম্পানি Karim {PHONE}")
    page = client.get(f"/api/records/{d['record_id']}").text
    stored = "".join(f.read_text(encoding="utf-8") for f in records_dir.glob("*.json"))
    for s in (PASSPORT, NID, PHONE):
        assert s not in json.dumps(d, ensure_ascii=False) and s not in stored and s not in page
        assert s not in caplog.text


def test_promise_json_is_masked():
    r = client.post("/api/check", data={"promise_json": json.dumps({"employer_name": f"X {PASSPORT}"})})
    assert r.status_code == 200 and PASSPORT not in r.text


def test_transcripts_are_not_logged(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(main.asr, "transcribe", lambda data, suffix=".ogg": {"text": f"দালাল করিম {PHONE}"})
    assert client.post("/api/transcribe", files={"audio": ("a.m4a", b"x")}).json()["text"] == "দালাল করিম [PHONE]"
    assert client.post("/api/check", files={"audio": ("a.m4a", b"x")}).status_code == 200
    assert PHONE not in caplog.text and "করিম" not in caplog.text


# 9. Damaged records -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("damage", ["missing", "garbage", "no_hash", "chain"])
def test_damaged_record_is_reported_not_fatal(damage, records_dir):
    rid = check()["record_id"]
    assert client.get("/health").json()["chain_valid"] is True
    f = records_dir / f"{rid}.json"
    if damage == "missing":
        f.unlink()
    else:
        (records_dir / "chain.json" if damage == "chain" else f).write_text("{}" if damage == "no_hash" else "{oops")
    for url in ("/health", "/api/public-config"):
        r = client.get(url)
        assert r.status_code == 200 and r.json()["chain_valid"] is False
    if damage != "chain":
        assert client.get(f"/api/records/{rid}").status_code == 404
    check()  # later checks still work, and do not hide the damage
    assert client.get("/health").json()["chain_valid"] is False


def test_chain_file_is_not_a_record():
    check()
    assert client.get("/api/records/chain").status_code == 404
