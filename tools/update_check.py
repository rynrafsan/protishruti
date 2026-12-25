"""Daily check of the official pages. Finds changes; never publishes one.

    python tools/update_check.py              check every page (about 5 minutes, one slow request at a time)
    python tools/update_check.py --quick      notices, lists and the key sections only (about 1 minute)
    python tools/update_check.py --baseline   rebuild data/official/approved.json from the saved originals

Compares each page with the copy a person approved:
- sections of the Act      data/official/laws/<act>/<section>.json
- notices and amendments   data/official/approved.json ("pages")
- notice lists             data/official/approved.json ("links"): only links never seen before count
Writes data/official/status.json (what the site shows) and, for a change, the proposed new copy in
data/official/proposed/ (not used by the site). tools/publish_status.py turns proposals into a pull
request, and merging it is the approval. A page that does not open, is empty, or has lost its text is
"unreachable", never a change. Everything read here is data: no text on a page can give an instruction.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urljoin

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bs4 import BeautifulSoup  # noqa: E402

from app import numbers_check  # noqa: E402
from tools import law_ingest as li, official_fetch as of  # noqa: E402

APPROVED = of.OFFICIAL / "approved.json"
STATUS = of.OFFICIAL / "status.json"
PROPOSED = of.OFFICIAL / "proposed"
ACT = "act-1131"
FEE_WORDS = ("অভিবাসন ব্যয়", "অভিবাসন ব্যয", "সার্ভিস চার্জ", "ফি", "খরচ")
LAW_WORDS = ("আইন", "বিধিমালা", "অধ্যাদেশ", "প্রজ্ঞাপন")
OTHER_WORDS = ("সতর্ক", "প্রতারণা", "সৌদি", "মালয়েশিয়া", "কাতার", "কুয়েত", "ওমান", "আমিরাত", "বাহরাইন", "সিঙ্গাপুর", "জাপান",
               "কোরিয়া", "জর্ডান", "রিক্রুটিং", "লাইসেন্স", "নোটিশ")
OUR_SECTIONS = ("21", "22", "26", "27", "28", "29", "31", "32", "33", "33A", "35", "35A", "41", "43")
NOISE = re.compile(r"হাল-নাগাদ|আর্কাইভ তারিখ|সর্বমোট ভিজিট|ভিজিটর|visitor|শেয়ার|প্রিন্ট", re.I)


class PageBroken(Exception):
    """The page opened but its text is not there. Treated like a page that did not open."""


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def has_word(title: str, words: tuple[str, ...]) -> list[str]:
    t = nfc(title)
    return [w for w in words if re.search(rf"(?<![\u0980-\u09FF]){re.escape(nfc(w))}" + (r"(?![\u0980-\u09FF])" if len(w) <= 3 else ""), t)]


# ---------------------------------------------------------------- the part of a page that matters
def notice_text(html: str) -> str:
    """Title, date, text and attached file names; no menus, counters or "last updated" lines."""
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one(".title-with-image-content-widget") or soup.select_one(".content-viewer-widget")
    if box is None:
        raise PageBroken("the notice was not found on the page")
    lines = [li.tidy(x) for x in box.get_text("\n").split("\n")]
    lines = [x for x in lines if x and not NOISE.search(nfc(x)) and not re.fullmatch(r"ফাইল\s*[০-৯0-9]*", x)]
    # drop the counted-down half-second noise of the page builder: the same line twice
    lines = [x for i, x in enumerate(lines) if x not in lines[:i]]
    files = sorted({m.rsplit("/", 1)[-1] for x in box.find_all(["img", "a", "iframe", "embed", "object"])
                    if (m := str(x.get("src") or x.get("href") or x.get("data") or "")) and "objectstorage" in m})
    if not lines:
        raise PageBroken("the notice is empty")
    return "\n".join([*lines, *(f"[file] {f}" for f in files)])


def act_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    parts = [li.block_text(x) for x in soup.select(".txt-head, .txt-details")]
    if not parts:  # a page that only lists its sections
        parts = [f"{x['section_bn']} {x['title']}" for x in li.section_links(html, "https://bdlaws.minlaw.gov.bd/")]
    text = "\n".join(p for p in parts if p)
    if len(text) < 100:
        raise PageBroken("the text of the Act was not found on the page")
    return text


def index_text(html: str) -> str:
    links = li.section_links(html, "https://bdlaws.minlaw.gov.bd/")
    if len(links) < 40:
        raise PageBroken(f"only {len(links)} sections on the index page")
    return "\n".join(f"{x['section_bn']} {x['title']}" for x in links)


def list_links(html: str, base: str) -> list[dict]:
    """Every notice linked from a list page: {url, title}."""
    soup, out = BeautifulSoup(html, "html.parser"), {}
    for a in soup.find_all("a", href=True):
        m = re.match(r"^(?:https?://[^/]+)?/pages/(?:notices|news)/(.+)$", a["href"])
        if not m:
            continue
        row = a.find_parent("tr")
        cell = row.select_one('[data-column="title"]') if row else None
        named = a.select_one(".notice-text[title]")
        title = (cell.get_text(" ") if cell else named["title"] if named else a.get_text(" ")).strip()
        if len(title) < 12:  # only "দেখুন": take the words from the address
            title = re.sub(r"(-[0-9a-z]{4,8})?-?[0-9a-f]{24}$", "", unquote(m.group(1))).replace("-", " ")
        url = urljoin(base, a["href"])
        out[url.rsplit("-", 1)[-1] if "-" in url else url] = {"url": url, "title": li.tidy(title).replace("\n", " ")[:300]}
    if not out:
        raise PageBroken("no notices on the list page")
    return list(out.values())


# ---------------------------------------------------------------- comparing
def diff_lines(old: str, new: str) -> tuple[str, str]:
    """Only the lines that differ, old and new."""
    a, b = re.split(r"\n|(?<=।)\s", old), re.split(r"\n|(?<=।)\s", new)
    o, n = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            o += a[i1:i2]
            n += b[j1:j2]
    return "\n".join(o), "\n".join(n)


def changed_figures(old: str, new: str) -> list[str]:
    a, b = numbers_check.pairs(old), numbers_check.pairs(new)
    show = lambda p: f"{p[0]:g} {p[1]} {p[2]}".strip()  # noqa: E731
    return sorted({show(x) for x in a if x not in b} | {show(x) for x in b if x not in a})


def uses_of(section: str) -> list[str]:
    """Where the site relies on this section, so the person approving knows what else to read."""
    out = [f"card on the website and in the app: section {section}"] if section in OUR_SECTIONS else []
    drafts = json.loads((of.OFFICIAL / "drafts.json").read_text(encoding="utf-8"))["drafts"] if (of.OFFICIAL / "drafts.json").exists() else []
    return out + [f"passage {d['id']}" for d in drafts if section in d.get("laws", [])]


def change(source: str, kind: str, title: str, url: str, old: str, new: str, affects: str, uses=()) -> dict:
    o, n = diff_lines(old, new)
    return {"id": f"{source}:{li.content_hash(new)[:12]}", "source": source, "kind": kind, "title": title, "url": url, "affects": affects,
            "detected_at": of.now_iso(), "old": o[:4000], "new": n[:4000], "figures": changed_figures(old, new)[:20],
            "new_hash": li.content_hash(new), "uses": list(uses)}


def check_section(rec: dict, html: str) -> tuple[dict | None, dict | None]:
    """(change, proposed record) for one section page; (None, None) when the words are the same."""
    try:
        sec = li.parse_section(html)
    except ValueError as e:
        raise PageBroken(str(e)) from e
    for wrong, right in li.KNOWN_DEFECTS.get((rec["act_id"], rec["section"]), []):
        sec["text"] = sec["text"].replace(wrong, right)
    if li.content_hash(sec["text"]) == rec["content_hash"]:
        return None, None
    if bad := li.problems(sec, rec["section_bn"]):
        raise PageBroken("; ".join(bad))
    new = {**rec, "title": sec["title"], "text": sec["text"], "amendments": sec["amendments"], "fetched_at": of.now_iso(),
           "raw_sha256": of.sha256(html.encode()), "content_hash": li.content_hash(sec["text"])}
    new.pop("repairs", None)
    return change(f"{rec['act_id']}/{rec['section']}", "section", f"ধারা {rec['section_bn']}: {sec['title']}", rec["url"],
                  rec["text"], sec["text"], "law", uses_of(rec["section"])), new


def new_links(found: list[dict], known: set[str], source: str) -> tuple[list[dict], list[dict]]:
    """(notices to look at, all new links) of a list page."""
    fresh = [x for x in found if link_key(x["url"]) not in known]
    flagged = []
    for x in fresh:
        fee, law, other = has_word(x["title"], FEE_WORDS), has_word(x["title"], LAW_WORDS), has_word(x["title"], OTHER_WORDS)
        if fee or law or other:
            flagged.append({"id": f"notice:{link_key(x['url'])}", "source": source, "kind": "new_notice", "title": x["title"], "url": x["url"],
                            "affects": "fees" if fee else "law" if law else "none", "words": fee + law + other,
                            "detected_at": of.now_iso(), "old": "", "new": x["title"], "figures": [], "new_hash": link_key(x["url"]), "uses": []})
    return flagged, fresh


def link_key(url: str) -> str:
    """The page number at the end of the address; the words before it can be edited."""
    m = re.search(r"([0-9a-f]{24})/?$", url)
    return m.group(1) if m else unquote(url)


# ---------------------------------------------------------------- one run
def read_json(path: Path, empty):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


def sources(quick: bool = False) -> list[dict]:
    reg = of.registry()
    out = []
    for law in reg["laws"]:
        out.append({"id": law["id"], "kind": "index" if law.get("type") == "index" else "act", "title": law["title"], "url": law["url"], "affects": "law"})
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in (li.LAWS / ACT).glob("*.json")]
    for r in sorted(recs, key=lambda r: (int(re.sub(r"\D", "", r["section"])), r["section"])):
        if not quick or r["section"] in OUR_SECTIONS:
            out.append({"id": f"{ACT}/{r['section']}", "kind": "section", "title": f"ধারা {r['section_bn']}: {r['title']}", "url": r["url"], "affects": "law", "rec": r})
    for n in reg["notices"]:
        out.append({"id": "notice/" + n["id"], "kind": "notice", "title": n["id"], "url": n["url"], "affects": "fees" if n["id"].startswith("fee") else "none"})
    for w in reg["watch_lists"]:
        if w["id"] != "agency-licences":
            out.append({"id": "list/" + w["id"], "kind": "list", "title": w["id"], "url": w["url"], "affects": "none"})
    return out


TEXT_OF = {"act": act_text, "index": index_text, "notice": notice_text}


def run(fetcher, srcs: list[dict], approved: dict, previous: dict, log=print) -> tuple[dict, dict]:
    """(status, proposals). Never writes anything."""
    now, today = of.now_iso(), of.now_iso()[:10]
    pending = {p["id"]: p for p in previous.get("pending", []) if not settled(p, approved)}
    states, proposals = dict(previous.get("sources", {})), {"sections": {}, "pages": {}, "links": []}
    known = {link_key(x["url"]) for x in approved["links"]}
    for s in srcs:
        st = {"title": s["title"], "url": s["url"], "kind": s["kind"], "affects": s["affects"], "last_ok": None, "last_change": None, "fail_days": 0,
              **{k: v for k, v in states.get(s["id"], {}).items() if k in ("last_ok", "last_change", "fail_days", "last_fail")}}
        try:
            body, _, _ = fetcher.get(s["url"])
            html = of.decode(body)
            found: list[dict] = []
            if s["kind"] == "section":
                ch, rec = check_section(s["rec"], html)
                if ch:
                    found, proposals["sections"][s["rec"]["section"]] = [ch], rec
            elif s["kind"] == "list":
                found, fresh = new_links(list_links(html, s["url"]), known, s["id"])
                proposals["links"] += fresh
            else:
                text, old = TEXT_OF[s["kind"]](html), approved["pages"].get(s["id"])
                if old is None:
                    raise PageBroken("no approved copy to compare with: run --baseline")
                if li.content_hash(text) != old["hash"]:
                    if len(text) < 0.3 * len(old["text"]):
                        raise PageBroken("most of the text is gone")
                    found = [change(s["id"], s["kind"], s["title"], s["url"], old["text"], text, s["affects"])]
                    proposals["pages"][s["id"]] = {"hash": li.content_hash(text), "text": text, "url": s["url"], "approved_at": today}
            # a changed page replaces the earlier change of the same page; list pages keep every waiting notice
            if s["kind"] != "list":
                pending = {k: p for k, p in pending.items() if p["source"] != s["id"]}
            for c in found:
                old_c = pending.get(c["id"])
                pending[c["id"]] = {**c, "detected_at": old_c["detected_at"]} if old_c else c
                if not old_c:
                    st["last_change"] = now
            waits = any(p["source"] == s["id"] for p in pending.values())
            st.update(state="waiting" if waits else "ok", last_ok=now, fail_days=0, error="")
            st.pop("last_fail", None)
            log(f"{'CHANGED' if found else 'same   '} {s['id']}" + "".join(f"\n        {c['kind']}: {c['title'][:110]} {c['figures'] or ''}" for c in found))
        except (of.FetchError, PageBroken, UnicodeDecodeError) as e:
            if st.get("last_fail") != today:
                st["fail_days"] += 1
            st.update(state="unreachable", last_fail=today, error=str(e)[:200])
            log(f"NOT READ {s['id']} (day {st['fail_days']}): {str(e)[:160]}")
        states[s["id"]] = st
    ok = [x["last_ok"] for x in states.values() if x["last_ok"]]
    return {"checked_at": now, "last_ok": max(ok) if ok else None, "sources": states,
            "pending": sorted(pending.values(), key=lambda p: p["detected_at"], reverse=True)}, proposals


def settled(p: dict, approved: dict) -> bool:
    """A waiting change is over once the approved copy holds it."""
    if p["kind"] == "new_notice":
        return p["new_hash"] in {link_key(x["url"]) for x in approved["links"]}
    if p["kind"] == "section":
        path = li.LAWS / ACT / f"{p['source'].split('/')[1]}.json"
        return read_json(path, {}).get("content_hash") == p["new_hash"]
    return approved["pages"].get(p["source"], {}).get("hash") == p["new_hash"]


def baseline() -> dict:
    """The approved copies, from the originals saved by law_ingest.py."""
    out = {"note": "Copies approved by a person. Changed only by merging a pull request of tools/publish_status.py.", "pages": {}, "links": []}
    names = {"index": lambda s: s["id"] + "/index"}
    for s in sources():
        if s["kind"] == "section":
            continue
        raw = of.load_raw(names.get(s["kind"], lambda s: s["id"])(s))
        if raw is None:
            print("no saved original:", s["id"])
            continue
        html = of.decode(raw[0])
        if s["kind"] == "list":
            out["links"] += list_links(html, s["url"])
        else:
            text = TEXT_OF[s["kind"]](html)
            out["pages"][s["id"]] = {"hash": li.content_hash(text), "text": text, "url": s["url"], "approved_at": raw[1]["fetched_at"][:10]}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Daily check of the official pages")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--status", help="read the last status from this file (default: data/official/status.json)")
    a = ap.parse_args()
    if a.baseline:
        b = baseline()
        li.write_json(APPROVED, b)
        print(f"approved.json: {len(b['pages'])} pages, {len(b['links'])} known notices")
        return 0
    previous = read_json(Path(a.status) if a.status else STATUS, {})
    srcs = sources(a.quick)
    print(f"{of.now_iso()}  checking {len(srcs)} official pages, one every {of.GAP_S:g} seconds", flush=True)
    status, proposals = run(of.Fetcher(), srcs, read_json(APPROVED, {"pages": {}, "links": []}), previous, lambda m: print(m, flush=True))
    li.write_json(STATUS, status)
    if any(proposals.values()):
        li.write_json(PROPOSED / "proposals.json", proposals)
    elif (PROPOSED / "proposals.json").exists():
        (PROPOSED / "proposals.json").unlink()
    states = [status["sources"][s["id"]]["state"] for s in srcs]
    print(f"\n{of.now_iso()}  same {states.count('ok')}, waiting {states.count('waiting')}, not read {states.count('unreachable')}, "
          f"{len(status['pending'])} change(s) wait for a person")
    print("Agency licence list (raims.oep.gov.bd): not read. No official export was found; ask BMET or OEP for permission first.")
    long_down = [k for k, v in status["sources"].items() if v["fail_days"] >= 3]
    if long_down:
        print("Not readable for 3 days or more:", ", ".join(long_down))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
