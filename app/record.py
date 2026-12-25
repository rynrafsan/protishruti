"""Protishruti Record: tamper-evident evidence of what was promised and what was found.

Each record stores the SHA-256 of its canonical JSON plus the previous record's hash
(a simple hash chain). Changing any old record breaks every later hash.
New records go into the encrypted vault (app/privacy_kit/vault.py): 30-day expiry, erasable, and the chain
still verifies after a record is erased. Older plain records stay readable and are still verified.
Upgrade path: add an RFC 3161 trusted timestamp or OpenTimestamps proof per record.
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import re
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone

from . import config
from .privacy_kit.vault import RecordVault, master_key_from_env
from .schema import CheckResult

log = logging.getLogger("protishruti")
CHAIN = config.RECORDS_DIR / "chain.json"
LEGACY_ID, VAULT_ID = r"[0-9a-f]{12}", r"[A-Za-z0-9_-]{32}"


# ---------------------------------------------------------------- the encrypted vault
class _Vault:
    """One vault per records folder, with who owns which record (keyed hashes only)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.vault: RecordVault | None = None
        self.where = None
        self.key_kind = "none"
        self.purged = 0.0

    def open(self) -> RecordVault:
        with self.lock:
            where = config.RECORDS_DIR / "vault"
            if self.vault is None or self.where != where:
                try:
                    key, self.key_kind = master_key_from_env(), "set"
                except Exception:  # fail closed: a random key means the records die with this process, never plain text
                    key, self.key_kind = secrets.token_bytes(32), "temporary"
                    log.warning("RECORD_MASTER_KEY is not set (or not valid): records can only be opened until the next restart")
                self.vault, self.where, self.purged = RecordVault(where, key, ttl_days=config.RECORD_TTL_DAYS), where, 0.0
            v = self.vault
            if time.time() - self.purged > 6 * 3600:
                self.purged = time.time()
                try:
                    v.purge_expired()
                except ValueError:
                    log.error("The record vault is damaged and could not be purged")
            return v

    def _owners(self) -> dict:
        try:
            return json.loads((self.where / "owners.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_owners(self, d: dict) -> None:
        tmp = self.where / "owners.tmp"
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(tmp, self.where / "owners.json")

    def own(self, owner: str, token: str) -> None:
        with self.lock:
            d = self._owners()
            d.setdefault(owner, []).append(RecordVault._id_hash(token))
            self._save_owners(d)

    def erase_owner(self, owner: str) -> int:
        v = self.open()
        with self.lock:
            d = self._owners()
            ids = d.pop(owner, [])
            if ids:
                self._save_owners(d)
        return v._erase_ids(ids)


_store = _Vault()


def key_kind() -> str:
    """"set" when records survive a restart, "temporary" when RECORD_MASTER_KEY is missing."""
    if config.RECORD_VAULT:
        _store.open()
    return _store.key_kind


def count() -> int:
    """How many records can still be opened."""
    plain = len([p for p in config.RECORDS_DIR.glob("*.json") if re.fullmatch(LEGACY_ID, p.stem)])
    try:
        return plain + (_store.open().live_count() if config.RECORD_VAULT else 0)
    except ValueError:
        return plain


def erase(record_id: str) -> bool:
    """Destroy one record's key. Old plain records cannot be erased without breaking the chain."""
    return bool(re.fullmatch(VAULT_ID, record_id)) and _store.open().erase(record_id)


def erase_owner(owner: str) -> int:
    return _store.erase_owner(owner)


def load(record_id: str) -> dict | None:
    """The record's body, from the vault or from an older plain file; None if unknown, erased or expired."""
    if re.fullmatch(LEGACY_ID, record_id):
        return _read_record(record_id)
    if not re.fullmatch(VAULT_ID, record_id):
        return None
    try:
        v = _store.open()
        body, link = v.get(record_id), v.entry(record_id)
    except (ValueError, KeyError):
        return None
    if not body or not link:
        return None
    return {**body, "record_id": record_id, "hash": link["hash"], "prev_hash": link["prev"],
            "expires_utc": datetime.fromtimestamp(link["expires"], timezone.utc).isoformat(timespec="seconds")}


def _canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _read_chain() -> list[dict] | None:
    """The chain, [] before the first record, or None when the file is damaged."""
    if not CHAIN.exists():
        return []
    try:
        chain = json.loads(CHAIN.read_text(encoding="utf-8"))
        return chain if all(link["record_id"] and link["hash"] for link in chain) else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _read_record(record_id: str) -> dict | None:
    try:
        body = json.loads((config.RECORDS_DIR / f"{record_id}.json").read_text(encoding="utf-8"))
        return body if body["hash"] and body["prev_hash"] and body["result"] else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def exists(record_id: str) -> bool:
    """True for a readable record (not for chain.json, which sits in the same folder)."""
    return load(record_id) is not None


def _hashes(attachments: dict[str, bytes | str]) -> dict[str, str]:
    """SHA-256 per file; a channel may pass the hash itself and drop the file at once."""
    return {n: b if isinstance(b, str) else hashlib.sha256(b).hexdigest() for n, b in attachments.items()}


def save_record(result: CheckResult, attachments: dict[str, bytes | str], owner: str | None = None) -> tuple[str, str]:
    if config.RECORD_VAULT:
        v = _store.open()
        token = v.add({"created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       "attachments_sha256": _hashes(attachments),
                       "result": result.model_dump(exclude={"record_id", "record_hash"})})
        if owner:
            _store.own(owner, token)
        return token, v.entry(token)["hash"]
    chain = _read_chain()
    if chain is None:  # keep the damaged file as evidence; verify_chain() goes on reporting it
        CHAIN.rename(CHAIN.with_name(f"chain.damaged-{uuid.uuid4().hex[:8]}"))
        chain = []
    rid = uuid.uuid4().hex[:12]
    body = {
        "record_id": rid,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prev_hash": chain[-1]["hash"] if chain else "0" * 64,
        "attachments_sha256": _hashes(attachments),
        "result": result.model_dump(exclude={"record_id", "record_hash"}),
    }
    digest = hashlib.sha256(_canonical(body)).hexdigest()
    body["hash"] = digest
    (config.RECORDS_DIR / f"{rid}.json").write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    chain.append({"record_id": rid, "hash": digest, "prev_hash": body["prev_hash"]})
    CHAIN.write_text(json.dumps(chain, indent=2), encoding="utf-8")
    return rid, digest


def verify_chain() -> bool:
    """False when a record was changed, or when a record or the chain file is missing or damaged."""
    chain = _read_chain()
    if chain is None or any(CHAIN.parent.glob("chain.damaged-*")):
        return False
    prev = "0" * 64
    for link in chain:
        body = _read_record(link["record_id"])
        if body is None:
            return False
        stored = body.pop("hash")
        if body["prev_hash"] != prev or hashlib.sha256(_canonical(body)).hexdigest() != stored:
            return False
        prev = stored
    if not (config.RECORDS_DIR / "vault" / "chain.json").exists():
        return True
    try:
        return _store.open().verify_chain()
    except (ValueError, KeyError, TypeError):
        return False


SEVERITY_BN = {"critical": "গুরুতর", "warning": "সতর্কতা", "info": "তথ্য"}


def render_html(record_id: str) -> str:
    """Printable record page, styled like the main site (and fine on paper)."""
    body = load(record_id)
    r = body["result"]
    e = html.escape
    flags = "".join(
        f"""<div class="flag {e(f['severity'])}"><div class="sev">{e(SEVERITY_BN.get(f['severity'], f['severity']))}
        <small>{e(f['rule_id'])}</small></div><div><b>{e(f['title_bn'])}</b><br><span class="en">{e(f['title_en'])}</span>
        <dl>{f"<dt>যা বলা হয়েছিল</dt><dd>{e(str(f['promised']))}</dd>" if f.get('promised') else ''}
        {f"<dt>যা পাওয়া গেছে</dt><dd>{e(str(f['found']))}</dd>" if f.get('found') else ''}
        <dt>সূত্র</dt><dd>{e(f['source'])}</dd>
        {f"<dt>আইন কী বলে</dt><dd>{e(f['law_bn'])}</dd>" if f.get('law_bn') else ''}
        {f"<dt>এখন যা করবেন</dt><dd>{e(f['action_bn'])}</dd>" if f.get('action_bn') else ''}
        {("<dt>যাচাই করা সূত্র</dt><dd>" + "; ".join(f"{e(r['section'])} ({e(r['source'])})" for r in f.get('refs', [])) + "</dd>") if f.get('refs') else ''}</dl></div></div>"""
        for f in r["flags"]) or "<p>দেখানো কাগজে অমিল পাওয়া যায়নি। এর মানে চাকরিটি নিরাপদ, তা নয়।</p>"
    delete = ("" if re.fullmatch(LEGACY_ID, record_id) else f"""
<button style="background:#fff;color:var(--red);border:1px solid var(--red);margin-left:8px" onclick="if(confirm('রেকর্ডটি মুছলে আর ফেরত আনা যাবে না। মুছবেন?'))fetch('/api/records/{e(record_id)}',{{method:'DELETE'}}).then(r=>{{document.querySelector('main').textContent=r.ok?'রেকর্ড মুছে দেওয়া হয়েছে।':'মোছা যায়নি। আবার চেষ্টা করুন।'}})">রেকর্ড মুছুন</button>
<p class="en">রেকর্ডটি {e((body.get('expires_utc') or '')[:10])} তারিখের পর নিজে থেকেই মুছে যাবে।</p>""")
    atts = "".join(f"<li>{e(n)}<code>{h}</code></li>" for n, h in body["attachments_sha256"].items())
    heard = (f"<h2>যা শোনা বা পড়া হয়েছে</h2><blockquote>{e(r['transcript'])}</blockquote>"
             if r.get("transcript") else "")
    return f"""<!doctype html><html lang="bn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>প্রতিশ্রুতি রেকর্ড {e(record_id)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hind+Siliguri:wght@400;600;700&family=IBM+Plex+Mono:wght@500&family=Tiro+Bangla&display=swap" rel="stylesheet">
<style>
:root{{--green:#0E4B3B;--paper:#F7F9F6;--ink:#1F2D28;--muted:#5B6B65;--line:#CFD9D3;--red:#C0262D;--violet:#5D3A9B;--gold:#C8A456}}
*{{box-sizing:border-box}}body{{margin:0;background:#E9EFEB;color:var(--ink);font:16px/1.65 'Hind Siliguri','Noto Sans Bengali',system-ui,sans-serif}}
.sheet{{max-width:860px;margin:24px auto;background:var(--paper);border:1px solid var(--line);position:relative;overflow:hidden}}
.sheet::after{{content:'PROTOTYPE · SYNTHETIC DATA';position:absolute;top:42%;left:-10%;right:-10%;text-align:center;transform:rotate(-18deg);
font:700 64px/1 'Hind Siliguri',sans-serif;color:rgba(192,38,45,.07);pointer-events:none}}
header{{background:var(--green);color:#fff;padding:22px 28px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:end}}
header .logo{{flex:none;align-self:center;border-radius:11px;box-shadow:0 0 0 1px rgba(200,164,86,.45)}}header h1{{font:400 30px/1.2 'Tiro Bangla',serif;margin:0}}header p{{margin:2px 0 0;color:#cfe1d8;font-size:14px}}
.id{{font:500 13px/1.4 'IBM Plex Mono',monospace;color:var(--gold);text-align:right}}
main{{padding:8px 28px 28px}}h2{{font:400 21px/1.3 'Tiro Bangla',serif;margin:26px 0 10px;color:var(--green)}}
.note{{background:#fff;border:1px dashed var(--red);color:var(--red);padding:8px 12px;font-size:14px;margin-top:18px}}
.flag{{display:grid;grid-template-columns:96px 1fr;gap:14px;border-left:5px solid var(--line);background:#fff;padding:12px 14px;margin:10px 0}}
.flag.critical{{border-color:var(--red)}}.flag.warning{{border-color:var(--violet)}}.flag.info{{border-color:var(--green)}}
.sev{{font-weight:700}}.critical .sev{{color:var(--red)}}.warning .sev{{color:var(--violet)}}.info .sev{{color:var(--green)}}
.sev small{{display:block;font:500 12px 'IBM Plex Mono',monospace;color:var(--muted)}}.en{{color:var(--muted);font-size:14px}}
dl{{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;margin:8px 0 0;font-size:14px}}dt{{color:var(--muted)}}dd{{margin:0}}
blockquote{{margin:0;padding:10px 14px;border-left:3px solid var(--gold);background:#fff}}
pre{{white-space:pre-wrap;font:inherit;background:#fff;border:1px solid var(--line);padding:14px;margin:0}}
ul{{padding-left:20px}}li code,.hash code{{display:block;font:500 12px/1.5 'IBM Plex Mono',monospace;word-break:break-all;color:var(--muted)}}
.hash{{border-top:2px dashed var(--line);margin-top:26px;padding-top:14px}}
.actions{{margin-top:18px}}button{{font:600 15px 'Hind Siliguri',sans-serif;background:var(--green);color:#fff;border:0;padding:10px 18px;cursor:pointer}}
@media print{{body{{background:#fff}}.sheet{{margin:0;border:0}}.actions{{display:none}}header{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
@media (max-width:560px){{header,main{{padding-left:16px;padding-right:16px}}.flag{{grid-template-columns:1fr}}}}
</style></head><body><div class="sheet">
<header><img class="logo" src="/brand/icon.svg" width="48" height="48" alt=""><div style="flex:1"><h1>প্রতিশ্রুতি রেকর্ড</h1><p>Protishruti Record. Legal information, not legal advice.</p></div>
<div class="id">{e(record_id)}<br>{e(body['created_utc'])} UTC</div></header>
<main><p class="note">প্রোটোটাইপ: শুধু নমুনা (SYNTHETIC) তথ্য। Prototype with synthetic data only.</p>
{heard}<h2>অমিল ও সতর্কতা</h2>{flags}
<h2>সহজ ভাষায় ব্যাখ্যা</h2><pre>{e(r['explanation_bn'])}</pre>
<h2>যা যাচাই করা যায়নি</h2><ul>{''.join(f'<li>{e(x)}</li>' for x in r['not_checked'])}</ul>
<h2>প্রমাণের আঙুলের ছাপ</h2><ul>{atts or '<li>কোনো ফাইল নেই · no files</li>'}</ul>
<div class="hash"><b>রেকর্ড হ্যাশ (SHA-256)</b><code>{e(body['hash'])}</code>
<b>আগের রেকর্ডের হ্যাশ</b><code>{e(body['prev_hash'])}</code>
<p class="en">প্রতিটি রেকর্ড আগেরটির হ্যাশের সাথে জোড়া। পরিবর্তন করলে ধরা পড়ে।
Each record is chained to the previous one, so a later change breaks the chain.</p></div>
<div class="actions"><button onclick="print()">প্রিন্ট বা PDF সেভ করুন</button>{delete}</div>
</main></div></body></html>"""
