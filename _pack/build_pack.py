#!/usr/bin/env python3
"""Build Protishruti knowledge files from knowledge_src/*.src.txt.

Output matches the format described in the project docs:
  data/knowledge/*.md, split at `##` headings, each section <= 900 characters,
  each section ending with its source URL.

Usage:
  python build_pack.py                      # writes ./knowledge/*.md + MANIFEST.csv
  python build_pack.py --source-prefix "Source: "   # match your existing files
  python build_pack.py --digits en          # ১,৬৫,০০০ -> 1,65,000
  python build_pack.py --no-h1              # drop the `# title` line per file

The script fails (exit 1) if any section is too long, has no source URL,
or repeats a heading, so it can run in CI next to tools/rag_eval.py.
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent
BN, EN = "০১২৩৪৫৬৭৮৯", "0123456789"


def parse(text: str):
    """Yield (filename, doc_title, heading, meta, body)."""
    fname = title = None
    heading = None
    meta: dict[str, str] = {}
    body: list[str] = []

    def flush():
        if heading is not None:
            yield fname, title, heading, dict(meta), "\n".join(body).strip()

    for line in text.splitlines():
        if line.startswith("=== FILE:"):
            yield from flush()
            heading, meta, body = None, {}, []
            fname, title = [p.strip() for p in line[len("=== FILE:"):].split("|", 1)]
        elif line.startswith("--- "):
            yield from flush()
            heading, meta, body = line[4:].strip(), {}, []
        elif heading is not None and not body and re.match(r"^(src|conf|asof):", line):
            key, val = line.split(":", 1)
            meta[key] = val.strip()
        elif heading is not None:
            body.append(line)
    yield from flush()


def convert_digits(s: str, mode: str) -> str:
    if mode == "en":
        return s.translate(str.maketrans(BN, EN))
    if mode == "bn":
        # leave URLs, Latin-script tokens and addresses alone
        def conv(m):
            return m.group(0).translate(str.maketrans(EN, BN))
        return re.sub(r"(?<![A-Za-z0-9./:_-])[0-9][0-9,.]*(?![A-Za-z0-9/_-])", conv, s)
    return s


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "knowledge"))
    ap.add_argument("--source-prefix", default="সূত্র: ")
    ap.add_argument("--digits", choices=["keep", "bn", "en"], default="keep")
    ap.add_argument("--max-chars", type=int, default=900)
    ap.add_argument("--no-h1", action="store_true")
    args = ap.parse_args()

    rows = []
    for src in sorted((HERE / "knowledge_src").glob("*.src.txt")):
        rows.extend(parse(src.read_text(encoding="utf-8")))

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, list[str]] = {}
    titles: dict[str, str] = {}
    manifest, errors, seen = [], [], set()

    for fname, title, heading, meta, body in rows:
        url = meta.get("src", "")
        body = convert_digits(body, args.digits)
        heading_out = convert_digits(heading, args.digits)
        section = f"## {heading_out}\n{body}\n\n{args.source_prefix}{url}"
        n = len(section)
        if not url.startswith("https://"):
            errors.append(f"{fname} › {heading}: missing https source URL")
        if n > args.max_chars:
            errors.append(f"{fname} › {heading}: {n} chars > {args.max_chars}")
        if (fname, heading) in seen:
            errors.append(f"{fname} › {heading}: duplicate heading")
        if not body:
            errors.append(f"{fname} › {heading}: empty body")
        seen.add((fname, heading))
        files.setdefault(fname, []).append(section)
        titles[fname] = title
        manifest.append({
            "file": fname, "document": title, "section": heading, "chars": n,
            "source_url": url, "source_type": meta.get("conf", ""),
            "source_as_of": meta.get("asof", ""), "legal_review": "pending",
        })

    for fname, sections in files.items():
        head = "" if args.no_h1 else f"# {titles[fname]}\n\n"
        (out / fname).write_text(head + "\n\n".join(sections) + "\n", encoding="utf-8")

    with open(HERE / "MANIFEST.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest[0].keys()))
        w.writeheader()
        w.writerows(manifest)

    sizes = [m["chars"] for m in manifest]
    print(f"{len(files)} files, {len(manifest)} sections, "
          f"chars min/avg/max = {min(sizes)}/{sum(sizes)//len(sizes)}/{max(sizes)}")
    by_type = {}
    for m in manifest:
        by_type[m["source_type"]] = by_type.get(m["source_type"], 0) + 1
    print("source types:", by_type)
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
