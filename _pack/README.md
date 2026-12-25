# Protishruti: knowledge pack + privacy kit

Built 25 December 2026 from the live site and `/docs`.

```
MASTER_PROMPT.md        paste into Claude Code to build everything
official/               official fee caps and source list
knowledge/              11 files, 68 Bangla passages, ready for data/knowledge/
knowledge_src/          the same passages with source type and date per passage
build_pack.py           rebuilds knowledge/ and fails on any format error
MANIFEST.csv            one row per passage for your legal reviewer
eval_questions_new.jsonl  54 questions (42 Bangla, 6 Banglish, 6 English)
synonyms_additions.json   26 everyday-word groups for the query rewriter
tools/selfcheck_retrieval.py   BM25 + char n-gram + RRF sanity check
privacy_kit/            webhook signature, rate limit, image masking, vault, tests
PRIVACY_PLAN.md         what to fix, in what order, and which law asks for it
```

## Install the passages

1. Open one of your existing files in `data/knowledge/` and look at the last
   line of a section. If it is not `সূত্র: <url>`, rebuild to match, e.g.
   `python build_pack.py --source-prefix "Source: "`. Use `--digits en` if
   your passages use 1,65,000 instead of ১,৬৫,০০০, and `--no-h1` if your files
   have no `# title` line.
2. Copy `knowledge/*.md` into `data/knowledge/`.
3. Merge `synonyms_additions.json` into the rewriter's word list.
4. Add `eval_questions_new.jsonl` to the eval set and run `tools/rag_eval.py`.
   Your 57-question score should not drop; if it does, the new passage that
   outranks the old one is the place to look.

Every section is 264 to 699 characters (limit 900), has one source URL, and
uses the words workers use alongside the legal term (ম্যানপাওয়ার কার্ড, গামকা,
তাকামুল, আকামা, কফিল, দুবাই). That matters more than volume for a keyword
retriever. In the self-check, 42 of 42 Bangla questions find their passage in
the top 3 and 40 of 42 at rank 1. That check covers the 68 new passages only
and has no query rewriting, so it is a floor, not your real score.

## Three things to fix on the live site

1. **The ধারা ২২ card describes section 26.** Section 22 is the employment
   contract: it must state wages, accommodation, duration, death/injury
   compensation and travel cost both ways, and makes agent and employer
   jointly liable. The right to information is section 26. Both are in
   `ain_dhara_notun.md`, from the ILO's copy of the official English text.
2. **Singapore and Japan are missing from the fee calculator.** Singapore
   Tk 2,62,270 including training (your Dhaka Tribune source); Japan
   Tk 1,48,500 (TBS).
3. **Egypt.** You show 1,20,780; BMET's own notice prints 1,20,080. Use
   `official/fees_official.json`.

Also new since your sources were written: the welfare fee rose from Tk 3,500
to Tk 5,500 on 1 October 2026 and the smart card is now free.

## Rules these facts make possible

- **Saudi, non-domestic job, no skills certificate** → warn (required since
  19 June 2025; domestic workers exempt).
- **Malaysia, money or passport taken already** → warn (government told
  agencies not to collect before official instructions; Malaysia agreed in
  principle to take 10,000 workers at zero cost, and the first ones go
  through BOESL).
- **Qatar, contract basic pay under QAR 1,000**, or no food/housing and no
  QAR 300 + 500 allowance → R04-style mismatch with a legal floor.
- **Singapore, no IPA letter before departure**, or Singapore agency fee over
  two months' pay → warn.
- **Charge for the "smart card"** → the card is free; welfare fee is Tk 5,500
  and insurance Tk 1,000.

## For the legal reviewer

`MANIFEST.csv` marks each passage `official` (15), `news` (33) or `secondary`
(20: law-firm and travel-site guides). Replace secondary sources with the
gazette or BMET notice where one exists. Known soft spots:

- Probashi Kallyan Bank migration loan: 8% in the 2026 guide used here; older
  reports say 9%.
- The cost schedule is dated 2016 by Dhaka Tribune and June 2017 by The
  Financial Express.
- The old smart-card fee is given as Tk 500 by bdnews24 and Tk 250 by another
  guide; both agree it is now free.
- The Saudi kafala passage cites a mirror of Migrant-Rights.org; swap in the
  canonical link.
- Country-status passages (Malaysia, Oman, UAE) go stale fastest. Each has an
  as-of date in the manifest; re-check monthly, and have the assistant send
  status questions to 16135 when the passage is older than 60 days.

A few passages end with one plain safety step that is not in the source (ask
for a receipt, read the contract before signing, confirm with an official
source before paying). Everything else in each passage comes from its cited
source. No passage says a job, agency or country is safe.
