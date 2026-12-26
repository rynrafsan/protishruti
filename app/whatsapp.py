"""WhatsApp Cloud API channel (Phase 2).

Flow: worker sends voice notes / text (the promise) and photos (documents), then types "check"; or picks from the
menu (app/chat_menu.py), shown as WhatsApp buttons and lists.
Meta requires the webhook to answer within ~10 s, so we reply 200 at once and do the work
in a background task, then send the result as a new message.

Setup (see README, Phase 6): create a Meta app, add WhatsApp, use the free test number
(up to 5 verified recipients), set WA_VERIFY_TOKEN / WA_ACCESS_TOKEN / WA_PHONE_NUMBER_ID,
and point the webhook to https://<your-domain>/whatsapp/webhook.
The conversation itself is in app/chat.py; this file only talks to WhatsApp.
"""
from __future__ import annotations

import asyncio
import logging
import os
from collections import OrderedDict
from functools import lru_cache
from weakref import WeakValueDictionary

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from starlette.concurrency import run_in_threadpool

from . import chat, config, privacy
from .chat import HELP

log = logging.getLogger("protishruti")
router = APIRouter(prefix="/whatsapp")
VERIFY_TOKEN = os.getenv("WA_VERIFY_TOKEN", "")
ACCESS_TOKEN = os.getenv("WA_ACCESS_TOKEN", "")
PHONE_ID = os.getenv("WA_PHONE_NUMBER_ID", "")
GRAPH = f"https://graph.facebook.com/{os.getenv('WA_API_VERSION', 'v22.0')}"
MAX_TEXT, MAX_BODY = 4000, 1024  # characters: a plain message, and the text above buttons or a list
_seen: OrderedDict[str, None] = OrderedDict()  # Meta sends a message again when it is unsure we got it
_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()  # one person's messages are answered in order


@router.get("/webhook")
def verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and VERIFY_TOKEN and q.get("hub.verify_token") == VERIFY_TOKEN:
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "verification failed")


def _is_new(msg: dict) -> bool:
    if not msg.get("id"):
        return True
    ref = privacy.person(msg["id"])  # hashed: a WhatsApp message id has the phone number inside
    if ref in _seen:
        return False
    _seen[ref] = None
    while len(_seen) > 2000:
        _seen.popitem(last=False)
    return True


@router.post("/webhook", dependencies=[Depends(privacy.meta_signature)])
async def receive(request: Request, background: BackgroundTasks):
    body = await request.json()
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []):
                if _is_new(msg):
                    background.add_task(handle_message, msg)
    return {"ok": True}  # answer fast; work happens in the background


# ---------------------------------------------------------------- sending
def split(text: str, size: int = MAX_TEXT) -> list[str]:
    """A long answer as several messages, cut between paragraphs, then lines, then words."""
    out = []
    while len(text) > size:
        cut = next((i for mark in ("\n\n", "\n", " ") if (i := text.rfind(mark, size // 2, size)) > 0), size)
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return out + [text] if text else out


def choices(body: str, options) -> dict:
    """Up to three short choices are buttons; more, or with a description, are a list."""
    if len(options) <= 3 and all(len(o.title) <= 20 and not o.desc for o in options):
        return {"type": "button", "body": {"text": body},
                "action": {"buttons": [{"type": "reply", "reply": {"id": o.id, "title": o.title}} for o in options]}}
    rows = [{"id": o.id, "title": o.title[:24], **({"description": o.desc[:72]} if o.desc else {})} for o in options[:10]]
    return {"type": "list", "body": {"text": body}, "action": {"button": "বেছে নিন", "sections": [{"title": "বেছে নিন", "rows": rows}]}}


@lru_cache(maxsize=1)
def _tls():
    """Loading the certificates takes a third of a second, more on a small server: do it once."""
    return httpx.create_ssl_context()


async def _post(c: httpx.AsyncClient, to: str, kind: str, content: dict) -> bool:
    r = await c.post(f"{GRAPH}/{PHONE_ID}/messages", headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
                     json={"messaging_product": "whatsapp", "to": to, "type": kind, kind: content})
    if r.status_code >= 400:
        log.error("WhatsApp did not take a %s message: %s", kind, r.status_code)
    return r.status_code < 400


async def send_text(to: str, text: str):
    """Send an answer. A chat_menu.Reply also carries choices, shown under its last part."""
    options = getattr(text, "options", ())
    parts = split(str(text))
    last = None
    if options:
        last = parts.pop() if len(parts[-1]) <= MAX_BODY else "এরপর কী করবেন?"
    async with httpx.AsyncClient(timeout=30, verify=_tls()) as c:
        for p in parts:
            await _post(c, to, "text", {"body": p})
        if last and not await _post(c, to, "interactive", choices(last, options)):
            typed = "\n".join(f"{i}. {o.title}" for i, o in enumerate(options, 1))
            await _post(c, to, "text", {"body": f"{last}\n\nনম্বর লিখে পাঠান:\n{typed}"[:MAX_TEXT]})


# ---------------------------------------------------------------- receiving
class TooBig(Exception):
    pass


async def download_media(media_id: str) -> tuple[bytes, str]:
    async with httpx.AsyncClient(timeout=60, verify=_tls()) as c:
        meta = (await c.get(f"{GRAPH}/{media_id}", headers={"Authorization": f"Bearer {ACCESS_TOKEN}"})).json()
        if int(meta.get("file_size") or 0) > config.MAX_UPLOAD_MB * 1024 * 1024:
            raise TooBig
        data = await c.get(meta["url"], headers={"Authorization": f"Bearer {ACCESS_TOKEN}"})
        data.raise_for_status()
        return data.content, meta.get("mime_type", "application/octet-stream")


async def _answer(user: str, msg: dict) -> str:
    """The chat functions wait for the AI, so they run beside the event loop and never block the website."""
    kind = msg.get("type")
    if kind in ("audio", "image", "document") and not chat.may_upload(user):
        return chat.consent_text()  # asked before the file is even downloaded
    if kind == "text":
        return await run_in_threadpool(chat.on_text, user, msg["text"]["body"])
    if kind == "interactive":
        i = msg["interactive"]
        return await run_in_threadpool(chat.on_choice, user, (i.get("button_reply") or i.get("list_reply") or {}).get("id", ""))
    if kind == "audio":
        data, _ = await download_media(msg["audio"]["id"])
        return await run_in_threadpool(chat.on_voice, user, msg["audio"]["id"], data)
    if kind in ("image", "document"):
        media = msg[kind]
        data, mime = await download_media(media["id"])
        return await run_in_threadpool(chat.on_file, user, media["id"], data, media.get("filename", "photo.jpg"), mime)
    return await run_in_threadpool(chat.on_text, user, "help") if config.FEATURE_CHAT_MENU else HELP


async def handle_message(msg: dict):
    number = msg["from"]  # used only to send the reply; everything else knows the person by a keyed hash
    user = privacy.person(number)
    lock = _locks.get(user)
    if lock is None:
        lock = _locks[user] = asyncio.Lock()
    async with lock:
        try:
            await send_text(number, await _answer(user, msg))
        except TooBig:
            await send_text(number, privacy.TOO_BIG)
        except Exception as e:  # never leave the user hanging
            log.error("A WhatsApp message could not be answered: %s", type(e).__name__)
            await send_text(number, chat.on_error(e))
