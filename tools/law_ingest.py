"""Copy the law from official sites into data/official/. Safe to run again.

    python tools/law_ingest.py            fetch what is missing, then extract and check
    python tools/law_ingest.py --refresh  fetch everything again
    python tools/law_ingest.py --offline  only extract again from the saved originals

Originals: data/official/raw/ (page as served + URL, time, SHA-256).
Sections:  data/official/laws/<act>/<section>.json, the exact Bangla text. No AI is used here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bs4 import BeautifulSoup  # noqa: E402

from tools import official_fetch as of  # noqa: E402

LAWS = of.OFFICIAL / "laws"
BN = "০১২৩৪৫৬৭৮৯"
TO_ASCII = str.maketrans(BN, "0123456789")
SUFFIX = {"ক": "A", "খ": "B", "গ": "C", "ঘ": "D"}
MOJIBAKE = re.compile(r"\ufffd|Ã|à¦|à§|[\u0080-\u009f]")


# Defects on the official page itself, repaired one known word at a time and written in the file ("repairs").
KNOWN_DEFECTS = {("act-1131", "43"): [("ল\x8dঘন", "লঙ্ঘন")]}


def tidy(text: str) -> str:
    """Same words, one space between them. Nothing else is changed."""
    text = unicodedata.normalize("NFC", text.replace("\xa0", " "))
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def section_id(bn: str) -> str:
    """৩৫ক -> 35A"""
    m = re.fullmatch(r"([০-৯]+)([ক-ঘ]?)", bn)
    if not m:
        raise ValueError(f"not a section number: {bn!r}")
    return m.group(1).translate(TO_ASCII) + SUFFIX.get(m.group(2), "")


def section_links(index_html: str, base: str) -> list[dict]:
    soup = BeautifulSoup(index_html, "html.parser")
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        m = re.match(r"\s*([০-৯]+[ক-ঘ]?)\s*।\s*(.+)", a.get_text(" ", strip=True), re.S)
        if "/section-" in a["href"] and m and a["href"] not in seen:
            seen.add(a["href"])
            out.append({"section_bn": m.group(1), "section": section_id(m.group(1)),
                        "title": tidy(m.group(2)).rstrip("।"), "url": urljoin(base, a["href"])})
    return out


def block_text(node) -> str:
    """Text of a section; the site marks line breaks with <div class="clbr"> and <br>."""
    for x in node.select("div.clbr, br"):
        x.replace_with("\n")
    for x in node.find_all(["div", "p", "tr"]):
        x.append("\n")
    return tidy(node.get_text(""))


def parse_section(page_html: str) -> dict:
    soup = BeautifulSoup(page_html, "html.parser")
    body, head = soup.select_one(".txt-details"), soup.select_one(".txt-head")
    if body is None or head is None:
        raise ValueError("the section text was not found on the page")
    chapter = " ".join(tidy(x.get_text(" ")) for x in soup.select(".act-chapter-no, .act-chapter-name"))
    notes = [tidy(li.get_text(" ")).replace("\n", " ") for li in soup.select(".footnoteListAll li")]
    act = soup.select_one("#page-content h3") or soup.select_one("h3")
    return {"act": tidy(act.get_text(" ")).replace("\n", " ") if act else "", "chapter": chapter,
            "title": tidy(head.get_text(" ")).replace("\n", " ").rstrip("।"), "text": block_text(body),
            "amendments": [n for n in notes if n]}


def problems(sec: dict, expected_bn: str) -> list[str]:
    """Reasons not to trust an extraction."""
    t = sec["text"]
    out = []
    if len(t) < 25:
        out.append("empty or very short text")
    if MOJIBAKE.search(t + sec["title"]):
        out.append("broken letters")
    bengali = sum("\u0980" <= c <= "\u09ff" for c in t)
    if t and bengali / max(1, len(re.sub(r"[\s\d.,;:()\[\]“”\"'।-]", "", t))) < 0.8:
        out.append("not mostly Bangla")
    if not re.match(rf"[^ক-হ]*?{expected_bn}\s*।", re.sub(r"\s+", "", t[:60])):
        out.append(f"text does not start with section {expected_bn}")
    return out


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def page(f, page_id: str, url: str, refresh: bool, log: list) -> tuple[bytes, dict] | None:
    have = of.load_raw(page_id)
    if have and not refresh or f is None:
        return have
    for attempt in range(2):
        try:
            body, ctype, final = f.get(url)
            print("fetched", page_id, len(body), flush=True)
            return body, of.save_raw(page_id, body, final, ctype)
        except of.FetchError as e:
            err = str(e)
            print("  retry" if attempt == 0 else "  FAILED", page_id, err, flush=True)
    log.append({"id": page_id, "url": url, "error": err})
    return have


def ingest_act(f, law: dict, refresh: bool, log: list) -> list[dict]:
    act_id = law["id"]
    got = page(f, act_id + "/index", law["url"], refresh, log)
    if not got:
        return []
    links = section_links(of.decode(got[0]), law["url"])
    rows = []
    for ln in links:
        raw = page(f, f"{act_id}/{ln['section']}", ln["url"], refresh, log)
        if not raw:
            continue
        repairs: list[str] = []
        try:
            sec = parse_section(of.decode(raw[0]))
            for wrong, right in KNOWN_DEFECTS.get((act_id, ln["section"]), []):
                if wrong in sec["text"]:
                    sec["text"] = sec["text"].replace(wrong, right)
                    repairs.append(f"control character in the official page removed: {right}")
            bad = problems(sec, ln["section_bn"])
        except (ValueError, UnicodeDecodeError) as e:
            sec, bad = {"act": law["title"], "chapter": "", "title": ln["title"], "text": "", "amendments": []}, [str(e)]
        rec = {"act_id": act_id, "act": sec["act"], "section": ln["section"], "section_bn": ln["section_bn"],
               "title": sec["title"] or ln["title"], "chapter": sec["chapter"], "text": sec["text"],
               "amendments": sec["amendments"], "url": ln["url"], "fetched_at": raw[1]["fetched_at"],
               "raw_sha256": raw[1]["sha256"], "content_hash": content_hash(sec["text"]),
               "status": "rejected: " + "; ".join(bad) if bad else "exact_text"}
        if repairs:
            rec["repairs"] = repairs
        write_json(LAWS / act_id / f"{ln['section']}.json", rec)
        rows.append(rec)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    reg, log = of.registry(), []
    f = None if a.offline else of.Fetcher()
    summary = {"ran_at": of.now_iso(), "acts": {}}
    for law in reg["laws"]:
        if law.get("type") == "index":
            rows = ingest_act(f, law, a.refresh, log)
            bad = [r["section"] for r in rows if r["status"] != "exact_text"]
            summary["acts"][law["id"]] = {"sections": len(rows), "rejected": bad}
        else:
            page(f, law["id"], law["url"], a.refresh, log)
    for n in reg["notices"]:
        page(f, "notice/" + n["id"], n["url"], a.refresh, log)
    for w in reg["watch_lists"]:
        if w["id"] != "agency-licences":  # needs permission before reading (see sources.json)
            page(f, "list/" + w["id"], w["url"], a.refresh, log)
    summary["not_reachable"] = log
    write_json(of.OFFICIAL / "ingest_report.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 1 if any(v["rejected"] for v in summary["acts"].values()) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
