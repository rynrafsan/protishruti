"""The chat menu: everything the website offers, step by step in a conversation (FEATURE_CHAT_MENU).

Sits on top of app/chat.py and knows no messaging app: a Reply is text plus up to 10 choices, and the channel
draws them as buttons or a list. Every choice can also be typed, by its number or its words.
Amounts, sections and dates come from the same functions as the website; nothing is worked out here.
"""
from __future__ import annotations

import os
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

from . import asr, calm, chat, complaint, config, freshness, law_search, official, privacy, public_qa, rag, record
from .redact import redact

BN = official.BN
TITLE_MAX, DESC_MAX, MAX_OPTIONS, PAGE = 24, 72, 10, 8  # WhatsApp's limits for a list


class Option(NamedTuple):
    id: str
    title: str
    desc: str = ""


class Reply(str):
    """The text of an answer, with the choices to show under it."""
    options: tuple[Option, ...]

    def __new__(cls, text: str, options=()):
        r = super().__new__(cls, text)
        r.options = tuple(options)[:MAX_OPTIONS]
        return r


MENU_OPT = Option("go:menu", "মেনু")
RUN = Option("go:run", "যাচাই করুন")
NOT_NOW = "এই সুবিধাটি এখন বন্ধ আছে।"
OLD_STEP = "এই ধাপটি শেষ হয়ে গেছে। নিচের মেনু থেকে আবার শুরু করুন।"
VOICE_DOWN = "এখন ভয়েস শুনে লেখা যাচ্ছে না। কথাটা লিখে দিন, বা একটু পরে আবার চেষ্টা করুন।"
NOT_HEARD = "ভয়েস নোটে কোনো কথা বোঝা যায়নি। কাছে ধরে আবার বলুন, বা লিখে দিন।"
NOT_READ = ("কাগজটি পড়া গেল না। আলোতে, সোজা করে, পুরো পাতার ছবি (JPG বা PNG) আবার পাঠান। PDF এখনো পড়া যায় না।")
MENU_TEXT = ("প্রতিশ্রুতি (প্রোটোটাইপ)। ওয়েবসাইটের কাজগুলো এখানেই করা যায়। নিচ থেকে বেছে নিন, বা সরাসরি লিখুন।\n\n"
             "• দালাল কী বলেছে তা ভয়েসে বা লিখে পাঠান, কাগজের ছবি দিন, তারপর 'যাচাই' লিখুন।\n"
             "• প্রশ্ন থাকলে লিখুন: প্রশ্ন সৌদি যেতে সরকারি খরচ কত?\n"
             "• যেকোনো সময় 'মেনু' লিখলে এই তালিকা আসবে, 'বাতিল' লিখলে ধাপ বন্ধ হবে।\n"
             "• নিজের তথ্য মুছতে 'মুছুন' লিখুন।\n\n"
             "শুধু নমুনা (SPECIMEN) কাগজ ব্যবহার করুন। জরুরি হলে ১৬১৩৫।")
WAYOUT = """জীবন বা নিরাপত্তা ঝুঁকিতে? দেশে এখনই ৯৯৯ নম্বরে ফোন করুন। বিদেশে নিকটস্থ বাংলাদেশ দূতাবাসে যোগাযোগ করুন।

*দেশে আছেন*
১. আর টাকা দেবেন না। রসিদ, ভয়েস নোট, ভিসার ছবি আর রেকর্ড রাখুন।
২. প্রবাসবন্ধু কল সেন্টার: 16135 (টোল ফ্রি, ২৪ ঘণ্টা)।
৩. বিএমইটি বা জেলার জনশক্তি অফিসে (DEMO) অভিযোগ করুন। সালিশে টাকা ফেরত বা ক্ষতিপূরণ পাওয়া যেতে পারে।
৪. বিনা খরচে আইনি সহায়তা, লিগ্যাল এইড: 16699।

*বিদেশে আছেন*
১. পাসপোর্ট, ভিসা, চুক্তি আর বেতনের স্লিপের ছবি নিজের ফোনে আর পরিবারের কাছে রাখুন।
২. প্রবাসবন্ধু: +8809610102030।
৩. বাংলাদেশ দূতাবাসের শ্রম কল্যাণ উইং-এ যান।
৪. এজেন্সির দোষে ফিরতে হলে খরচ এজেন্সির (ধারা ২৯)। ফিরে এসে বিএমইটি-তে অভিযোগ করুন।

সৎভাবে বলি: সালিশে সাধারণত অন্তত চার মাস লাগে, আর ক্ষতিপূরণ অনেক সময় দাবির চেয়ে কম হয়। তাই শুরু থেকেই প্রমাণ রাখুন।"""


# ---------------------------------------------------------------- small helpers
def bn(n) -> str:
    return str(n).translate(BN)


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split()).strip("।.!?'\"“” ").lower()


def _digits(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(complaint.UNBN)


def _link(path: str) -> str:
    base = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    return f"{base}{path}" if base else ""


def _official(note: dict | None) -> list[str]:
    if not note:
        return []
    return [t for t in (note["change_bn"], note["stale_bn"]) if t] + ([f"সর্বশেষ যাচাই: {note['checked_bn']}"] if note["checked_bn"] else [])


def _numbered(items: list[str], start: int = 1) -> str:
    return "\n".join(f"{bn(i)}. {t}" for i, t in enumerate(items, start))


def _cut(text: str, n: int = DESC_MAX) -> str:
    return text if len(text) <= n else text[:n - 1] + "…"


def _stop(user: str) -> None:
    """Leave the current step; the promise and papers collected so far stay."""
    s = chat.session(user)
    s.update(flow=None, step=None, data={})


def _start(user: str, flow: str, step: str, **data) -> None:
    chat.session(user).update(flow=flow, step=step, data=data)


# ---------------------------------------------------------------- the menu
def _on(name: str) -> bool:
    flag = {"complaint": "FEATURE_COMPLAINT", "demo": "FEATURE_COMPLAINT", "deadline": "FEATURE_COMPLAINT", "law": "FEATURE_LAW_SEARCH",
            "everyone": "FEATURE_PUBLIC_QA", "share": "FEATURE_PUBLIC_QA", "links": "FEATURE_CHECK_LINKS", "status": "FEATURE_UPDATE_NOTICE"}.get(name)
    if name == "app":
        return bool(_app_link())
    return flag is None or getattr(config, flag)


MAIN = [("check", "প্রতিশ্রুতি যাচাই", "দালালের কথা আর কাগজ মিলিয়ে দেখুন"), ("ask", "অধিকার নিয়ে প্রশ্ন", "লিখে বা বলে জিজ্ঞেস করুন"),
        ("fee", "খরচের হিসাব", "সরকারি সীমার চেয়ে বেশি নিয়েছে কি না"), ("complaint", "অভিযোগের খসড়া", "প্রশ্নের উত্তর দিন, খসড়া তৈরি হবে"),
        ("deadline", "অভিযোগের সময়সীমা", "তদন্ত আর নিষ্পত্তির শেষ দিন"), ("law", "আইনের ধারা", "২০১৩ সালের আইনের হুবহু লেখা"),
        ("everyone", "সবার প্রশ্ন", "অন্যরা যা জানতে চেয়েছেন"), ("help", "বিপদে সাহায্য", "হেল্পলাইন আর কী করবেন"),
        ("links", "সরকারি ভিসার পাতা", "বিদেশি সরকারের নিজের পাতা"), ("more", "আরও", "আমার রেকর্ড, গোপনীয়তা, অ্যাপ")]
MORE = [("record", "আমার শেষ রেকর্ড", "খুলুন বা প্রিন্ট করুন"), ("erase", "আমার তথ্য মুছুন", "সব রেকর্ড আর অসমাপ্ত যাচাই"),
        ("demo", "নমুনা অভিযোগ", "বানানো তথ্যে একটি খসড়া"), ("status", "সরকারি পাতার যাচাই", "আইন আর খরচ শেষ কবে মেলানো হয়েছে"),
        ("privacy", "আপনার তথ্য", "আমরা কী নিই, কে পায়"), ("app", "অ্যাপ নামান", "অ্যান্ড্রয়েড ফোনের জন্য"), ("menu", "মূল মেনু", "")]

# A whole message with one of these words opens that part; also in the middle of a step.
WORDS = {"run": "check যাচাই jachai", "menu": "help সাহায্য hi hello menu মেনু start শুরু হাই হ্যালো shahajjo sahajjo",
         "fee": "fee fees খরচ হিসাব khoroch", "complaint": "complaint অভিযোগ খসড়া ovijog",
         "deadline": "deadline সময়সীমা তারিখ", "law": "law আইন ধারা ain", "links": "links লিংক", "record": "record রেকর্ড",
         "status": "status", "privacy": "privacy গোপনীয়তা", "app": "app অ্যাপ", "help": "helpline হেল্পলাইন বিপদ sos",
         "everyone": "questions", "cancel": "cancel বাতিল batil"}
COMMANDS = {_norm(w): go for go, ws in WORDS.items() for w in ws.split()} | {_norm("সবার প্রশ্ন"): "everyone", _norm("অভিযোগের খসড়া"): "complaint"}


def _options(rows) -> list[Option]:
    return [Option(f"go:{k}", t, d) for k, t, d in rows if _on(k)]


def menu(user: str, before: str = "") -> Reply:
    _stop(user)
    return Reply(f"{before}\n\n{MENU_TEXT}" if before else MENU_TEXT, _options(MAIN))


def consent() -> Reply:
    return Reply(chat.CONSENT, [Option("yes", "রাজি"), Option("go:menu", "মেনু দেখুন")])


def _app_link() -> str:
    from . import main
    app = main.app_download()
    if not app:
        return ""
    return app["url"] if app["url"].startswith("https://") else _link(app["url"])


def go(user: str, name: str) -> Reply:
    """Open one part of the menu."""
    if name not in PARTS:
        return menu(user)
    if not _on(name):
        return Reply(NOT_NOW, [MENU_OPT])
    _stop(user)
    return PARTS[name](user)


# ---------------------------------------------------------------- the check
def start_check(user: str) -> Reply:
    if not chat.may_upload(user):
        return consent()
    s = chat.session(user)
    have = f"\n\nএখন পর্যন্ত: {bn(len(s['transcripts']))}টি কথা, {bn(len(s['docs']))}টি কাগজ।" if s["transcripts"] or s["docs"] else ""
    return Reply("১) দালাল কী কাজ, কোন দেশ, কত বেতন বলেছে আর কত টাকা নিয়েছে, তা ভয়েসে বা লিখে পাঠান।\n"
                 "২) ভিসা, চুক্তি, ডিমান্ড লেটার বা বেতনের স্লিপের ছবি পাঠান (শুধু নমুনা কাগজ)।\n"
                 "৩) শেষ হলে 'যাচাই' লিখুন।" + have, [RUN, MENU_OPT] if s["transcripts"] else [MENU_OPT])


def run(user: str) -> Reply:
    before = chat.session(user).get("record")
    text = chat.run_check(user)
    rid = chat.session(user).get("record")
    body = record.load(rid) if rid and rid != before else None
    if not body:
        return Reply(text, [MENU_OPT])
    res = body["result"]
    opts = [Option("go:complaint", "অভিযোগের খসড়া")] if config.FEATURE_COMPLAINT else []
    asked = {}
    for f in res["flags"]:  # one tap asks about that warning, as on the website
        q = flag_question(f["rule_id"], res["promise"])
        if q and q not in asked.values() and len(asked) < 5:
            asked[f["rule_id"]] = q
    opts += [Option(f"fq:{r}", f"প্রশ্ন {bn(i)}", _cut(q)) for i, (r, q) in enumerate(asked.items(), 1)]
    opts += [Option("go:check", "আরেকটি যাচাই"), Option("go:erase", "আমার তথ্য মুছুন"), MENU_OPT]
    return Reply(f"*{verdict(res['flags'])}*\n\n{text}", opts)


def verdict(flags: list[dict]) -> str:
    n = {k: sum(f["severity"] == k for f in flags) for k in ("critical", "warning")}
    if n["critical"]:
        return f"{bn(n['critical'])}টি গুরুতর অমিল পাওয়া গেছে। টাকা দেওয়ার আগে পরিষ্কার করে নিন।"
    if n["warning"]:
        return f"{bn(n['warning'])}টি বিষয়ে সতর্ক থাকুন"
    return "দেখানো কাগজে অমিল পাওয়া যায়নি। এর মানে চাকরিটি নিরাপদ, তা নয়।"


FLAG_QUESTIONS = {  # the same words as askForFlag() on the website
    "R01": "ভিসায় লেখা কাজ আর দালালের কথা না মিললে কী করব?", "R02": "ভিসায় লেখা কাজ আর দালালের কথা না মিললে কী করব?",
    "R03": "নিয়োগকর্তার নাম ভিসা আর চুক্তিতে আলাদা হলে কী করব?", "R04": "দালাল যে বেতন বলেছিল চুক্তিতে তার চেয়ে কম, কী করব?",
    "R05": "সরকারি খরচের চেয়ে বেশি টাকা নিলে কী করব?", "R06": "এজেন্সির লাইসেন্স কীভাবে যাচাই করব?",
    "R07": "চুক্তিপত্র পাওয়া কি আমার অধিকার?", "R08": "মানবপাচার থেকে কীভাবে সাবধান থাকব?",
    "R10": "দালাল বেতন বলেছিল বেশি, কিন্তু এখন কম দেয়, কী করব?", "R11": "বিদেশে বেতন থেকে অনেক টাকা কেটে নিলে কোথায় যাব?",
    "R12": "বিদেশে বেতন না দিলে কোথায় যাব?"}


def flag_question(rule: str, promise: dict) -> str:
    if rule == "R05":
        name = complaint.caps()["names_bn"].get(promise.get("country") or "")
        paid = sum(f.get("amount_bdt") or 0 for f in promise.get("fees_paid") or [])
        if name and paid:
            return f"{name} যেতে {complaint.money(paid)} টাকা দিয়েছি, বেশি হয়েছে?"
    return FLAG_QUESTIONS.get(rule, "")


KEPT = [RUN, Option("isq", "এটা একটা প্রশ্ন"), Option("fix", "ভুল, আবার দেব")]


def after_promise(user: str, reply: str, heard: str = "") -> Reply:
    s = chat.session(user)
    if heard:
        papers = "" if s["docs"] else "কাগজ থাকলে ছবি পাঠান। "
        return Reply(f"আমি শুনেছি:\n“{redact(heard)}”\n\nঠিক থাকলে {papers}তারপর 'যাচাই' দিন। ভুল থাকলে নিচের বোতাম চেপে আবার বলুন বা লিখুন।", KEPT)
    return Reply(reply, KEPT if s["transcripts"] else [MENU_OPT])


PAPER_BN = {"visa": "ভিসা", "contract": "চুক্তিপত্র", "demand_letter": "ডিমান্ড লেটার", "payslip": "বেতনের স্লিপ"}


def after_file(user: str, reply: str, count_before: int) -> Reply:
    _stop(user)
    s = chat.session(user)
    if len(s["docs"]) == count_before:
        return Reply(reply, [MENU_OPT])
    d = s["docs"][-1]
    seen = [("কাজ", d.job_title), ("ভিসার ধরন", d.visa_category), ("নিয়োগকর্তা", d.employer_name),
            ("বেতন", d.monthly_salary.amount and f"{complaint.money(d.monthly_salary.amount)} {d.monthly_salary.currency or ''}".strip()),
            ("ভিসার মেয়াদ", d.visa_expiry)]
    read = [f"{k}: {redact(str(v))}" for k, v in seen if v]
    text = f"কাগজ পাওয়া গেছে ({PAPER_BN.get(d.source, 'ধরন বোঝা যায়নি')})।\n" + (
        "যা পড়া গেছে:\n" + "\n".join(read) if read else "এই কাগজ থেকে তেমন কিছু পড়া যায়নি। পারলে আরও পরিষ্কার ছবি দিন।")
    text += "\n\n" + ("আরও কাগজ থাকলে পাঠান, না হলে 'যাচাই' দিন।" if s["transcripts"] else "এখন দালাল কী বলেছে তা ভয়েসে বা লিখে পাঠান।")
    slip = [Option(f"slip:{len(s['docs']) - 1}", "এটা বেতনের স্লিপ")] if d.source != "payslip" else []
    return Reply(text, ([RUN] if s["transcripts"] else []) + slip + [MENU_OPT])


# ---------------------------------------------------------------- rights questions
def start_ask(user: str) -> Reply:
    _start(user, "ask", "question")
    return Reply("আপনার প্রশ্নটি লিখুন, বা ভয়েসে বলুন। বাংলা, Banglish বা English চলবে।\nঅথবা একটি বিষয় বেছে নিন।",
                 [Option(f"tp:{k}", label) for k, label, _ in rag.TOPICS] + [MENU_OPT])


def topic(user: str, key: str) -> Reply:
    found = next((t for t in rag.TOPICS if t[0] == key), None)
    if not found:
        return start_ask(user)
    _start(user, "ask", "question")
    return Reply(f"*{found[1]}*\n{_numbered(found[2])}\n\nএকটি বেছে নিন, বা নিজের প্রশ্ন লিখুন।",
                 [Option(f"tq:{key}:{i}", f"প্রশ্ন {bn(i + 1)}", _cut(q)) for i, q in enumerate(found[2])] + [Option("go:ask", "অন্য বিষয়"), MENU_OPT])


def ask(user: str, question: str) -> Reply:
    q = redact(question.strip())
    if not q:
        return start_ask(user)
    if len(q) > 500:
        return Reply("প্রশ্নটি বেশি বড়। ছোট করে আবার লিখুন।", [MENU_OPT])
    _stop(user)
    res = rag.answer(q)
    chat.session(user)["last_q"] = q
    opts = [Option(f"law:{c['section']}", f"ধারা {c['section_bn']}", _cut(c["title"])) for c in res["law"][:2] if res["mode"] != "law"]
    ids = {x: f"tq:{t}:{i}" for t, _, qs in rag.TOPICS for i, x in enumerate(qs)}
    opts += [Option(ids[r], "আরও জানুন", _cut(r)) for r in res["related"][:3] if r in ids]
    opts.append(Option("go:ask", "আরেকটি প্রশ্ন"))
    if config.FEATURE_COMPLAINT:
        opts.append(Option("go:complaint", "অভিযোগের খসড়া"))
    if config.FEATURE_PUBLIC_QA and not calm.only_insult(q):
        opts.append(Option("go:share", "সবার জন্য জমা দিন", "নাম ছাড়া, একজন মানুষের অনুমোদনের পর"))
    return Reply(chat.format_answer(res), opts + [MENU_OPT])


# ---------------------------------------------------------------- the law, word for word
LAW_COMMON = ("22", "26", "27", "28", "29", "31", "41", "43")


def start_law(user: str) -> Reply:
    _start(user, "law", "section")
    return Reply("ধারার নম্বর লিখুন, যেমন ৩১ বা ৩৫ক। নম্বর না জানলে বিষয় লিখুন, যেমন: পাসপোর্ট আটকে রাখা।", _sections(LAW_COMMON) + [MENU_OPT])


def _sections(nos) -> list[Option]:
    have = official.sections()
    return [Option(f"law:{n}", f"ধারা {have[n]['section_bn']}", _cut(have[n]["title"])) for n in nos if n in have]


def law(user: str, no: str) -> Reply:
    if no not in official.sections() or not config.FEATURE_LAW_SEARCH:
        return Reply("এই ধারা পাওয়া যায়নি।", [Option("go:law", "আইনের ধারা"), MENU_OPT])
    _stop(user)
    c = law_search.card(no)
    parts = [f"*{c['act']}, ধারা {c['section_bn']}: {c['title']}*", c["text"], law_search.NOTE, c["url"],
             "\n".join(_official(freshness.note("law", [no]))), rag.DISCLAIMER]
    return Reply("\n\n".join(p for p in parts if p), [Option("go:law", "আরেকটি ধারা"), Option("go:ask", "প্রশ্ন করুন"), MENU_OPT])


def find_law(user: str, text: str) -> Reply:
    t = _digits(text).strip()
    no = law_search.named_section(t if re.search(r"ধারা|section|dhara", t, re.I) else f"ধারা {t}")
    if no:
        return law(user, no)
    found = [] if re.fullmatch(r"\d+\s*\S?", t) else [h["section"] for h in law_search.search(text, k=5) if h["bm25"] >= 5]
    if not found:
        return Reply("মিলে এমন ধারা পাওয়া যায়নি। অন্য নম্বর বা শব্দ লিখুন।", _sections(LAW_COMMON) + [MENU_OPT])
    return Reply("কাছাকাছি ধারাগুলো। একটি বেছে নিন, বা অন্য নম্বর লিখুন।", _sections(found) + [MENU_OPT])


# ---------------------------------------------------------------- সবার প্রশ্ন
def start_everyone(user: str) -> Reply:
    _start(user, "everyone", "find")
    topics = public_qa.public_list()["topics"]
    return Reply("অন্যরা যা জানতে চেয়েছেন। একটি বিষয় বেছে নিন, বা খুঁজতে একটি শব্দ লিখুন, যেমন: লাইসেন্স।",
                 [Option(f"pt:{t['id']}:0", t["label"], f"{bn(len(t['items']))}টি প্রশ্ন") for t in topics]
                 + [Option("go:share", "নিজের প্রশ্ন জমা দিন", "নাম ছাড়া"), MENU_OPT])


def _public_items(user: str, title: str, items: list[dict], page: int = 0, topic_id: str = "") -> Reply:
    part = items[page * PAGE:(page + 1) * PAGE]
    if not part:
        return Reply("এই শব্দে কোনো প্রশ্ন নেই। অন্য শব্দ লিখুন, বা নিজে প্রশ্ন করুন।", [Option("go:ask", "প্রশ্ন করুন"), MENU_OPT])
    more = [Option(f"pt:{topic_id}:{page + 1}", "আরও প্রশ্ন")] if topic_id and len(items) > (page + 1) * PAGE else []
    return Reply(f"*{title}*\n{_numbered([i['question'] for i in part])}",
                 [Option(f"pi:{i['id']}", f"প্রশ্ন {bn(n)}", _cut(i["question"])) for n, i in enumerate(part, 1)] + more + [MENU_OPT])


def public_topic(user: str, key: str, page: str) -> Reply:
    t = next((t for t in public_qa.public_list()["topics"] if t["id"] == key), None)
    if not t or not page.isdigit():
        return start_everyone(user)
    return _public_items(user, t["label"], t["items"], int(page), key)


def find_public(user: str, text: str) -> Reply:
    q = _norm(text)
    items = [i for t in public_qa.public_list()["topics"] for i in t["items"]
             if q in unicodedata.normalize("NFC", f"{i['question']} {i['answer']}").lower()]
    return _public_items(user, "যা পাওয়া গেল", items)


def public_item(user: str, item_id: str) -> Reply:
    d = public_qa.public_list()
    i = next((i for t in d["topics"] for i in t["items"] if i["id"] == item_id), None)
    if not i:
        return Reply("এই প্রশ্নটি এখন নেই।", [Option("go:everyone", "সবার প্রশ্ন"), MENU_OPT])
    parts = [f"*{i['question']}*"]
    if i["sample"]:
        parts.append(f"({d['sample_label']}: আমাদের বানানো, কোনো কর্মীর পাঠানো নয়; মানুষের অনুমোদন এখনো বাকি)")
    parts += [i["answer"], f"{d['disclaimer']} উত্তরের তারিখ: {i['answered_bn']}",
              "সূত্র:\n" + "\n".join(f"[{s['n']}] {s['section'] or s['title']}{' (' + s['label'] + ')' if s['label'] else ''}\n{s['url']}" for s in i["sources"]),
              "\n".join(_official(i["official"]))]
    return Reply("\n\n".join(p for p in parts if p), [Option("go:everyone", "আরও প্রশ্ন"), Option("go:ask", "নিজে প্রশ্ন করুন"), MENU_OPT])


def start_share(user: str) -> Reply:
    q = chat.session(user).get("last_q")
    _start(user, "share", "text")
    return preview_share(user, q) if q else Reply(
        "যে প্রশ্নটি সবার জন্য দিতে চান, তা লিখুন। কোনো মানুষ বা কোম্পানির নাম লিখবেন না।", [MENU_OPT])


def preview_share(user: str, text: str) -> Reply:
    q = public_qa.scrub(text)
    chat.session(user)["data"] = {"question": q}
    return Reply(f"ঠিক এই লেখাটুকু জমা হবে:\n“{q}”\n\nআপনার নাম বা পরিচয় নেওয়া হয় না। একজন মানুষ দেখে অনুমোদন দিলে তবেই সবাই দেখবে। "
                 "কে দিয়েছেন তা আমরা রাখি না, তাই জমা দেওয়ার পর আলাদা করে মুছতে পারব না।\n\nবদলাতে চাইলে নতুন করে লিখে পাঠান।",
                 [Option("share:yes", "জমা দিন"), Option("go:cancel", "থাক")])


def send_share(user: str) -> Reply:
    s = chat.session(user)
    q = s["data"].get("question") if s.get("flow") == "share" else None
    if not q:
        return menu(user, OLD_STEP)
    try:
        public_qa.submit(q)
    except public_qa.QuestionError as e:
        return Reply(str(e), [Option("go:cancel", "থাক")])  # still in the step: the next text is a new version
    _stop(user)
    s.pop("last_q", None)
    return Reply("প্রশ্নটি জমা হয়েছে। একজন মানুষ দেখে অনুমোদন দিলে নাম ছাড়া সবার জন্য দেখানো হবে।", [Option("go:everyone", "সবার প্রশ্ন"), MENU_OPT])


# ---------------------------------------------------------------- step by step: fee, complaint, deadline
SKIP = "-"
YES_NO = {"yes": "হ্যাঁ", "no": "না"}
SHORT = {"agency_bank": "এজেন্সির ব্যাংক হিসাবে", "personal": "ব্যক্তিগত হিসাবে", "mobile": "মোবাইলে"}  # the full words go below the title
CHOICES = {"worker": complaint.WORKERS, "paid_to": complaint.PAID_TO, "method": complaint.METHODS, "receipt": complaint.RECEIPT,
           "more": YES_NO, "papers": YES_NO, "abroad": YES_NO}
QUESTION = {
    "country": "কোন দেশ? বেছে নিন, বা দেশের নাম লিখুন।", "worker": "কর্মী কে?",
    "amount": "মোট কত টাকা চাওয়া হয়েছে বা দিয়েছেন? লিখুন, যেমন ৪ লাখ বা ৪০০০০০।",
    "date": "টাকা কবে দিয়েছেন? দিন-মাস-বছর লিখুন, যেমন ১০-১১-২০২৬।", "paid_to": "টাকা কাকে দিয়েছেন?",
    "method": "টাকা কীভাবে দিয়েছেন বা দেবেন?", "receipt": "রসিদ আছে?", "more": "আরও কোনো টাকা আলাদা করে দিয়েছেন?",
    "papers": "আপনার পাসপোর্ট বা কাগজ কি কেউ আটকে রেখেছে?", "abroad": "আপনি কি এখন বিদেশে আছেন?",
    "received": "অভিযোগ কোন দিন জমা হয়েছে? দিন-মাস-বছর লিখুন, যেমন ১০-১১-২০২৬।", "ended": "তদন্ত কি শেষ হয়েছে? শেষ হলে তারিখ লিখুন।"}
WRONG = {"country": "দেশটি তালিকায় পাওয়া যায়নি।", "amount": "টাকার পরিমাণ বোঝা যায়নি। সংখ্যায় লিখুন।"}
ROW = ("amount", "date", "paid_to", "method", "receipt")


def _today() -> date:
    return datetime.now(timezone(timedelta(hours=6))).date()


def read_date(text: str) -> date | None:
    """2026-11-10, ১০-১১-২০২৬, 10/11/2026 (day first) or ১০ নভেম্বর ২০২৬."""
    t = _digits(text).strip().lower()
    for i, name in enumerate(official.MONTHS, 1):
        t = t.replace(unicodedata.normalize("NFC", name), f" {i} ")
    m = re.fullmatch(r"(\d{1,2})[\s./,\-]+(\d{1,2})[\s./,\-]+(\d{4})", t)
    return complaint.parse_date(f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}" if m else t)


def read_amount(text: str) -> float | None:
    n = complaint.parse_amount(text)
    if n is None:
        found = rag.amounts(text)  # "৪ লাখ ৫০ হাজার"
        n = max(found) if found else None
    return n if n and 0 < n <= complaint.MAX_AMOUNT else None


def read_country(text: str) -> str | None:
    code = rag.detect_country(text)
    return code if code in complaint.caps()["caps_bdt"] else None


def _record_body(user: str) -> dict | None:
    rid = chat.session(user).get("record")
    return record.load(rid) if rid else None


def _said(user: str) -> float:
    """What the worker told us in the check."""
    fees = ((_record_body(user) or {}).get("result") or {}).get("promise", {}).get("fees_paid") or []
    return sum(f.get("amount_bdt") or 0 for f in fees)


def step(user: str, name: str, before: str = "", page: int = 0) -> Reply:
    """Ask for one thing."""
    s = chat.session(user)
    s["step"] = name
    filing = s["flow"] == "complaint"
    text = QUESTION[name]
    if name == "country":
        names = [Option(f"v:country:{c}", complaint.caps()["names_bn"][c]) for c in complaint.caps()["caps_bdt"]]
        opts = names[:9] + [Option("page:1", "আরও দেশ")] if page == 0 else names[9:] + ([Option(f"v:country:{SKIP}", "অন্য দেশ")] if filing else [])
    elif name in CHOICES:
        opts = [Option(f"v:{name}:{k}", SHORT.get(k, label), label if k in SHORT else "") for k, label in CHOICES[name].items()]
        if name in ("worker", "paid_to", "method", "receipt") and (filing or name != "worker"):
            opts.append(Option(f"v:{name}:{SKIP}", "বাদ দিন"))
    elif name == "amount":
        said, first = _said(user) if filing else 0, not s["data"].get("rows")
        if not filing:
            opts = [Option(f"v:amount:{SKIP}", "শুধু সীমা দেখান")]
        elif first and said:
            text = f"যাচাইয়ের সময় বলেছিলেন {complaint.money(said)} টাকা দিয়েছেন। এটা ঠিক থাকলে বোতাম চাপুন, না হলে ঠিক পরিমাণ লিখুন।"
            opts = [Option(f"v:amount:{SKIP}", "আগের হিসাব ঠিক")]
        else:
            text = "কত টাকা দিয়েছেন? লিখুন, যেমন ৪ লাখ বা ৪০০০০০।" + (" একবারে দেওয়া টাকাটা লিখুন; আলাদা কিস্তি পরে যোগ করা যাবে।" if first else "")
            opts = [Option("v:amount:none", "টাকা দিইনি"), Option(f"v:amount:{SKIP}", "মনে নেই")] if first else [Option("v:amount:none", "আর নেই")]
    elif name == "ended":
        opts = [Option(f"v:ended:{SKIP}", "এখনো শেষ হয়নি")]
    else:
        opts = [Option(f"v:{name}:today", "আজ")] + ([Option(f"v:{name}:{SKIP}", "মনে নেই")] if name == "date" else [])
    return Reply(f"{before}\n\n{text}" if before else text, opts + ([Option("go:cancel", "বাতিল")] if len(opts) < MAX_OPTIONS else []))


def _parse(name: str, text: str):
    if name == "country":
        return read_country(text)
    if name == "amount":
        return read_amount(text)
    if name in ("date", "received", "ended"):
        d = _today() if _norm(text) == _norm("আজ") else read_date(text)
        return d.isoformat() if d else None
    t = _norm(text)
    return next((k for k, label in CHOICES[name].items() if t and t in (k, _norm(label), _norm(SHORT.get(k, label)))), None)


def typed(user: str, text: str) -> Reply:
    """A typed or spoken answer to the current step."""
    s = chat.session(user)
    name = s["step"]
    other = {"question": ask, "section": find_law, "find": find_public, "text": preview_share}.get(name)
    if other:
        return other(user, text)
    value = _parse(name, text)
    if value is None:
        return step(user, name, WRONG.get(name, "তারিখটি বোঝা যায়নি।" if name in ("date", "received", "ended") else "নিচ থেকে একটি বেছে নিন।"))
    return took(user, name, value)


def chosen(user: str, name: str, value: str) -> Reply:
    """A tapped answer. It counts only for the question that is open now."""
    s = chat.session(user)
    if not s.get("step") or s["step"] != name:
        return menu(user, OLD_STEP)
    if value == "today" and name in ("date", "received"):
        return took(user, name, _today().isoformat())
    allowed = {"country": complaint.caps()["caps_bdt"], "amount": ("none",) if s["flow"] == "complaint" else ()}.get(name, CHOICES.get(name, ()))
    if value == SKIP:
        return took(user, name, "")
    return took(user, name, value) if value in allowed else step(user, name)


def took(user: str, name: str, value) -> Reply:
    """Keep the answer and ask the next thing, or show the result."""
    s = chat.session(user)
    flow, data = s["flow"], s["data"]
    said = {"country": lambda: complaint.caps()["names_bn"].get(value, ""), "amount": lambda: f"{complaint.money(value)} টাকা" if isinstance(value, float) else "",
            }.get(name, lambda: official.date_bn(value) if name in ("date", "received", "ended") else "")()
    before = f"✓ {said}" if said else ""
    if flow == "deadline":
        data[name] = value
        if name == "received":
            return step(user, "ended", before)
        start, end = complaint.parse_date(data["received"]), complaint.parse_date(value)
        if end and end < start:
            return step(user, "ended", "তদন্ত শেষের তারিখ অভিযোগ জমার আগে হতে পারে না।")
        return deadline(user, start, end)
    if flow == "fee":
        data[name] = value
        if name == "country":
            return step(user, "worker", before)
        if name == "worker":
            known = complaint.amount_over_cap(None, data["country"], value).cap is not None
            return step(user, "amount") if known else fee(user)
        if name == "amount" and value != "":
            return step(user, "method", before)
        return step(user, "receipt") if name == "method" else fee(user)
    # the complaint
    if name in ROW:
        rows = data.setdefault("rows", [])
        if name == "amount":
            if value == "none":
                return step(user, "papers")
            rows.append({"amount": value})
        else:
            rows[-1][name] = value
        at = ROW.index(name) + 1
        if at < len(ROW):
            return step(user, ROW[at], before)
        return step(user, "more" if len(rows) < complaint.MAX_ROWS and rows[-1]["amount"] != "" else "papers")
    if name == "more":
        return step(user, "amount" if value == "yes" else "papers")
    data[name] = value
    after = {"country": "worker", "worker": "amount", "papers": "abroad"}.get(name)
    return step(user, after, before) if after else draft(user)


def start_fee(user: str) -> Reply:
    _start(user, "fee", "country")
    return step(user, "country", "সরকারি সীমার সাথে টাকা মিলিয়ে দেখি।")


def fee(user: str) -> Reply:
    d = dict(chat.session(user)["data"])
    _stop(user)
    amount = d.get("amount") or None
    caps, over = complaint.caps(), complaint.amount_over_cap(amount, d["country"], d["worker"])
    if over.cap is None:
        parts = [over.note]
    else:
        lead = "" if over.over is None else (f"*সীমার চেয়ে {complaint.money(over.over)} টাকা বেশি*" if over.over else "*সরকারি সীমার মধ্যে আছে*")
        note = over.note if amount else over.note.split(" কত টাকা দিয়েছেন")[0]
        tip = ("বেশি টাকা নেওয়ার অভিযোগ বিএমইটি-তে করা যায়। রসিদ চান, প্রমাণ রাখুন, প্রবাসবন্ধু ১৬১৩৫-এ ফোন করুন।" if over.over
               else "সীমার মধ্যে থাকলেও প্রতিটি টাকার রসিদ নিন।")
        parts = [lead, f"{note}\nআপনার হিসাব: {complaint.money(amount)} টাকা।" if amount else note, tip, caps["special"].get(d["country"], "")]
        warn = complaint.payment_warnings([complaint.Payment(amount, method=d.get("method", ""), receipt=d.get("receipt", ""))])
        if warn:
            parts.append("⚠ " + " ".join(warn) + f"\n{complaint.PAYMENT_RULE}\n{caps['scope_url']}")
        parts.append(f"সূত্র: বিএমইটির নোটিশ, {official.date_bn(caps['as_of'])}\n{caps['official_url']}")
        parts += _official(freshness.note("fees"))
    parts.append(rag.DISCLAIMER)
    opts = [Option("go:complaint", "অভিযোগের খসড়া")] if config.FEATURE_COMPLAINT and over.over else []
    return Reply("\n\n".join(p for p in parts if p), opts + [Option("go:fee", "আরেকটি হিসাব"), Option("tq:fees:3", "সব দেশের তালিকা"), MENU_OPT])


def start_complaint(user: str) -> Reply:
    _start(user, "complaint", "country")
    body = _record_body(user)
    intro = "কয়েকটি প্রশ্নের উত্তর দিন, আমি অভিযোগের খসড়া বানিয়ে দেব। নাম, ফোন বা পরিচয় নম্বর লিখবেন না।"
    if not body:
        return step(user, "country", intro + " আগে 'যাচাই' করা থাকলে অমিলগুলোও খসড়ায় আসত।")
    intro += " শেষ যাচাইয়ের অমিলগুলো খসড়ায় আসবে।"
    return step(user, "worker" if complaint._country(body["result"], None) else "country", intro)


def draft(user: str) -> Reply:
    d = dict(chat.session(user)["data"])
    _stop(user)
    rows = [complaint.Payment(r["amount"] or None, r.get("date", ""), r.get("paid_to", ""), r.get("method", ""), r.get("receipt", ""))
            for r in d.get("rows", [])]
    rows = [r for r in rows if r != complaint.Payment()]
    built = complaint.build(_record_body(user), rows, d.get("worker", ""), d.get("country"), d.get("papers") == "yes", d.get("abroad") == "yes")
    return Reply(complaint.render_text(built) + _print_link(user, built),
                 [Option("go:deadline", "সময়সীমা দেখুন"), Option("go:complaint", "আবার বানান"), MENU_OPT])


def _print_link(user: str, built: dict) -> str:
    if not _link("/"):
        return ""
    return (f"\n\nপ্রিন্ট বা PDF করতে খুলুন (লিংকটি এক ঘণ্টা পর বন্ধ হবে, কাউকে দেবেন না):\n{_link('/api/complaint/' + complaint.keep(built, user))}")


def demo(user: str) -> Reply:
    link = _link("/complaint/demo")
    return Reply(complaint.render_text(complaint.demo()) + (f"\n\nপ্রিন্টের পাতা: {link}" if link else ""),
                 [Option("go:complaint", "নিজের খসড়া বানান"), MENU_OPT])


def start_deadline(user: str) -> Reply:
    _start(user, "deadline", "received")
    return step(user, "received", "ধারা ৪১ অনুযায়ী তদন্ত আর নিষ্পত্তির শেষ দিন হিসাব করি।")


def deadline(user: str, start: date, end: date | None) -> Reply:
    _stop(user)
    d = complaint.deadlines(start, end)
    about = " (আনুমানিক)" if d["approximate"] else ""
    ics = _link(f"/api/deadline.ics?received={start.isoformat()}" + (f"&ended={end.isoformat()}" if end else ""))
    parts = [f"অভিযোগ জমা: {d['received_bn']}", f"{d['investigation_label']}:\n*{d['investigation_by_bn']}*{about}",
             f"{d['settle_label']}:\n*{d['settle_by_bn']}*{about}", d["note_bn"], d["action_bn"],
             f"{d['law']['label']}: {d['law']['url']}", f"ক্যালেন্ডারে রাখুন: {ics}" if ics else "", rag.DISCLAIMER]
    return Reply("\n\n".join(p for p in parts if p), [Option("law:41", "ধারা ৪১ পড়ুন"), Option("go:deadline", "আরেকটি তারিখ"), MENU_OPT])


# ---------------------------------------------------------------- the rest of the menu
def wayout(user: str) -> Reply:
    return Reply(WAYOUT, [Option("go:complaint", "অভিযোগের খসড়া")] * config.FEATURE_COMPLAINT + [Option("go:ask", "প্রশ্ন করুন"), MENU_OPT])


def links(user: str) -> Reply:
    rows = "\n\n".join(f"*{x['country_bn']}*: {x['title_bn']}\n{x['note_bn']}\n{x['url']}" for x in official.check_links())
    return Reply("ভিসা বা কাজের কাগজ নিজে মিলিয়ে দেখতে পারেন। নম্বর শুধু ওই সরকারি পাতাতেই দেবেন, আমাদের দেবেন না।\n\n"
                 f"{rows}\n\nএজেন্সির লাইসেন্স (RL): https://oep.gov.bd/", [MENU_OPT])


def more(user: str) -> Reply:
    return Reply("আর কী দেখতে চান?", _options(MORE))


def my_record(user: str) -> Reply:
    body = _record_body(user)
    if not body:
        return Reply("শেষ ২৪ ঘণ্টায় কোনো যাচাইয়ের রেকর্ড নেই। আগের যাচাইয়ের মেসেজে রেকর্ডের লিংক আছে।", [Option("go:check", "যাচাই শুরু করুন"), MENU_OPT])
    link = _link(f"/api/records/{body['record_id']}")
    parts = [f"*{verdict(body['result']['flags'])}*", f"তারিখ: {official.date_bn(body['created_utc'])}",
             f"রেকর্ড: {link}" if link else f"রেকর্ড আইডি: {body['record_id']}", f"হ্যাশ (SHA-256): {body['hash']}"]
    return Reply("\n\n".join(parts), [Option("go:complaint", "অভিযোগের খসড়া")] * config.FEATURE_COMPLAINT + [Option("go:erase", "আমার তথ্য মুছুন"), MENU_OPT])


def ask_erase(user: str) -> Reply:
    return Reply("আপনার সব রেকর্ড, খসড়া আর অসমাপ্ত যাচাই মুছে যাবে। আর ফেরত আনা যাবে না। মুছবেন?", [Option("erase:yes", "হ্যাঁ, মুছুন"), Option("go:menu", "না")])


def erase(user: str) -> Reply:
    complaint.forget(user)
    return Reply(chat.basic_text(user, "মুছুন"))


def status(user: str) -> Reply:
    d = freshness.public_status()
    parts = [f"সরকারি পাতাগুলো শেষ মেলানো হয়েছে: {d['checked_bn'] or 'জানা নেই'}", d["stale_bn"] if d["stale"] else "",
             "পরিবর্তন এসেছে, যাচাই চলছে:\n" + "\n".join(f"• {w['title']}" for w in d["waiting"][:10]) if d["waiting"] else "কোনো পরিবর্তন অপেক্ষায় নেই।",
             _link("/status")]
    return Reply("\n\n".join(p for p in parts if p), [MENU_OPT])


def about_data(user: str) -> Reply:
    given = "আপনি সম্মতি দিয়েছেন।" if chat.may_upload(user) else "আপনি এখনো সম্মতি দেননি।"
    return Reply(chat.CONSENT.split("আপনার বয়স")[0].strip() + "\n\nযারা পায়: Groq (AI), Meta (WhatsApp-এর মেসেজ) আর Render (সার্ভার)। "
                 f"আপনার ফোন নম্বর আমরা রাখি না, শুধু একটি সাংকেতিক চিহ্ন রাখি।\n\n{given}", [Option("go:erase", "আমার তথ্য মুছুন"), MENU_OPT])


def app_page(user: str) -> Reply:
    return Reply("অ্যান্ড্রয়েড অ্যাপ (পরীক্ষামূলক, Play Store-এ নেই)। শুধু এই লিংক থেকে নামান:\n" + _app_link(), [MENU_OPT])


PARTS = {"menu": menu, "check": start_check, "run": run, "ask": start_ask, "fee": start_fee, "complaint": start_complaint, "deadline": start_deadline,
         "law": start_law, "everyone": start_everyone, "share": start_share, "help": wayout, "links": links, "more": more, "record": my_record,
         "erase": ask_erase, "demo": demo, "status": status, "privacy": about_data, "app": app_page,
         "cancel": lambda user: menu(user, "ঠিক আছে, এটা বন্ধ করা হলো।")}


# ---------------------------------------------------------------- what comes in
def _keep(user: str, reply: Reply) -> Reply:
    """Remember the choices just shown, so that a number or the words can be typed instead of a tap."""
    if reply.options:
        chat.session(user)["options"] = [(o.id, o.title) for o in reply.options]
    elif user in chat.SESSIONS:
        chat.SESSIONS[user]["options"] = []
    return reply


def _typed_choice(user: str, text: str) -> str | None:
    s = chat.SESSIONS.get(user)
    shown = (s or {}).get("options") or []
    if not shown:
        return None
    t = _norm(text)
    same = [i for i, title in shown if _norm(title) == t]
    if same:
        return same[0]
    n = _digits(t)
    if n.isdigit() and s.get("step") not in ("amount", "section") and 1 <= int(n) <= len(shown):  # there a number is the answer itself
        return shown[int(n) - 1][0]
    return None


def on_text(user: str, text: str) -> Reply:
    return _keep(user, _text(user, unicodedata.normalize("NFC", text).strip()))


def _text(user: str, text: str) -> Reply:
    if privacy.says_delete(text):
        return erase(user)
    answering = (chat.SESSIONS.get(user) or {}).get("step")  # then "হ্যাঁ" answers the form; it is not consent
    if privacy.says_yes(text) and not chat.may_upload(user) and (not answering or _norm(text) in ("রাজি", "agree", "raji")):
        return _choice(user, "yes")
    picked = _typed_choice(user, text)
    if picked:
        return _choice(user, picked)
    if _norm(text) in COMMANDS:
        return go(user, COMMANDS[_norm(text)])
    q = chat.question_in(text)
    if q is not None:
        return ask(user, q)
    if re.fullmatch(r"(?:ধারা|section|dhara)\s*\d{1,3}\s*[কka]?", _digits(text), re.I) and config.FEATURE_LAW_SEARCH:
        return find_law(user, text)
    s = chat.SESSIONS.get(user) or {}
    if s.get("step"):
        return typed(user, text)
    if text.endswith("?") and not s.get("transcripts"):  # a first message that asks something is not a promise
        return ask(user, text)
    if not chat.may_upload(user):
        return consent()
    n = len(s.get("transcripts") or [])
    reply = chat.basic_text(user, text)
    if len(chat.session(user)["transcripts"]) == n:  # an insult is answered, not kept
        return Reply(reply, [MENU_OPT])
    return after_promise(user, reply)


def on_choice(user: str, choice: str) -> Reply:
    return _keep(user, _choice(user, choice))


def _choice(user: str, choice: str) -> Reply:
    kind, _, rest = choice.partition(":")
    a, _, b = rest.partition(":")
    s = chat.session(user)
    if choice == "yes":
        if not chat.may_upload(user):
            privacy.give_consent(user, "whatsapp")
        return menu(user, "ধন্যবাদ, সম্মতি রাখা হলো।")
    if kind == "go":
        return go(user, rest)
    if kind == "v":
        return chosen(user, a, b)
    if choice == "page:1" and s.get("step") == "country":
        return step(user, "country", page=1)
    if choice == "erase:yes":
        return erase(user)
    if choice == "share:yes":
        return send_share(user) if config.FEATURE_PUBLIC_QA else Reply(NOT_NOW, [MENU_OPT])
    if kind == "tp":
        return topic(user, a)
    if kind == "tq":
        qs = next((qs for k, _, qs in rag.TOPICS if k == a), [])
        return ask(user, qs[int(b)]) if b.isdigit() and int(b) < len(qs) else start_ask(user)
    if kind == "fq":
        q = flag_question(a, ((_record_body(user) or {}).get("result") or {}).get("promise") or {})
        return ask(user, q)
    if kind == "law":
        return law(user, a)
    if kind in ("pt", "pi"):
        if not config.FEATURE_PUBLIC_QA:
            return Reply(NOT_NOW, [MENU_OPT])
        return public_topic(user, a, b) if kind == "pt" else public_item(user, a)
    if kind == "slip" and a.isdigit() and int(a) < len(s["docs"]):
        s["docs"][int(a)].source = "payslip"
        return Reply("ঠিক আছে, এটি বেতনের স্লিপ হিসেবে রাখা হলো।", [RUN, MENU_OPT] if s["transcripts"] else [MENU_OPT])
    if choice in ("fix", "isq") and s["transcripts"]:
        last = s["transcripts"].pop()
        return ask(user, last) if choice == "isq" else Reply("ঠিক আছে, শেষ কথাটি বাদ দেওয়া হলো। এখন ঠিক করে লিখুন বা বলুন।", [MENU_OPT])
    return menu(user, OLD_STEP)


def on_voice(user: str, media_id: str, data: bytes) -> Reply:
    if not chat.may_upload(user):
        return _keep(user, consent())
    try:
        heard = asr.transcribe(data)["text"].strip()
    except Exception as e:  # switched off, quota, network
        chat.log.warning("Speech-to-text failed: %s", type(e).__name__)
        return _keep(user, Reply(VOICE_DOWN, [MENU_OPT]))
    if not heard:
        return _keep(user, Reply(NOT_HEARD, [MENU_OPT]))
    if chat.session(user).get("step"):  # the answer to the open question, spoken
        r = typed(user, heard)
        return _keep(user, Reply(f"আমি শুনেছি: “{redact(heard)}”\n\n{r}", r.options))
    return _keep(user, after_promise(user, chat.keep_voice(user, media_id, data, heard), heard))


def on_file(user: str, media_id: str, data: bytes, filename: str, mime: str) -> Reply:
    if not chat.may_upload(user):
        return _keep(user, consent())
    n = len(chat.session(user)["docs"])
    try:
        reply = chat.basic_file(user, media_id, data, filename, mime)
    except Exception as e:  # not a photo, quota, network
        chat.log.warning("A paper could not be read: %s", type(e).__name__)
        return _keep(user, Reply(NOT_READ, [MENU_OPT]))
    return _keep(user, after_file(user, reply, n))
