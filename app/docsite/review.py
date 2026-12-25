"""Admin page where a person approves passages and reads waiting changes of official pages."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from starlette.concurrency import run_in_threadpool

from .. import config, freshness, passages, public_qa
from . import auth, github, store
from .routes import NOINDEX, PAGES, _sync

router = APIRouter(include_in_schema=False)


@router.get("/docs/admin/review", response_class=HTMLResponse)
def review_page():
    return HTMLResponse((PAGES / "review.html").read_text(encoding="utf-8"), headers=NOINDEX)


@router.get("/api/docs/admin/review")
def review_queue(request: Request):
    who = auth.require(request)
    rows = []
    for d in passages.queue():
        rows.append({k: d.get(k) for k in ("id", "kind", "document", "section", "text", "source", "laws", "as_of", "drafted_by", "label",
                                           "draft_hash", "state", "decision", "changed_since", "ages_fast")}
                    | {"official_text": passages.official_text(d), "problems": passages.problems(d, d["text"])})
    st = freshness.data()
    return JSONResponse({"user": who, "passages": rows, "live": passages.enabled(), "changes": freshness.pending(),
                         "checked_at": st["checked_at"], "github": github.info(),
                         "demo": {"available": config.FEATURE_DEMO_REPLAY, "on": freshness.demo() is not None}}, headers=NOINDEX)


@router.post("/api/docs/admin/review/{draft_id}")
async def review_decide(draft_id: str, request: Request):
    who = auth.require(request)
    body = await request.json()
    try:
        entry = passages.decide(draft_id, str(body.get("action") or ""), who["name"], str(body.get("draft_hash") or ""),
                                body.get("text") if isinstance(body.get("text"), str) else None, str(body.get("note") or ""))
    except passages.ReviewError as e:
        raise HTTPException(400, str(e))
    store.audit(who["name"], f"passage {entry['state']}", draft_id)
    synced = _sync(passages.APPROVALS_PATH, passages.APPROVALS.read_text(encoding="utf-8"),
                   f"review: {draft_id} {entry['state']} (by {who['name']})")
    return {"decision": entry, "github": synced}


@router.post("/api/docs/admin/demo")
async def demo_switch(request: Request):
    """Start or end the sample fee change in this browser. Approve and Reject both just end it."""
    who = auth.require(request)
    if not config.FEATURE_DEMO_REPLAY:
        raise HTTPException(404, "The demo is switched off (FEATURE_DEMO_REPLAY).")
    on = bool((await request.json()).get("on"))
    resp = JSONResponse({"on": on})
    if on:
        resp.set_cookie(freshness.DEMO_COOKIE, "1", max_age=freshness.DEMO_S, httponly=True, samesite="strict", secure=auth.is_https(request), path="/")
    else:
        resp.delete_cookie(freshness.DEMO_COOKIE, path="/")
    store.audit(who["name"], "demo change " + ("started" if on else "ended"))
    return resp


@router.get("/api/docs/admin/questions")
def question_queue(request: Request):
    auth.require(request)
    return JSONResponse({"on": config.FEATURE_PUBLIC_QA, "waiting": public_qa.waiting(), "public": public_qa.published()}, headers=NOINDEX)


@router.post("/api/docs/admin/questions/{question_id}")
async def question_decide(question_id: str, request: Request):
    """draft: AI check and an answer from our sources. approve: public from now on. reject: the text is erased."""
    who = auth.require(request)
    body = await request.json()
    action = body.get("action")
    try:
        if action == "draft":
            return {"question": await run_in_threadpool(public_qa.draft, question_id)}
        if action == "approve":
            public_qa.approve(question_id, str(body.get("question") or ""), str(body.get("answer") or ""),
                              [str(u) for u in body.get("sources") or []], who["name"])
        elif action == "reject":
            public_qa.reject(question_id)
        elif action == "unpublish":
            public_qa.unpublish(question_id)
        else:
            raise HTTPException(400, "unknown action")
    except public_qa.QuestionError as e:
        raise HTTPException(400, str(e))
    store.audit(who["name"], f"public question {action}", question_id)
    synced = None if action == "reject" else _sync(public_qa.PUBLIC_PATH, public_qa.published_text(), f"public question: {action} (by {who['name']})")
    return {"ok": True, "github": synced}
