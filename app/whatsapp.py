"""WhatsApp Cloud API channel (Phase 2).

Flow: worker sends voice notes / text (the promise) and photos (documents), then types "check".
Meta requires the webhook to answer within ~10 s, so we reply 200 at once and do the work
in a background task, then send the result as a new message.

Setup (see README, Phase 2): create a Meta app, add WhatsApp, use the free test number
(up to 5 verified recipients), set WA_VERIFY_TOKEN / WA_ACCESS_TOKEN / WA_PHONE_NUMBER_ID,
and point the webhook to https://<your-domain>/whatsapp/webhook.
The conversation itself is in app/chat.py; this file only talks to WhatsApp.
"""
from __future__ import annotations

import os

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse

from . import chat, privacy
from .chat import HELP

router = APIRouter(prefix="/whatsapp")
VERIFY_TOKEN = os.getenv("WA_VERIFY_TOKEN", "")
ACCESS_TOKEN = os.getenv("WA_ACCESS_TOKEN", "")
PHONE_ID = os.getenv("WA_PHONE_NUMBER_ID", "")
GRAPH = f"https://graph.facebook.com/{os.getenv('WA_API_VERSION', 'v22.0')}"


@router.get("/webhook")
def verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and VERIFY_TOKEN and q.get("hub.verify_token") == VERIFY_TOKEN:
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "verification failed")


@router.post("/webhook", dependencies=[Depends(privacy.meta_signature)])
async def receive(request: Request, background: BackgroundTasks):
    body = await request.json()
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []):
                background.add_task(handle_message, msg)
    return {"ok": True}  # answer fast; work happens in the background


async def send_text(to: str, text: str):
    async with httpx.AsyncClient(timeout=30) as c:
        await c.post(f"{GRAPH}/{PHONE_ID}/messages",
                     headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
                     json={"messaging_product": "whatsapp", "to": to, "type": "text",
                           "text": {"body": text[:4000]}})


async def download_media(media_id: str) -> tuple[bytes, str]:
    async with httpx.AsyncClient(timeout=60) as c:
        meta = (await c.get(f"{GRAPH}/{media_id}", headers={"Authorization": f"Bearer {ACCESS_TOKEN}"})).json()
        data = await c.get(meta["url"], headers={"Authorization": f"Bearer {ACCESS_TOKEN}"})
        return data.content, meta.get("mime_type", "application/octet-stream")


async def handle_message(msg: dict):
    number = msg["from"]  # used only to send the reply; everything else knows the person by a keyed hash
    user = privacy.person(number)
    kind = msg.get("type")
    try:
        if kind in ("audio", "image", "document") and not chat.may_upload(user):
            reply = chat.CONSENT  # asked before the file is even downloaded
        elif kind == "text":
            reply = chat.on_text(user, msg["text"]["body"])
        elif kind == "audio":
            data, _ = await download_media(msg["audio"]["id"])
            reply = chat.on_voice(user, msg["audio"]["id"], data)
        elif kind in ("image", "document"):
            media = msg[kind]
            data, mime = await download_media(media["id"])
            reply = chat.on_file(user, media["id"], data, media.get("filename", "photo.jpg"), mime)
        else:
            reply = HELP
        await send_text(number, reply)
    except Exception as e:  # never leave the user hanging
        await send_text(number, chat.on_error(e))
