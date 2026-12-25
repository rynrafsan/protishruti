"""Write the sample questions of সবার প্রশ্ন (data/public_questions.json). Questions a person approved stay as they are.

    python tools/sample_questions.py
"""
import os
import sys
from datetime import date
from pathlib import Path

os.environ["LLM_PROVIDER"] = "mock"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import public_qa as qa  # noqa: E402

# from the test set in tools/rag_eval.py; shown as "নমুনা প্রশ্ন", never as if a worker had sent them
QUESTIONS = ["সৌদি যেতে সরকারি খরচ কত?", "কাতার যেতে ৪ লাখ টাকা দিয়েছি, বেশি হয়েছে?", "এজেন্সির লাইসেন্স কীভাবে যাচাই করব?",
             "জেলায় অভিযোগ করার অফিস কোনটা", "দালাল মিথ্যা প্রতিশ্রুতি দিলে শাস্তি কী",
             "এজেন্সির দোষে দেশে ফিরতে হলে খরচ কে দেবে", "উকিল কোথায় পাব বিনা টাকায়?", "বিদেশে বেতন না দিলে কোথায় যাব?",
             "কোন কোন কাগজের কপি রাখব?"]

if __name__ == "__main__":
    rows = qa.make_samples([q if q.endswith("?") else q + "?" for q in QUESTIONS], date.today())
    qa._save_published([p for p in qa.published() if not p.get("sample")] + rows)
    for r in rows:
        print(r["id"], r["topic"], r["question"], "|", r["answer"], "|", [s["url"] for s in r["sources"]], qa.problems(r["question"], r["answer"], r["sources"]), "\n")
