"""One source for every fee: data/official/fees_official.json -> data/cost_caps.json and the fees passage.

    python tools/build_fees.py          write both files
    python tools/build_fees.py --check  fail if they do not match the official file

R05, the calculator (/api/legal), the chat and the complaint all read data/cost_caps.json, so change the
official file (after a person has approved the figure), run this, and nothing else needs editing.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OFFICIAL = ROOT / "data" / "official" / "fees_official.json"
CAPS = ROOT / "data" / "cost_caps.json"
PASSAGE = ROOT / "data" / "knowledge" / "fees.md"
CODES = {"Saudi Arabia": "SA", "Malaysia": "MY", "Qatar": "QA", "Oman": "OM", "UAE": "AE", "Kuwait": "KW", "Bahrain": "BH",
         "Jordan": "JO", "Lebanon": "LB", "Iraq": "IQ", "Libya": "LY", "Egypt": "EG", "Maldives": "MV", "Brunei": "BN",
         "Russia": "RU", "Singapore": "SG", "Japan": "JP"}
NEW_NAMES = {"SG": "সিঙ্গাপুর", "JP": "জাপান"}


def bn_money(n: int) -> str:
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        s = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]) + "," + tail
    return s.translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def build() -> tuple[dict, str]:
    off = json.loads(OFFICIAL.read_text(encoding="utf-8"))
    caps = json.loads(CAPS.read_text(encoding="utf-8"))
    by_code = {CODES[c["country"]]: c for c in off["caps"]}
    order = list(CODES.values())
    caps["_note"] = ("Written by tools/build_fees.py from data/official/fees_official.json; do not edit the figures here. "
                     "Government maximum migration cost per male worker in BDT (Bangladesh end). Legal review pending.")
    caps["as_of"] = off["source_date"]
    caps["verified_on"] = off["read_on"]
    caps["official_url"] = off["source_url"]
    caps["scope_url"] = off["payment_rule_and_male_worker_scope"]
    caps["issuer"] = off["issuer"]
    caps["caps_bdt"] = {k: by_code[k]["cap"] for k in order}
    caps["breakdown_bdt"] = {k: by_code[k]["breakdown"] for k in order if "breakdown" in by_code[k]}
    caps["names_bn"] = {**caps["names_bn"], **NEW_NAMES}
    caps["zero_cost"] = [{"country": CODES[s["country"]], "who": s["who"], "cap": s["cap"]} for s in off["special_cases"]]
    sg = caps["breakdown_bdt"]["SG"]
    caps["special"]["SG"] = f"এর মধ্যে প্রশিক্ষণ {bn_money(sg['training'])} টাকা আর অভিবাসন খরচ {bn_money(sg['migration'])} টাকা।"
    caps["sources"] = {**caps["sources"], "_official": off["source_url"], "_list": off["source_url"], "MY": off["source_url"],
                       "SA": off["source_url"]}

    names = {**caps["names_bn"], "AE": "সংযুক্ত আরব আমিরাত (দুবাই)"}
    line = "; ".join(f"{names[k]} {bn_money(caps['caps_bdt'][k])}" for k in order)
    english = ", ".join(f"{en} {caps['caps_bdt'][k]}" for en, k in list(CODES.items())[:6])
    body = f"## দেশভিত্তিক সর্বোচ্চ খরচ (টাকা)\n{line}। {english}.\nসূত্র: {off['source_url']}\n"
    old = PASSAGE.read_text(encoding="utf-8")
    new = re.sub(r"## দেশভিত্তিক সর্বোচ্চ খরচ \(টাকা\)\n.*?\nসূত্র: \S+\n", lambda _: body, old, count=1, flags=re.S)
    return caps, new


def main() -> int:
    caps, passage = build()
    text = json.dumps(caps, ensure_ascii=False, indent=2) + "\n"
    if "--check" in sys.argv:
        same = json.loads(CAPS.read_text(encoding="utf-8")) == caps and PASSAGE.read_text(encoding="utf-8") == passage
        print("fees match the official file" if same else "fees DO NOT match the official file: run tools/build_fees.py")
        return 0 if same else 1
    CAPS.write_text(text, encoding="utf-8", newline="\n")
    PASSAGE.write_text(passage, encoding="utf-8", newline="\n")
    print(f"wrote {len(caps['caps_bdt'])} caps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
