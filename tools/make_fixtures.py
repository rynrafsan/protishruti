"""Rewrite the server replies the Android tests read (android-kit/fixtures) from this code, without any AI.

    LLM_PROVIDER=mock python tools/make_fixtures.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["LLM_PROVIDER"] = "mock"
os.environ["RECORDS_DIR"] = tempfile.mkdtemp()  # never touches real records
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import explain, main, rules  # noqa: E402
from app.schema import Promise  # noqa: E402

OUT = ROOT / "android-kit" / "fixtures"


def write(name: str, data) -> None:
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def read(name: str) -> dict:
    return json.loads((OUT / f"{name}.json").read_text(encoding="utf-8"))


def run() -> None:
    c = TestClient(main.app)
    write("legal", c.get("/api/legal").json())
    write("ask_topics", c.get("/api/ask/topics").json())
    write("questions", c.get("/api/questions").json())
    write("ask_law", {**c.post("/api/ask", data={"question": "ভিসা কেনাবেচা করলে কী শাস্তি?"}).json(), "ms": 12.0})
    write("deadline", c.get("/api/deadline", params={"received": "2026-12-27"}).json())
    old = read("public_config")  # keep the live server's own switches
    write("public_config", {**c.get("/api/public-config").json(), **{k: old[k] for k in ("llm_provider", "asr_enabled", "asr_backend")}})
    for name in ("ask_fact", "ask_extractive", "ask_no_match"):
        write(name, {**c.post("/api/ask", data={"question": read(name)["question"]}).json(), "ms": 12.0})
    r = read("check_mismatch")  # same papers, today's rules and law texts
    p, docs, slips = (Promise(**r["promise"]), [Promise(**d) for d in r["documents"]], [Promise(**d) for d in r.get("payslips", [])])
    flags, missing = rules.run_rules(p, docs, slips), rules.not_checked(p, docs, slips)
    write("check_mismatch", {**r, "flags": [f.model_dump() for f in flags], "not_checked": missing, "explanation_bn": explain.explain(flags, missing)})


if __name__ == "__main__":
    run()
