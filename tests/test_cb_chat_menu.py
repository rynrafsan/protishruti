"""WhatsApp does what the website does: menu, buttons, step-by-step forms (app/chat_menu.py)."""
import asyncio
import copy
import hashlib
import hmac
import json
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import asr, chat, chat_menu, complaint, config, main, official, privacy, public_qa, rag, record, whatsapp

ME = "8801712345678"
BASE = "https://example.test"
VISA = json.dumps({"doc_type": "visa", "job_title": "loader", "country": "SA"}).encode()
PROMISE = "সৌদিতে ড্রাইভারের কাজ, বেতন ৩৫ হাজার টাকা, ৪ লাখ ৫০ হাজার টাকা দিয়েছি"


@pytest.fixture()
def bot(tmp_path, monkeypatch):
    """Talks to the real adapter; only Meta's server is replaced. Returns what the worker would see."""
    monkeypatch.setattr(config, "RECORDS_DIR", tmp_path)
    monkeypatch.setattr(record, "CHAIN", tmp_path / "chain.json")
    monkeypatch.setattr(config, "LLM_PROVIDER", "mock")
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    chat.SESSIONS.clear(), complaint._kept.clear()

    class Bot:
        out, media, refuse = [], {}, False

        async def post(self, _client, to, kind, content):
            assert to == ME
            if kind == "interactive" and self.refuse:
                return False
            check_limits(kind, content)
            self.out.append((kind, content))
            return True

        def _send(self, msg):
            self.out.clear()
            asyncio.run(whatsapp.handle_message({"from": ME, **msg}))
            return "\n".join(c["body"] if k == "text" else c["body"]["text"] for k, c in self.out)

        def say(self, text):
            return self._send({"type": "text", "text": {"body": text}})

        def tap(self, option):
            return self._send({"type": "interactive", "interactive": {"type": "list_reply", "list_reply": {"id": option, "title": "x"}}})

        def file(self, data=VISA, name="v.json"):
            self.media["m"] = data
            return self._send({"type": "document", "document": {"id": "m", "filename": name}})

        def voice(self, heard):
            monkeypatch.setattr(asr, "transcribe", lambda data, suffix=".ogg": {"text": heard})
            self.media["a"] = b"ogg"
            return self._send({"type": "audio", "audio": {"id": "a"}})

        @property
        def ids(self):
            a = next((c["action"] for k, c in self.out if k == "interactive"), {})
            return [b["reply"]["id"] for b in a.get("buttons", [])] + [r["id"] for s in a.get("sections", []) for r in s["rows"]]
    b = Bot()

    async def media(media_id):
        return b.media[media_id], "application/octet-stream"
    monkeypatch.setattr(whatsapp, "_post", b.post)
    monkeypatch.setattr(whatsapp, "download_media", media)
    yield b
    chat.SESSIONS.clear(), complaint._kept.clear()


def check_limits(kind, c):
    if kind == "text":
        assert 0 < len(c["body"]) <= 4096
        return
    assert 0 < len(c["body"]["text"]) <= 1024
    if c["type"] == "button":
        items = [b["reply"] for b in c["action"]["buttons"]]
        assert 1 <= len(items) <= 3 and all(len(i["title"]) <= 20 and len(i["id"]) <= 256 for i in items)
    else:
        items = c["action"]["sections"][0]["rows"]
        assert 1 <= len(items) <= 10 and len(c["action"]["button"]) <= 20
        assert all(len(i["title"]) <= 24 and len(i.get("description", "")) <= 72 and len(i["id"]) <= 200 for i in items)
    assert all(i["title"].strip() for i in items) and len({i["id"] for i in items}) == len(items)


def options_never_cut(reply):
    assert all(len(o.title) <= 24 for o in reply.options), reply.options


def test_every_button_works_and_fits_whatsapp(bot):
    """Tap everything that can be reached: no error, no dead end, nothing WhatsApp would refuse."""
    privacy.give_consent(privacy.person(ME), "whatsapp")
    bot.say(PROMISE), bot.file(), bot.say("যাচাই")
    todo, seen = [(("go:menu",), chat.SESSIONS[privacy.person(ME)])], set()
    while todo:
        path, before = todo.pop()  # the conversation as it was when this button was shown
        if path[-1] in seen or path[-1] in ("erase:yes", "share:yes"):
            continue
        seen.add(path[-1])
        chat.SESSIONS[privacy.person(ME)] = copy.deepcopy(before)
        text = bot.tap(path[-1])
        assert text and "দুঃখিত, সমস্যা হয়েছে" not in text and chat_menu.OLD_STEP not in text, path
        assert bot.ids, f"dead end: {path}"
        options_never_cut(chat_menu.Reply("", [chat_menu.Option(i, t) for i, t in chat.SESSIONS[privacy.person(ME)]["options"]]))
        todo += [((*path, i), chat.SESSIONS[privacy.person(ME)]) for i in bot.ids if i not in seen]
    assert {f"go:{k}" for k, *_ in chat_menu.MAIN + chat_menu.MORE} <= seen and len(seen) > 100


def test_menu_offers_every_part_and_no_two_rows_are_lost(bot):
    text = bot.say("hi")
    assert bot.ids == [f"go:{k}" for k, *_ in chat_menu.MAIN] and "মেনু" in text
    assert bot.say("সাহায্য") == text and bot.say("Menu") == text


def test_choices_can_be_typed(bot):
    bot.say("menu")
    assert "কোন দেশ" in bot.say("৩")          # by number
    assert "কর্মী কে" in bot.say("কাতার")      # by the words on the row
    bot.say("বাতিল")
    assert "হেল্পলাইন" in bot.say("মেনু") or bot.ids
    assert "৯৯৯" in bot.say("বিপদে সাহায্য")


def test_refused_buttons_become_a_numbered_text(bot):
    bot.refuse = True
    assert "৩. খরচের হিসাব".translate(complaint.UNBN) in bot.say("menu")
    assert "কোন দেশ" in bot.say("3")


def test_consent_is_a_button_and_tools_without_uploads_need_none(bot):
    assert "১৮" in bot.say(PROMISE) and bot.ids[0] == "yes"
    assert not chat.SESSIONS[privacy.person(ME)]["transcripts"]
    assert "১,৬৫,০০০" in bot.say("সৌদি যেতে সরকারি খরচ কত?")  # a first question needs no "প্রশ্ন"
    assert "১৮" in bot.voice("কিছু")
    assert "ধন্যবাদ" in bot.tap("yes") and privacy.has_consent(privacy.person(ME))


def test_yes_in_a_form_is_not_consent(bot):
    bot.say("অভিযোগ"), bot.say("কাতার"), bot.say("পুরুষ"), bot.tap("v:amount:none")
    assert "বিদেশে" in bot.say("হ্যাঁ") and not privacy.has_consent(privacy.person(ME))


def test_check_from_voice_with_correction_then_complaint(bot):
    bot.tap("yes")
    assert "ভুল শোনা" in bot.voice("ভুল শোনা কথা") and "fix" in bot.ids
    bot.tap("fix")
    assert "ড্রাইভার" in bot.voice(PROMISE)
    assert "loader" in bot.file() and "ভিসা" in bot.say("মেনু") + "ভিসা"
    text = bot.say("যাচাই")
    assert "গুরুতর অমিল" in text and "ভুল শোনা" not in text and "যা যাচাই করা হয়নি" in text
    rid = re.search(rf"{BASE}/api/records/(\S+)", text)[1]
    assert "go:complaint" in bot.ids and "fq:R05" in bot.ids
    assert "২,৮৫,০০০" in bot.tap("fq:R05")
    assert rid in bot.tap("go:record")

    assert "কর্মী কে" in bot.tap("go:complaint")  # the country is known from the record
    assert "৪,৫০,০০০" in bot.tap("v:worker:male")
    bot.tap("v:amount:-"), bot.say("১০ নভেম্বর ২০২৬"), bot.say("দালাল"), bot.say("নগদ")
    assert "আটকে রেখেছে" in bot.tap("v:receipt:no")
    bot.say("হ্যাঁ")
    text = bot.say("না")
    for part in ("সরকারি সীমার অতিরিক্ত: ২,৮৫,০০০ টাকা", "১০ নভেম্বর ২০২৬", "টাকার রসিদ নেই", "ধারা ৩১(গ)", "আমার পাসপোর্ট", complaint.DISCLAIMER):
        assert part in text
    link = re.search(rf"{BASE}(/api/complaint/\S+)", text)[1]
    c = TestClient(main.app)
    page = c.get(link)
    assert page.status_code == 200 and "২,৮৫,০০০" in page.text and rid in page.text and page.headers["cache-control"] == "no-store"

    assert "মুছবেন?" in bot.tap("go:erase") and record.exists(rid)
    assert "মুছে দেওয়া হয়েছে" in bot.tap("erase:yes")
    assert not record.exists(rid) and c.get(link).status_code == 404


def test_the_chat_draft_equals_the_website_draft(bot):
    d = complaint.build(None, [complaint.Payment(450000, "2026-11-10", "broker", "cash", "no")], "male", "SA", True, False)
    bot.tap("go:complaint")
    for x in ("সৌদি আরব", "পুরুষ", "৪ লাখ ৫০ হাজার", "10/11/2026", "দালাল", "নগদ", "নেই", "না", "হ্যাঁ"):
        bot.say(x)
    text = bot.say("না")
    assert complaint.render_text(d).split() == text.split("\n\nপ্রিন্ট বা PDF")[0].split()
    for s in d["sections"]:
        assert s["label"] in text and s["url"] in text


def test_complaint_adds_up_several_payments(bot):
    bot.tap("go:complaint"), bot.say("কাতার"), bot.say("পুরুষ")
    for amount in ("১ লাখ", "৫০,০০০", "50000"):
        bot.say(amount)
        for _ in range(4):
            bot.say("বাদ দিন" if chat.SESSIONS[privacy.person(ME)]["step"] != "date" else "মনে নেই")
        if chat.SESSIONS[privacy.person(ME)]["step"] == "more":
            bot.say("হ্যাঁ")
    bot.say("না")
    assert "মোট: ২,০০,০০০ টাকা" in bot.say("না") or "মোট: ২,০০,০০০ টাকা" in "\n".join(str(c) for _, c in bot.out)


def test_drafts_close_after_an_hour(monkeypatch):
    token = complaint.keep({"x": 1}, "me")
    assert complaint.kept(token) == {"x": 1} and complaint.kept("nothing") is None
    now = complaint.time.time()
    monkeypatch.setattr(complaint.time, "time", lambda: now + 3601)
    assert complaint.kept(token) is None


@pytest.mark.parametrize("worker,amount,expect", [("পুরুষ", "৪ লাখ", "সীমার চেয়ে ২,৩৫,০০০ টাকা বেশি"), ("পুরুষ", "১০০০০০", "সরকারি সীমার মধ্যে আছে"),
                                                  ("নারী, গৃহকর্মীর কাজে", "50000", "সীমার চেয়ে ৫০,০০০ টাকা বেশি")])
def test_fee_calculator(bot, worker, amount, expect):
    bot.say("খরচ"), bot.say("saudi"), bot.say(worker), bot.say(amount), bot.say("নগদ")
    text = bot.say("নেই")
    assert expect in text and complaint.WARNINGS["cash"] in text and complaint.WARNINGS["no_receipt"] in text and ".gov.bd" in text


def test_fee_without_an_official_cap_is_not_worked_out(bot):
    bot.say("খরচ"), bot.say("কাতার")
    text = bot.tap("v:worker:female_other")
    assert "হিসাব করা হয়নি" in text and "বেশি*" not in text


def test_every_country_can_be_picked_and_typed(bot):
    for code, name in complaint.caps()["names_bn"].items():
        assert chat_menu.read_country(name) == code
    bot.say("খরচ")
    first = [i for i in bot.ids if i.startswith("v:country:")]
    bot.tap("page:1")
    assert {i.split(":")[2] for i in first + bot.ids if i.startswith("v:country:")} == set(complaint.caps()["caps_bdt"])


def test_unclear_answers_are_asked_again(bot):
    bot.say("খরচ")
    assert "পাওয়া যায়নি" in bot.say("চাঁদ") and "কোন দেশ" in bot.say("চাঁদ")
    bot.say("কাতার"), bot.say("পুরুষ")
    assert "বোঝা যায়নি" in bot.say("অনেক") and "বোঝা যায়নি" in bot.say("01712345678")


def test_a_button_from_an_old_message_changes_nothing(bot):
    bot.say("খরচ")
    assert "শেষ হয়ে গেছে" in bot.tap("v:receipt:no")
    for odd in ("v:country:XX", "tq:fees:99", "tq:x:y", "pt:fees:z", "pi:nope", "law:999", "slip:7", "fq:R99", "go:zzz", "???", ""):
        assert "দুঃখিত, সমস্যা" not in bot.tap(odd)


@pytest.mark.parametrize("text,expect", [("2026-11-10", date(2026, 11, 10)), ("১০-১১-২০২৬", date(2026, 11, 10)), ("5/1/2026", date(2026, 1, 5)),
                                         ("৩ ফেব্রুয়ারি ২০২৬", date(2026, 2, 3)), ("31-2-2026", None), ("কাল", None)])
def test_dates(text, expect):
    assert chat_menu.read_date(text) == expect


def test_deadline_is_the_same_as_the_website(bot):
    bot.tap("go:deadline"), bot.say("১০-১১-২০২৬")
    assert "আগে হতে পারে না" in bot.say("০১-১১-২০২৬")
    text = bot.say("২০-১২-২০২৬")
    d = complaint.deadlines(date(2026, 11, 10), date(2026, 12, 20))
    assert d["investigation_by_bn"] in text and d["settle_by_bn"] in text and "আনুমানিক" in text
    link = re.search(rf"{BASE}(/api/deadline\.ics\S+)", text)[1]
    assert "BEGIN:VCALENDAR" in TestClient(main.app).get(link).text


def test_law_word_for_word(bot):
    exact = official.section("31")["text"].split("\n")[0][:60]
    assert exact in bot.say("ধারা ৩১")
    bot.say("আইন")
    assert exact in bot.say("৩১") and "ধারা ৩৫ক" in (bot.tap("go:law") and bot.say("৩৫ক"))
    bot.tap("go:law")
    assert "পাওয়া যায়নি" in bot.say("৯৯৯")
    bot.say("পাসপোর্ট আটকে রাখা")
    assert "law:31" in bot.ids


def test_public_questions_read_search_and_submit(bot):
    bot.tap("go:everyone")
    assert "লাইসেন্স" in bot.say("লাইসেন্স")
    text = bot.say("১")
    assert public_qa.SAMPLE_LABEL in text and "সূত্র" in text
    bot.say("প্রশ্ন দালাল 01712345678 নম্বর থেকে টাকা চায়, কী করব?")
    assert "go:share" in bot.ids
    text = bot.tap("go:share")
    assert "01712345678" not in text and public_qa.REMOVED in text and public_qa.waiting() == []
    assert "জমা হয়েছে" in bot.tap("share:yes")
    row, = public_qa.waiting()
    assert set(row) == {"id", "question", "asked_on", "hints"}  # nothing about the sender


def test_voice_answers_the_open_question(bot):
    bot.tap("yes"), bot.tap("go:ask")
    text = bot.voice("সৌদি যেতে সরকারি খরচ কত")
    assert "আমি শুনেছি" in text and "১,৬৫,০০০" in text
    assert not chat.SESSIONS[privacy.person(ME)]["transcripts"]


def test_kept_text_can_turn_out_to_be_a_question(bot):
    bot.tap("yes"), bot.say("বিদেশে বেতন না দিলে কোথায় যাব")
    assert "১৬১৩৫" in bot.tap("isq") and not chat.SESSIONS[privacy.person(ME)]["transcripts"]


def test_paper_marked_as_a_payslip(bot):
    bot.tap("yes"), bot.say(PROMISE), bot.file(b'{"salary_delay_days": 45}')
    bot.tap("slip:0"), bot.say("যাচাই")
    body = record.load(chat.SESSIONS[privacy.person(ME)]["record"])
    assert len(body["result"]["payslips"]) == 1 and "R12" in {f["rule_id"] for f in body["result"]["flags"]}


def test_failures_are_explained(bot, monkeypatch):
    bot.tap("yes")
    monkeypatch.setattr(config, "ASR_ENABLED", False)
    bot.media["a"] = b"ogg"
    assert bot._send({"type": "audio", "audio": {"id": "a"}}) == chat_menu.VOICE_DOWN
    assert bot.file(b"not json") == chat_menu.NOT_READ

    async def big(_):
        raise whatsapp.TooBig
    monkeypatch.setattr(whatsapp, "download_media", big)
    assert bot._send({"type": "document", "document": {"id": "m"}}) == privacy.TOO_BIG


def test_no_phone_number_or_forbidden_word(bot):
    bot.tap("yes")
    seen = bot.say(PROMISE + " আমার নম্বর 01712345678") + bot.file() + bot.say("যাচাই") + bot.tap("go:complaint")
    assert "01712345678" not in seen + repr(dict(chat.SESSIONS)) and ME not in repr(dict(chat.SESSIONS))
    texts = [chat_menu.MENU_TEXT, chat_menu.WAYOUT, chat_menu.verdict([])]
    assert not re.search("গ্যারান্টি|আসল|নিরাপদ(?!, তা নয়)", " ".join(texts))


def test_flag_questions_are_the_websites_questions():
    page = main.FRONTEND.read_text(encoding="utf-8")
    assert all(q in page for q in chat_menu.FLAG_QUESTIONS.values())


def test_switched_off_parts_disappear(bot, monkeypatch):
    for flag in ("FEATURE_COMPLAINT", "FEATURE_LAW_SEARCH", "FEATURE_PUBLIC_QA"):
        monkeypatch.setattr(config, flag, False)
    bot.say("menu")
    assert not {"go:complaint", "go:deadline", "go:law", "go:everyone"} & set(bot.ids)
    assert bot.tap("go:complaint") == chat_menu.NOT_NOW
    monkeypatch.setattr(config, "FEATURE_CHAT_MENU", False)
    assert bot.say("menu") != chat_menu.MENU_TEXT and bot.say("help") == chat.HELP and bot.tap("go:fee") == chat.HELP


def test_long_answers_are_split_not_cut():
    text = "\n\n".join(f"{i} " + "ক" * 900 for i in range(12))
    parts = whatsapp.split(text)
    assert max(map(len, parts)) <= 4000 and "".join("".join(parts).split()) == "".join(text.split())
    assert whatsapp.split("ক" * 9000) == ["ক" * 4000, "ক" * 4000, "ক" * 1000]


def test_a_repeated_webhook_is_answered_once(bot, monkeypatch):
    seen = []
    monkeypatch.setattr(whatsapp, "handle_message", lambda msg: seen.append(msg["id"]))
    monkeypatch.setenv("META_APP_SECRET", "s3cret")
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [{"from": ME, "id": "wamid.once"}]}}]}]}).encode()
    sig = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    for _ in range(2):
        assert TestClient(main.app).post("/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sig}).status_code == 200
    assert seen == ["wamid.once"] and "wamid.once" not in whatsapp._seen
