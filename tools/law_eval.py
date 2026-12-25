"""Second benchmark: the law search, the passages that wait for approval, and refusals.

python tools/law_eval.py             # scores
python tools/law_eval.py --misses    # also list the misses of the tuning part
python tools/law_eval.py --all       # list the held-out misses too (then they are no longer unseen)

data/eval/congress.jsonl has three sets, each with every fifth question held out before the first run:
- law    : 72 questions, three per section (Bangla, Banglish, English): is the right section shown?
- pack   : the 54 questions of the congress pack: is the right passage found? Two results: "live" is
           what a worker gets today, "staged" is the same search if a person approved every draft.
- refuse : 15 questions the data cannot answer.
The old benchmark (tools/rag_eval.py) is separate and unchanged.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import config, passages, rag  # noqa: E402

QUESTIONS = ROOT / "data" / "eval" / "congress.jsonl"


def load() -> list[dict]:
    return [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def law_result(r: dict) -> tuple[bool, bool, str]:
    res = rag.answer(r["q"], generate=False)
    shown = [c["section"] for c in res["law"]]
    return bool(shown and shown[0] in r["laws"]), any(s in r["laws"] for s in shown), f"{res['mode']} {shown}"


def pack_result(r: dict) -> tuple[bool, bool, str]:
    res = rag.answer(r["q"], generate=False)
    ids = [h["id"] for h in res["sources"]]
    wanted = set(r["passages"])
    wanted |= {f"law#{n}" for d in passages.drafts() if d["id"] in wanted for n in d["laws"]}
    shown = ids[:3] + [f"law#{c['section']}" for c in res["law"]]  # the exact section is shown under the answer
    return bool(ids and ids[0] in wanted), any(i in wanted for i in shown), f"{res['mode']} {shown}"


class staged:
    """The index as if every waiting draft were approved. Only in this process, nothing is saved."""
    def __enter__(self):
        self.old = passages.live
        passages.live = lambda: passages.queue()
        passages.refresh()

    def __exit__(self, *_):
        passages.live = self.old
        passages.refresh()


def score(rows: list[dict], fn, name: str, show: str) -> dict:
    out = {}
    for split in ("tune", "held_out"):
        part = [(r, *fn(r)) for r in rows if r["split"] == split]
        n = len(part)
        first, top = sum(p[1] for p in part), sum(p[2] for p in part)
        out[split] = {"n": n, "first": first, "top": top}
        print(f"{name:32} {split:9} first {first}/{n} ({first / n:.0%})   shown {top}/{n} ({top / n:.0%})")
        if show == "all" or (show == "tune" and split == "tune"):
            for r, _, ok, got in part:
                if not ok:
                    print("    miss:", r["q"], "| got", got, "| want", r.get("laws") or r.get("passages"))
    return out


def main(show: str = "") -> dict:
    config.LLM_PROVIDER = "mock"  # offline and repeatable
    rows = load()
    sets = {k: [r for r in rows if r["set"] == k] for k in ("law", "pack", "refuse")}
    res = {"law": score(sets["law"], law_result, "law section", show),
           "pack_live": score(sets["pack"], pack_result, "pack questions, live today", "")}

    def refused(r):
        a = rag.answer(r["q"], generate=False)
        return a["mode"] == "no_match", a["mode"] == "no_match", f"{a['mode']} {[h['id'] for h in a['sources'][:1]]}"
    res["refuse"] = score(sets["refuse"], refused, "must refuse", show)
    with staged():
        res["pack_staged"] = score(sets["pack"], pack_result, "pack questions, all approved", show)
        res["refuse_staged"] = score(sets["refuse"], refused, "must refuse, all approved", show)
        import tools.rag_eval as old
        for name, gold in (("old 41, all approved", old.GOLD), ("old held-out 16, all approved", old.HELD_OUT)):
            h1, h3, _, ok, *_ = old.run(gold)
            print(f"{name:32} hit@1 {h1}/{len(gold)}  hit@3 {h3}/{len(gold)}  key fact {ok}/{len(gold)}")
            res[name] = {"n": len(gold), "hit1": h1, "hit3": h3, "fact": ok}
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main("all" if "--all" in sys.argv else "tune" if "--misses" in sys.argv else "")
