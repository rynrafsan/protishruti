"""Protishruti API.

Run locally:  uvicorn app.main:app --reload
Open:         http://localhost:8000
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.middleware.gzip import GZipMiddleware
from starlette.concurrency import run_in_threadpool

from .redact import redact, redact_promise
from . import asr, calm, complaint, config, docreader, explain, extract, freshness, privacy, public_qa, record, rules, whatsapp
from .docsite import live as docs_live, review as docs_review, routes as docs_routes
from .schema import CheckResult, Promise

# /docs is the live pitch deck + technical documentation (app/docsite); the API reference moves to /api/docs
app = FastAPI(title="Protishruti", version="0.2.0", docs_url="/api/docs", redoc_url="/api/redoc")
app.include_router(whatsapp.router)
app.include_router(docs_routes.router)
app.include_router(docs_review.router)
FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "index.html"
BRAND = FRONTEND.parent / "brand"
APK, APK_INFO = FRONTEND.parent / "download" / "protishruti.apk", FRONTEND.parent / "download" / "app.json"
log = logging.getLogger("protishruti")
privacy.install_log_scrubber()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@app.middleware("http")
async def count_requests(request: Request, call_next):
    """Usage numbers for /docs: counts and response times per route, no personal data."""
    t = time.perf_counter()
    freshness.in_demo.set(request.cookies.get(freshness.DEMO_COOKIE) == "1")  # the judges' demo, this browser only
    response = await call_next(request)
    route = request.scope.get("route")
    docs_live.record_request(request.method, getattr(route, "path", "unmatched"), response.status_code,
                             (time.perf_counter() - t) * 1000)
    return response


app.add_middleware(GZipMiddleware, minimum_size=1000)  # the page is 160 KB: matters on a slow phone
app.add_middleware(privacy.BodyCap)
app.add_middleware(privacy.Guard)  # outermost: limits, security headers


async def _step(label: str, fn, *args, **kwargs):
    """Run a slow (model) step off the event loop and log how long it took."""
    t = time.perf_counter()
    log.info("%s ...", label)
    out = await run_in_threadpool(fn, *args, **kwargs)
    log.info("%s done in %.1fs", label, time.perf_counter() - t)
    return out


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    """Always answer in JSON so the page can show the reason; the full traceback goes to the terminal."""
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": privacy.clean(f"Server error: {type(exc).__name__}: {exc}"[:500])})


def _read_safely(data: bytes, filename: str, mime: str | None, hint: str | None = None) -> Promise:
    """One unreadable document must not break the whole check."""
    try:
        return docreader.read_document(data, filename, mime, hint=hint)
    except Exception as e:  # API key, quota, network, model output...
        reason = redact(f"{type(e).__name__}: {e}"[:200])
        log.error("Could not read %s: %s", redact(filename or ""), reason)  # no traceback: it can quote the document
        name = (filename or "").lower()
        # A file called "contract" that nobody could read is not proof of a contract, so it stays unknown
        guess = next((t for t in ("visa", "payslip", "demand_letter") if t.split("_")[0] in name), docreader.UNKNOWN)
        src = hint if hint in docreader.DOC_TYPES else guess
        return redact_promise(Promise(source=src, unreadable_fields=[f"all fields (could not read {filename}: {reason})"]))


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(FRONTEND)


@app.get("/status", include_in_schema=False)
def status_page():
    """Public page: each official source, last check, last change, state."""
    if not config.FEATURE_UPDATE_NOTICE:
        raise HTTPException(404, "Not switched on")
    return FileResponse(FRONTEND.parent / "status.html")


import mimetypes  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

mimetypes.add_type("application/manifest+json", ".webmanifest")
app.mount("/brand", StaticFiles(directory=BRAND), name="brand")  # logo, icons, social preview
app.mount("/docs/assets", StaticFiles(directory=FRONTEND.parent / "docs" / "assets"), name="docs-assets")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(BRAND / "favicon-32.png", media_type="image/png")


def app_download() -> dict | None:
    """The Android app the page offers: a link from the settings, or the APK that tools/publish_apk.py put here."""
    if not config.FEATURE_APP_DOWNLOAD:
        return None
    if config.APP_DOWNLOAD_URL.startswith("https://"):
        return {"url": config.APP_DOWNLOAD_URL}
    if not (APK.exists() and APK_INFO.exists()):
        return None
    return {"url": "/download/protishruti.apk", **json.loads(APK_INFO.read_text(encoding="utf-8"))}


@app.get("/download/protishruti.apk")
def download_app():
    """The Android app, for phones that install it from this site."""
    if app_download() is None or not APK.exists():
        raise HTTPException(404, "অ্যাপটি এখন নামানো যাচ্ছে না।")
    # "identity": an APK is already compressed, and the phone needs the size to show progress
    return FileResponse(APK, media_type="application/vnd.android.package-archive", filename="protishruti.apk",
                        headers={"Content-Encoding": "identity", "Cache-Control": "no-cache"})


@app.get("/health")
def health():
    """Liveness check for the host; also reports whether the record hash chain is intact."""
    return {"ok": True, "llm_provider": config.LLM_PROVIDER, "asr_enabled": config.ASR_ENABLED, "asr_backend": config.ASR_BACKEND,
            "chain_valid": record.verify_chain(), "record_key": record.key_kind(),
            "image_masking": config.IMAGE_MASKING and docreader.ocr_ready()}


@app.get("/api/public-config")
def public_config():
    """What the web page needs to know: which features are switched on."""
    n = config.WA_DISPLAY_NUMBER
    return {"llm_provider": config.LLM_PROVIDER, "asr_enabled": config.ASR_ENABLED,
            "asr_backend": config.ASR_BACKEND, "chain_valid": record.verify_chain(),
            "consent": privacy.public_consent(), "record_days": config.RECORD_TTL_DAYS if config.RECORD_VAULT else None,
            "features": {"complaint": config.FEATURE_COMPLAINT, "law_search": config.FEATURE_LAW_SEARCH,
                         "update_notice": config.FEATURE_UPDATE_NOTICE, "read_aloud": config.FEATURE_READ_ALOUD,
                         "check_links": config.FEATURE_CHECK_LINKS, "public_qa": config.FEATURE_PUBLIC_QA,
                         "chat_menu": config.FEATURE_CHAT_MENU},
            "app": app_download(),
            "whatsapp_number": f"+{n}" if n else None,
            "whatsapp_link": f"https://wa.me/{n}?text=%E0%A6%B8%E0%A6%BE%E0%A6%B9%E0%A6%BE%E0%A6%AF%E0%A7%8D%E0%A6%AF" if n else None}


@app.get("/api/legal")
def legal_info():
    """Cost caps + legal sources for the website's rights section and fee calculator."""
    from . import legal, official
    caps = json.loads((Path(__file__).resolve().parent.parent / "data" / "cost_caps.json").read_text(encoding="utf-8"))
    caps["verified_bn"], caps["source_date_bn"] = official.date_bn(caps["verified_on"]), official.date_bn(caps["as_of"])
    laws = official.law_links()
    for no, link in laws.items():  # the daily check reads each section again; show its last good reading
        s = next(x for x in official.sections().values() if x["section_bn"] == no)
        n = freshness.note("law", [s["section"]])
        if n and n["checked"] and n["checked"] > link["checked"]:
            link.update(checked=n["checked"], checked_bn=n["checked_bn"])
        link["changed"] = bool(n and n["changed"])
    return {"caps": caps, "sources": [{"title": t, "url": u} for t, u in legal.LEGAL_SOURCES],
            "complaint": complaint.form_options() if config.FEATURE_COMPLAINT else None,
            "official": {"fees": freshness.note("fees"), "law": freshness.note("law")},
            "check_links": official.check_links() if config.FEATURE_CHECK_LINKS else None,
            "laws": laws, "act": {"title": official.ACT_BN, "url": official.ACT_URL}}


@app.get("/api/official-status")
def official_status():
    """Public status of the daily check: each official source, last check, last change, state."""
    if not config.FEATURE_UPDATE_NOTICE:
        raise HTTPException(404, "Not switched on")
    return JSONResponse(freshness.public_status(), headers={"Cache-Control": "no-store"})


@app.get("/api/law/{section}")
def law_section(section: str):
    """One section of the 2013 Act word for word, with its official link."""
    from . import law_search, official
    if not config.FEATURE_LAW_SEARCH or section not in official.sections():
        raise HTTPException(404, "এই ধারা পাওয়া যায়নি।")
    return {**law_search.card(section), "official": freshness.note("law", [section])}


@app.post("/api/ask")
async def ask(question: str = Form(..., max_length=500)):
    """Rights Q&A: retrieval-augmented answer from the sourced knowledge base, with citations."""
    from . import rag
    q = redact(question.strip())
    if not q:
        raise HTTPException(400, "একটি প্রশ্ন লিখুন। Write a question.")
    res = await _step("Answering a rights question", rag.answer, q)
    res["question"] = q  # as searched, with phone/passport/NID numbers masked
    return res


@app.get("/api/ask/topics")
def ask_topics():
    """What the knowledge base covers: topics, suggested questions, sections and sources."""
    from . import rag
    idx = rag.get_index()
    return {"topics": rag.topics(), "passages": len(idx.chunks),
            "contextual": rag.CONTEXTS_FILE.exists(), "generate": config.RAG_GENERATE and config.LLM_PROVIDER != "mock"}


# ---------------------------------------------------------------- সবার প্রশ্ন
def _public_qa_on() -> None:
    if not config.FEATURE_PUBLIC_QA:
        raise HTTPException(404, "এই সুবিধাটি এখন বন্ধ আছে।")


@app.get("/api/questions")
def public_questions():
    """Questions a person approved, by topic, and our labelled samples."""
    _public_qa_on()
    return JSONResponse(public_qa.public_list(), headers={"Cache-Control": "no-store"})


@app.post("/api/questions/preview")
def preview_question(question: str = Form(..., max_length=500)):
    """The question as it would be saved, with numbers and contacts taken out. Saves nothing."""
    _public_qa_on()
    return {"question": public_qa.scrub(question)}


@app.post("/api/questions")
def submit_question(question: str = Form(..., max_length=500)):
    """Save a question for review, without anything about the sender. It is never public before a person approves it."""
    _public_qa_on()
    try:
        return {"question": public_qa.submit(question),
                "message_bn": "প্রশ্নটি জমা হয়েছে। একজন মানুষ দেখে অনুমোদন দিলে নাম ছাড়া সবার জন্য দেখানো হবে।"}
    except public_qa.QuestionError as e:
        raise HTTPException(400, str(e))


# "Speech-to-text" stays in the text: the Android app reads it to know that only the voice step failed.
VOICE_DOWN = "এখন ভয়েস শুনে লেখা যাচ্ছে না। কথাটা লিখে দিন, বা একটু পরে আবার চেষ্টা করুন। (Speech-to-text is not reachable.)"


@app.post("/api/transcribe")
async def transcribe(audio: UploadFile = File(...), consent: Optional[str] = Form(None)):
    """Speech-to-text only, so the worker can read and correct the text before the check."""
    privacy.require_web_consent(consent)
    data = await audio.read()
    try:
        heard = (await _step("Speech-to-text", asr.transcribe, data,
                             suffix=Path(audio.filename or "").suffix or ".ogg"))["text"]
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    except httpx.HTTPError as e:
        log.warning("Speech-to-text is not reachable: %s", type(e).__name__)
        raise HTTPException(503, VOICE_DOWN)
    log.info("Heard %d characters", len(heard))  # never the words: they can hold names and numbers
    return {"text": redact(heard)}


@app.post("/api/check", response_model=CheckResult)
async def check(
    transcript: Optional[str] = Form(None, description="Voice-note transcript (if no audio)"),
    from_voice: bool = Form(False, description="The transcript came from speech-to-text"),
    promise_json: Optional[str] = Form(None, description="Promise fields as JSON (testing)"),
    audio: Optional[UploadFile] = File(None),
    documents: list[UploadFile] = File(default_factory=list),
    payslips: list[UploadFile] = File(default_factory=list),
    consent: Optional[str] = Form(None, description="Consent version; needed with any file"),
):
    """Check a promise against documents: rules decide, AI explains; saves a hash-chained Promise Record."""
    if documents or payslips or (audio is not None and audio.filename):
        privacy.require_web_consent(consent)
    attachments: dict[str, str] = {}  # only fingerprints: the files themselves are dropped after reading

    # 1. Promise: from audio, transcript or JSON. A transcript the worker checked wins over
    # re-transcribing the audio; the record keeps the audio's SHA-256, never the audio.
    if audio is not None and audio.filename:
        data = await audio.read()
        attachments[f"audio:{redact(audio.filename)}"] = privacy.file_hash(data)
    if audio is not None and audio.filename and not (transcript or "").strip():
        try:
            heard = (await _step("Speech-to-text", asr.transcribe, data, suffix=Path(audio.filename).suffix or ".ogg"))["text"]
            log.info("Heard %d characters", len(heard))
            if heard:
                transcript, from_voice = heard, True
        except RuntimeError as e:
            if not transcript:
                raise HTTPException(400, str(e))
        except httpx.HTTPError as e:
            log.warning("Speech-to-text is not reachable: %s", type(e).__name__)
            raise HTTPException(503, VOICE_DOWN)
    if promise_json:
        try:
            promise = redact_promise(Promise.model_validate(json.loads(promise_json)))
        except ValueError as e:
            raise HTTPException(400, f"promise_json is not valid: {e}"[:300])
    elif transcript:
        promise = await _step("Reading the promise", extract.extract_promise, transcript, from_voice=from_voice)
        empty = calm.nothing_to_check(transcript, promise) if not (documents or payslips) else None
        if empty:  # nothing is checked and nothing is saved
            return JSONResponse(status_code=422, content={"detail": empty[1], "code": empty[0]})
    else:
        raise HTTPException(400, "Send audio, a transcript, or promise_json.")

    # 2. Documents and payslips
    docs, slips = [], []
    for up in documents:
        b = await up.read()
        attachments[f"doc:{redact(up.filename or '')}"] = privacy.file_hash(b)
        docs.append(await _step(f"Reading {redact(up.filename or '')}", _read_safely, b, up.filename, up.content_type))
    for up in payslips:
        b = await up.read()
        attachments[f"payslip:{redact(up.filename or '')}"] = privacy.file_hash(b)
        slips.append(await _step(f"Reading {redact(up.filename or '')}", _read_safely, b, up.filename, up.content_type, hint="payslip"))
    slips += [d for d in docs if d.source == "payslip"]  # a payslip uploaded as a document
    docs = [d for d in docs if d.source != "payslip"]

    # 3. Rules decide; 4. AI explains
    flags = rules.run_rules(promise, docs, slips)
    missing = rules.not_checked(promise, docs, slips)
    text = await _step("Writing the explanation", explain.explain, flags, missing)

    result = CheckResult(transcript=redact(transcript) if transcript else None, promise=promise, documents=docs, payslips=slips, flags=flags,
                         not_checked=missing, explanation_bn=text)
    # 5. Tamper-evident record
    rid, digest = record.save_record(result, attachments)
    result.record_id, result.record_hash = rid, digest
    return result


@app.get("/api/records/{record_id}", response_class=HTMLResponse)
def get_record(record_id: str):
    """Printable Promise Record page."""
    if not record.exists(record_id):
        raise HTTPException(404, "Record not found")
    return record.render_html(record_id)


@app.delete("/api/records/{record_id}")
def delete_record(record_id: str):
    """The worker's own "delete my data": the record's key is destroyed, so nobody can read it again."""
    if record.erase(record_id):
        return {"deleted": True}
    if record.exists(record_id):  # an old plain record: erasing it would break the chain
        raise HTTPException(409, "এটি পুরনো ধরনের রেকর্ড, তাই এখান থেকে মোছা যায় না।")
    raise HTTPException(404, "Record not found")


# ---------------------------------------------------------------- complaint draft and deadlines
def _complaint_on() -> None:
    if not config.FEATURE_COMPLAINT:
        raise HTTPException(404, "এই সুবিধাটি এখন বন্ধ আছে।")


@app.post("/api/complaint", response_class=HTMLResponse)
def complaint_draft(
    record_id: str = Form("", max_length=64), country: str = Form("", max_length=2), worker: str = Form("", max_length=20),
    papers_held: bool = Form(False), abroad: bool = Form(False),
    amount: list[str] = Form(default_factory=list), date: list[str] = Form(default_factory=list),
    paid_to: list[str] = Form(default_factory=list), method: list[str] = Form(default_factory=list),
    receipt: list[str] = Form(default_factory=list),
):
    """A Bangla complaint to print. Worked out by code from the record and the form; nothing here is stored or sent."""
    _complaint_on()
    rid = record_id.strip()
    body = record.load(rid) if rid else None
    draft = complaint.build(body, complaint.payments_from_form(amount, date, paid_to, method, receipt), worker, country,
                            papers_held, abroad)
    return HTMLResponse(complaint.render(draft, lost_record=bool(rid) and body is None), headers={"Cache-Control": "no-store"})


@app.get("/api/complaint/{token}", response_class=HTMLResponse)
def complaint_from_chat(token: str):
    """The printable page of a draft made in WhatsApp. Kept in memory for an hour."""
    _complaint_on()
    d = complaint.kept(token)
    if d is None:
        raise HTTPException(404, "খসড়াটির মেয়াদ শেষ। WhatsApp-এ আবার বানান।")
    return HTMLResponse(complaint.render(d), headers={"Cache-Control": "no-store"})


@app.get("/complaint/demo", response_class=HTMLResponse)
def complaint_demo():
    """The SPECIMEN complaint. Uses no AI, so it opens even when the AI service is down."""
    _complaint_on()
    return complaint.render(complaint.demo())


def _dates(received: str, ended: str):
    _complaint_on()
    start, end = complaint.parse_date(received), complaint.parse_date(ended)
    if start is None or (ended.strip() and end is None):
        raise HTTPException(400, "তারিখটি ঠিক করে দিন।")
    if end and end < start:
        raise HTTPException(400, "তদন্ত শেষের তারিখ অভিযোগ জমার আগে হতে পারে না।")
    return start, end


@app.get("/api/deadline")
def deadline(received: str = Query(..., max_length=10), ended: str = Query("", max_length=10)):
    """Section 41 dates, from the day the complaint was received."""
    return complaint.deadlines(*_dates(received, ended))


@app.get("/api/deadline.ics")
def deadline_calendar(received: str = Query(..., max_length=10), ended: str = Query("", max_length=10)):
    return Response(complaint.ics(*_dates(received, ended)), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="protishruti-deadline.ics"'})
