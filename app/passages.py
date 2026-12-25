"""Plain-Bangla passages that wait for a person, and what that person decided.

data/official/drafts.json      the queue, written by tools/draft_passages.py
data/official/approvals.json   who approved, edited or rejected what, and when

Only an approved passage reaches the assistant, always with a label. An approval holds for one exact
text: if the draft changes later, the passage waits again. On the server the decisions are also
committed to GitHub when DOCS_GITHUB_REPO and DOCS_GITHUB_TOKEN are set; on a computer the file is in
the repository, so you approve and commit.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timedelta, timezone

from . import config, numbers_check, official

DRAFTS = official.OFFICIAL / "drafts.json"
APPROVALS = official.OFFICIAL / "approvals.json"
APPROVALS_PATH = "data/official/approvals.json"  # inside the repository
BD = timezone(timedelta(hours=6))
LABELS = {"official": "আইনজীবীর যাচাই বাকি", "foreign_official": "বিদেশি সরকারি বা আইএলও সূত্র, আইনজীবীর যাচাই বাকি",
          "news": "সরকারি সূত্র নয়", "secondary": "সরকারি সূত্র নয়"}
MAX_CHARS = 900
_lock = threading.RLock()


class ReviewError(ValueError):
    pass


def _read(path, empty: dict) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty


def text_hash(section: str, text: str, source: str) -> str:
    return hashlib.sha256(f"{section}\n{text}\n{source}".encode()).hexdigest()[:16]


def drafts() -> list[dict]:
    return _read(DRAFTS, {"drafts": []})["drafts"]


def decisions() -> dict[str, dict]:
    return _read(APPROVALS, {"decisions": {}})["decisions"]


def official_text(d: dict) -> str:
    laws = official.sections()
    return "\n\n".join("\n".join([f"ধারা {s['section_bn']}: {s['title']}", s["text"], *s.get("amendments", [])])
                       for n in d["laws"] if (s := laws.get(n)))


def problems(d: dict, text: str) -> list[str]:
    """What stops this text from being approved. Figures can only be checked for the law."""
    out = []
    if not text.strip():
        out.append("the text is empty")
    if len(text) > MAX_CHARS:
        out.append(f"longer than {MAX_CHARS} characters")
    if d["kind"] == "official":
        nos = {official.sections()[n]["section_bn"] for n in d["laws"] if n in official.sections()}
        # the years of the amending Acts and our own helpline number are not figures of the law
        out += numbers_check.problems(f"{d['section']}। {text}", official_text(d) + "\n২০২৩ ২০২৬ ১৬১৩৫", nos)
    return out


def queue() -> list[dict]:
    """Every draft with its state: waiting, approved or rejected."""
    done, out = decisions(), []
    for d in drafts():
        h, last = text_hash(d["section"], d["text"], d["source"]), done.get(d["id"])
        current = last if last and last.get("draft_hash") == h else None
        out.append({**d, "draft_hash": h, "state": current["state"] if current else "waiting", "decision": current,
                    "changed_since": bool(last and not current), "label": LABELS[d["kind"]]})
    return out


def live() -> list[dict]:
    """Approved passages, with the text the person approved."""
    return [{**d, "text": d["decision"]["text"]} for d in queue() if d["state"] == "approved"]


def decide(draft_id: str, action: str, by: str, draft_hash: str, text: str | None = None, note: str = "") -> dict:
    """Record approve or reject. `draft_hash` is the version the person was looking at."""
    if action not in ("approve", "reject", "undo"):
        raise ReviewError("unknown action")
    with _lock:
        d = next((x for x in queue() if x["id"] == draft_id), None)
        if d is None:
            raise ReviewError("no such passage")
        if d["draft_hash"] != draft_hash:
            raise ReviewError("this passage changed after you opened the page: reload and read it again")
        final = numbers_check.unicodedata.normalize("NFC", (text if text is not None else d["text"]).strip())
        if action == "approve" and (probs := problems(d, final)):
            raise ReviewError("cannot approve: " + "; ".join(probs))
        data = _read(APPROVALS, {"decisions": {}, "history": []})
        entry = {"state": {"approve": "approved", "reject": "rejected", "undo": "waiting"}[action], "by": by[:40],
                 "at": datetime.now(BD).isoformat(timespec="seconds"), "draft_hash": draft_hash,
                 "edited": final != numbers_check.unicodedata.normalize("NFC", d["text"]), "text": final if action == "approve" else "", "note": note[:300]}
        data["decisions"][draft_id] = entry
        data.setdefault("history", []).append({"id": draft_id, **{k: entry[k] for k in ("state", "by", "at", "edited", "note")}})
        tmp = APPROVALS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, APPROVALS)
    refresh()
    return entry


def refresh() -> None:
    from . import rag
    rag.get_index.cache_clear()
    rag._faq_targets.cache_clear()


def enabled() -> bool:
    return config.FEATURE_REVIEWED_PASSAGES
