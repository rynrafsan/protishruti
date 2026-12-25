#!/usr/bin/env python3
"""Sanity check: does each eval question find its expected section?

This is NOT your production retriever. It imitates the approach described in
the Protishruti docs (BM25 on words + TF-IDF on character 3-5-grams, fused with
Reciprocal Rank Fusion) so that new passages can be checked for wording
collisions before they go into data/knowledge/. It has no query rewriting, so
only the Bangla questions are scored; run tools/rag_eval.py for the real number.

Usage: python tools/selfcheck_retrieval.py [knowledge_dir] [questions.jsonl]
"""
import json, math, pathlib, re, sys
from collections import Counter

root = pathlib.Path(__file__).resolve().parent.parent
kdir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else root / "knowledge"
qfile = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else root / "eval_questions_new.jsonl"

passages = []  # (file, heading, text)
for f in sorted(kdir.glob("*.md")):
    text = f.read_text(encoding="utf-8")
    m = re.match(r"# (.+)\n", text)
    doc = m.group(1) if m else f.stem
    for block in re.split(r"\n(?=## )", text):
        if block.startswith("## "):
            heading, _, body = block[3:].partition("\n")
            passages.append((f.name, heading.strip(), f"{doc} › {heading}\n{body}"))

def words(s):
    return re.findall(r"[\u0980-\u09ffA-Za-z0-9]+", s.lower())

def grams(s):
    s = re.sub(r"\s+", " ", s.lower())
    return [s[i:i + n] for n in (3, 4, 5) for i in range(len(s) - n + 1)]

N = len(passages)
docs_w = [Counter(words(t)) for _, _, t in passages]
df_w = Counter(w for d in docs_w for w in d)
avgdl = sum(sum(d.values()) for d in docs_w) / N

def bm25(q, k1=1.5, b=0.75):
    scores = []
    for d in docs_w:
        dl = sum(d.values()); s = 0.0
        for w in set(words(q)):
            if w in d:
                idf = math.log(1 + (N - df_w[w] + 0.5) / (df_w[w] + 0.5))
                s += idf * d[w] * (k1 + 1) / (d[w] + k1 * (1 - b + b * dl / avgdl))
        scores.append(s)
    return scores

docs_g = [Counter(grams(t)) for _, _, t in passages]
df_g = Counter(g for d in docs_g for g in d)
def vec(c):
    v = {g: (1 + math.log(n)) * math.log(N / df_g[g]) for g, n in c.items() if g in df_g}
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {g: x / norm for g, x in v.items()}
vecs_g = [vec(d) for d in docs_g]

def tfidf(q):
    qv = vec(Counter(grams(q)))
    return [sum(x * d.get(g, 0.0) for g, x in qv.items()) for d in vecs_g]

def rank(scores):
    order = sorted(range(N), key=lambda i: -scores[i])
    return {i: r for r, i in enumerate(order)}

def search(q, k=60):
    r1, r2 = rank(bm25(q)), rank(tfidf(q))
    fused = sorted(range(N), key=lambda i: -(1 / (k + r1[i]) + 1 / (k + r2[i])))
    return fused

top1 = top3 = total = 0
misses = []
for line in qfile.read_text(encoding="utf-8").splitlines():
    q = json.loads(line)
    if q["lang"] != "bn":
        continue
    total += 1
    res = search(q["q"])
    want = [i for i, p in enumerate(passages) if p[0] == q["file"] and p[1] == q["section"]]
    if not want:
        misses.append(("NO SUCH SECTION", q["q"], q["section"])); continue
    pos = res.index(want[0])
    top1 += pos == 0; top3 += pos < 3
    if pos >= 3:
        misses.append((pos + 1, q["q"], passages[res[0]][1]))
print(f"{N} passages | Bangla questions: {total} | top-1 {top1}/{total} | top-3 {top3}/{total}")
for m in misses:
    print("MISS", m)
sys.exit(0 if not misses else 1)
